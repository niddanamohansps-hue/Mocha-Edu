"""Importing questions from Excel.

Template -> upload -> every row checked (nothing saved) -> confirm -> the ready rows become the uploader's drafts,
all in one go or none. Rows are created through ``services.create_question``, exactly as the editor creates them:
same subject scope, same content checks, same version history. A question already in the bank (or repeated in the
file) is skipped and listed, not an error. Pictures, case-based parts and "OR" choices are added in the app.
"""
from decimal import Decimal, InvalidOperation

from django.db import transaction
from rest_framework import serializers

from core.bulk_import import Column, read_rows
from academics.models import Subject

from . import services
from .models import Chapter, Question, Topic

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 500
LETTERS = "abcdef"

COLUMNS = [
    Column("subject", True, "Mathematics (Class 8)", "The subject and class, as in the app. The name alone is enough when only one class has it."),
    Column("chapter", False, "Algebra", "Optional. Must already exist under the subject (set up in Chapters & reviewers)."),
    Column("topic", False, "Linear equations", "Optional. Must exist under the chapter."),
    Column("type", True, "MCQ", "MCQ (one answer), Multiple answers, True or false, Short answer or Long answer."),
    Column("difficulty", False, "Easy", "Easy, Medium or Hard. Empty means Medium."),
    Column("marks", True, "1", "More than 0, in steps of 0.5."),
    Column("question", True, "Solve $2x + 3 = 7$.", "The question as students read it. Formulas go between $ signs."),
    *[Column(f"option_{c}", False, ex, "For MCQ and Multiple answers: at least two options.") for c, ex in zip(LETTERS, ["x = 1", "x = 2", "x = 5", "", "", ""])],
    Column("correct", False, "B", "For MCQ: one letter. For Multiple answers: letters with commas, e.g. B,D. For True or false: True or False."),
    Column("answer", False, "", "Needed for Short and Long answers: the expected answer."),
    Column("how_to_mark", False, "", "Optional: how marks are given."),
    Column("explanation", False, "", "Optional: why the answer is right."),
    Column("learning_outcome", False, "", "Optional."),
]

NOTES = [
    "Every imported question starts as your draft. Submit it for review in the app when ready.",
    "A question already in the bank, or repeated in this file, is skipped and listed.",
    "Pictures, case-based questions with parts, and OR choices are added in the app after importing.",
    f"At most {MAX_ROWS} questions and 2 MB per file.",
]

TYPES = {
    "mcq": "mcq", "mcq (one answer)": "mcq", "multiple choice": "mcq", "single choice": "mcq",
    "multiple answers": "multi_select", "mcq (several answers)": "multi_select", "multi": "multi_select", "msq": "multi_select",
    "true or false": "true_false", "true/false": "true_false", "true false": "true_false", "tf": "true_false",
    "short": "short", "short answer": "short", "long": "long", "long answer": "long",
}
DIFFICULTIES = {"": "medium", "easy": "easy", "medium": "medium", "hard": "hard"}


def _text(value, limit=5000):
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # Excel turns 2 into 2.0
    value = str(value).strip()
    if len(value) > limit:
        raise ValueError(f"is longer than {limit} characters")
    return value


def _first_message(detail):
    if isinstance(detail, dict):
        for value in detail.values():
            return _first_message(value)
    if isinstance(detail, (list, tuple)) and detail:
        return _first_message(detail[0])
    return str(detail)


def _subject_index(request):
    """Every way a row may name a subject the uploader writes for: name, "name (class)" or code."""
    allowed = services.authorable_subject_ids(request)
    subjects = Subject.objects.select_related("level")
    if allowed is not None:
        subjects = subjects.filter(id__in=allowed)
    index = {}
    for s in subjects:
        level = s.level.name if s.level_id else ""
        for key in {s.name, f"{s.name} ({level})" if level else "", s.code or ""}:
            if key:
                index.setdefault(key.strip().lower(), set()).add(s)
    return index


def check(request, upload):
    """Read and check every row. Returns {"ready": [(row, data)], "skipped": [...], "errors": [...]}; saves nothing."""
    if getattr(upload, "size", 0) > MAX_BYTES:
        raise serializers.ValidationError({"file": "The file is larger than 2 MB. Split it into smaller files."})
    if not (getattr(upload, "name", "") or "").lower().endswith(".xlsx"):
        raise serializers.ValidationError({"file": "Upload the filled template as an Excel .xlsx file."})
    from core.bulk_import import ImportFileError

    try:
        rows = read_rows(upload, COLUMNS)
    except ImportFileError as exc:
        raise serializers.ValidationError({"file": str(exc)})
    if len(rows) > MAX_ROWS:
        raise serializers.ValidationError({"file": f"At most {MAX_ROWS} questions per file. Split it into smaller files."})

    subjects = _subject_index(request)
    chapters, topics = {}, {}
    ready, skipped, errors, seen = [], [], [], {}

    for raw in rows:
        row = raw["_row"]

        def fail(column, message):
            errors.append({"row": row, "column": column, "message": message})

        try:
            values = {c.name: _text(raw.get(c.name), 2000 if c.name.startswith("option_") else 5000) for c in COLUMNS}
        except ValueError as exc:
            fail("", f"A cell {exc}.")
            continue

        matches = subjects.get(values["subject"].lower(), set())
        if not values["subject"]:
            fail("subject", "Give the subject.")
            continue
        if not matches:
            fail("subject", f'"{values["subject"]}" is not a subject you write questions for.')
            continue
        if len(matches) > 1:
            fail("subject", f'Several classes have "{values["subject"]}". Write it as in the template, e.g. "Mathematics (Class 8)".')
            continue
        subject = next(iter(matches))

        chapter = topic = None
        if values["chapter"]:
            key = (subject.id, values["chapter"].lower())
            if key not in chapters:
                chapters[key] = Chapter.objects.filter(subject=subject, name__iexact=values["chapter"]).first()
            chapter = chapters[key]
            if chapter is None:
                fail("chapter", f'"{values["chapter"]}" is not a chapter of {subject.name}. Add it in Chapters & reviewers first.')
                continue
        if values["topic"]:
            if chapter is None:
                fail("topic", "Give the chapter as well as the topic.")
                continue
            key = (chapter.id, values["topic"].lower())
            if key not in topics:
                topics[key] = Topic.objects.filter(chapter=chapter, name__iexact=values["topic"]).first()
            topic = topics[key]
            if topic is None:
                fail("topic", f'"{values["topic"]}" is not a topic of {chapter.name}.')
                continue

        kind = TYPES.get(values["type"].lower())
        if values["type"].lower() in ("case-based", "case based", "case_based"):
            fail("type", "Case-based questions with parts are added in the app.")
            continue
        if kind is None:
            fail("type", "Use MCQ, Multiple answers, True or false, Short answer or Long answer.")
            continue
        difficulty = DIFFICULTIES.get(values["difficulty"].lower())
        if difficulty is None:
            fail("difficulty", "Use Easy, Medium or Hard.")
            continue
        try:
            marks = Decimal(values["marks"])
        except InvalidOperation:
            fail("marks", "Give the marks as a number, e.g. 2 or 2.5.")
            continue

        options = []
        correct = values["correct"].replace(" ", "").lower()
        if kind == "true_false":
            if correct not in ("true", "false"):
                fail("correct", "Write True or False.")
                continue
            options = [{"text": "True", "is_correct": correct == "true"}, {"text": "False", "is_correct": correct == "false"}]
        elif kind in ("mcq", "multi_select"):
            letters = [c for c in correct.split(",") if c]
            texts = [(c, values[f"option_{c}"]) for c in LETTERS if values[f"option_{c}"]]
            given = {c for c, _ in texts}
            if any(letter not in given for letter in letters):
                fail("correct", "The correct letter must be one of the options filled in (A to F).")
                continue
            options = [{"text": t, "is_correct": c in letters} for c, t in texts]
        elif any(values[f"option_{c}"] for c in LETTERS):
            fail("option_a", "Short and long answers have no options. Leave the option columns empty.")
            continue

        data = {
            "subject": subject, "chapter": chapter, "topic": topic, "question_type": kind, "difficulty": difficulty,
            "marks": marks, "body": values["question"], "options": options, "answer": values["answer"],
            "marking_scheme": values["how_to_mark"], "explanation": values["explanation"],
            "learning_outcome": values["learning_outcome"][:255], "parts": [], "parts_to_attempt": None,
        }
        try:
            data = services.check_content(dict(data))
        except serializers.ValidationError as exc:
            fail("", _first_message(exc.detail))
            continue

        digest = services.content_hash(subject.id, data["body"])
        if digest in seen:
            skipped.append({"row": row, "reason": f"The same question as row {seen[digest]}."})
            continue
        twin = services._duplicate_of(subject.id, data["body"])
        if twin is not None:
            skipped.append({"row": row, "reason": f"Already in the bank ({twin.get_status_display().lower()})."})
            continue
        seen[digest] = row
        ready.append((row, data))

    return {"ready": ready, "skipped": skipped, "errors": errors}


def preview(row, data):
    body = data["body"]
    return {
        "row": row, "subject": data["subject"].name, "chapter": data["chapter"].name if data["chapter"] else "",
        "type": Question.Type(data["question_type"]).label, "difficulty": data["difficulty"], "marks": f"{data['marks']:g}",
        "question": body if len(body) <= 140 else body[:137] + "...",
    }


def save(request, ready):
    """Create every ready row as the uploader's draft, all in one go or none."""
    with transaction.atomic():
        return [services.create_question(request=request, data=data) for _, data in ready]
