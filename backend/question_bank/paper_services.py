"""Question paper rules (Stages Q3 and Q4): blueprint, assembly, approval, freezing and release.

Who:
  * ``prepare_papers`` (an examination controller): create a paper, set its blueprint, add questions or fill it
    from the blueprint, submit it. Edits are allowed only while the paper is a draft.
  * ``approve_papers`` (the principal, say): approve or send back a submitted paper, release it, withdraw it.
    The approver is never the person who prepared it.
  * Teachers of the subject: open a released paper and its answer key (to print and to mark). Nothing earlier.
  * Students and parents: never.
The owner can do everything except approve a paper they prepared.

A paper uses approved questions of its own subject only. Unless the paper allows it, a question used in one set
(A) cannot also be in another live set (B) of the same exam and subject. On approval every question's content is
copied into the paper, so the approved paper never changes afterwards. Every opening of a paper or answer key is
logged. Every change locks the paper row, so two people cannot approve, release or edit it at once.
"""
import random
from decimal import Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from .models import PaperAccessLog, PaperQuestion, Question, QuestionPaper
from .services import has_perm, is_owner, staff_for

Status = QuestionPaper.Status
LIVE = (Status.DRAFT, Status.SUBMITTED, Status.APPROVED, Status.RELEASED)


def _marks(value):
    """10.00 -> "10", 80.50 -> "80.5"."""
    return f"{Decimal(value).normalize():f}"


# --- Who may do what ----------------------------------------------------------------------------------------

def can_prepare(request):
    return is_owner(request.user) or has_perm(request, "prepare_papers")


def can_approve(request):
    return is_owner(request.user) or has_perm(request, "approve_papers")


def is_released(paper, now=None):
    """Released, or approved with a release time that has passed."""
    if paper.status == Status.RELEASED:
        return True
    return paper.status == Status.APPROVED and paper.release_at is not None and paper.release_at <= (now or timezone.now())


def taught_subject_ids(request):
    staff = staff_for(request.user)
    instructor = getattr(staff, "instructor_record", None) if staff else None
    if instructor is None:
        return set()
    from academics.models import SubjectAssignment

    return set(SubjectAssignment.objects.filter(instructor=instructor).values_list("subject_id", flat=True))


def promote_due_releases(now=None):
    """Approved papers whose release time has passed become released (dated at their release time)."""
    from django.db.models import F

    return QuestionPaper.objects.filter(status=Status.APPROVED, release_at__isnull=False, release_at__lte=now or timezone.now()) \
        .update(status=Status.RELEASED, released_at=F("release_at"))


def visible_papers(request):
    """The exam office sees every paper; a teacher sees released papers of subjects they teach; nobody else any."""
    promote_due_releases()
    qs = QuestionPaper.objects.select_related("examination", "subject__level")
    if can_prepare(request) or can_approve(request):
        return qs
    subjects = taught_subject_ids(request)
    if not subjects:
        return qs.none()
    now = timezone.now()
    return qs.filter(subject_id__in=subjects).filter(
        Q(status=Status.RELEASED) | Q(status=Status.APPROVED, release_at__isnull=False, release_at__lte=now)
    )


def may_open_content(request, paper):
    """The printable paper and the answer key: the exam office at any stage, a subject teacher once released."""
    if can_prepare(request) or can_approve(request):
        return True
    return is_released(paper) and paper.subject_id in taught_subject_ids(request)


# --- Shared checks ------------------------------------------------------------------------------------------------

def _locked(paper):
    return QuestionPaper.objects.select_for_update(of=("self",)).select_related("subject", "examination").get(pk=paper.pk)


def _require_status(paper, allowed, verb):
    if paper.status not in allowed:
        raise serializers.ValidationError({"paper": f"A paper that is {paper.get_status_display().lower()} cannot be {verb}."})


def _require_draft(paper):
    _require_status(paper, QuestionPaper.EDITABLE, "changed")


def scheduled_max_marks(examination, subject):
    """The maximum marks the exam schedule gives this subject, or None when no schedule exists yet."""
    from examinations.models import ExamSchedule

    values = set(ExamSchedule.objects.filter(examination=examination, subject=subject).values_list("max_marks", flat=True))
    if len(values) > 1:
        raise serializers.ValidationError(
            {"total_marks": "The exam schedule gives this subject different maximum marks in different sections. Make them the same first."}
        )
    return values.pop() if values else None


def check_paper_fields(*, examination, subject, total_marks):
    if examination.is_published:
        raise serializers.ValidationError({"examination": "The results of this examination are already published."})
    if subject.level_id is None:
        raise serializers.ValidationError({"subject": "Choose a subject of a class."})
    expected = scheduled_max_marks(examination, subject)
    if expected is not None and Decimal(total_marks) != expected:
        raise serializers.ValidationError(
            {"total_marks": f"The exam schedule gives this subject {_marks(expected)} marks, so the paper must total {_marks(expected)}."}
        )


def _sibling_question_ids(paper):
    """Questions already in another live set of the same exam and subject."""
    return set(
        PaperQuestion.objects.filter(
            paper__examination_id=paper.examination_id, paper__subject_id=paper.subject_id, paper__status__in=LIVE,
        ).exclude(paper_id=paper.id).values_list("question_id", flat=True)
    )


def eligible_questions(paper):
    """Approved questions of the paper's subject that are not already in it (nor, unless allowed, in another set)."""
    qs = Question.objects.filter(subject_id=paper.subject_id, status=Question.Status.APPROVED).exclude(paper_items__paper=paper)
    if not paper.allow_shared_questions:
        qs = qs.exclude(id__in=_sibling_question_ids(paper))
    return qs


def _matches(rule, question):
    return (
        (not rule.question_type or question.question_type == rule.question_type)
        and (not rule.difficulty or question.difficulty == rule.difficulty)
        and (rule.chapter_id is None or question.chapter_id == rule.chapter_id)
        and (rule.marks is None or question.marks == rule.marks)
    )


def _specificity(rule):
    return -(bool(rule.question_type) + bool(rule.difficulty) + (rule.chapter_id is not None) + (rule.marks is not None))


def unmet_rules(section, items=None):
    """Each rule's shortfall in a section, matching every question to at most one rule, most specific rule first."""
    items = main_items(items if items is not None else section.items.select_related("question"))
    free = list(items)
    shortfall = []
    for rule in sorted(section.rules.all(), key=_specificity):
        matched = [i for i in free if _matches(rule, i.question)][: rule.count]
        for item in matched:
            free.remove(item)
        if len(matched) < rule.count:
            shortfall.append((rule, rule.count - len(matched)))
    return shortfall


def describe_rule(rule):
    parts = [rule.get_difficulty_display().lower() if rule.difficulty else "", rule.get_question_type_display().lower() if rule.question_type else "question"]
    text = " ".join(p for p in parts if p)
    if rule.marks is not None:
        text += f" of {_marks(rule.marks)} mark{'' if rule.marks == 1 else 's'}"
    if rule.chapter_id:
        text += f" from {rule.chapter.name}"
    return text


def blueprint_marks(paper):
    """The marks the blueprint plans for, or None while any rule leaves its marks open (or there are no rules)."""
    rules = [r for s in paper.sections.prefetch_related("rules") for r in s.rules.all()]
    if not rules or any(r.marks is None for r in rules):
        return None
    return sum((r.marks * r.count for r in rules), Decimal("0"))


def blueprint_summary(paper):
    """Per rule: how many approved questions match it now, so a shortage shows before anything is picked."""
    pool = list(eligible_questions(paper).only("question_type", "difficulty", "chapter_id", "marks"))
    planned = blueprint_marks(paper)
    rows = []
    for section in paper.sections.prefetch_related("rules__chapter"):
        for rule in section.rules.all():
            rows.append({"rule": str(rule.id), "section": section.title, "needed": rule.count,
                         "available": sum(1 for q in pool if _matches(rule, q))})
    return {"planned_marks": f"{planned:.2f}" if planned is not None else None, "rules": rows}


def main_items(items):
    """The questions that take a number: an "OR" alternative shares its main question's number and marks."""
    return [i for i in items if i.alternative_of_id is None]


def section_marks(section, items):
    """What a student can score in a section: each main question once, or N questions' marks when the section
    says "answer any N" (its questions then all carry the same marks)."""
    mains = main_items(items)
    if section.attempt_count and mains:
        return mains[0].marks * min(section.attempt_count, len(mains))
    return sum((i.marks for i in mains), Decimal("0"))


def scored_marks(paper, items=None):
    """What a student can score on the whole paper. This is what must equal its total marks."""
    items = list(items if items is not None else paper.items.all())
    return sum((section_marks(s, [i for i in items if i.section_id == s.id]) for s in paper.sections.all()), Decimal("0"))


def problems(paper):
    """Everything that stops this paper being submitted or approved, as plain sentences. Empty means it is ready."""
    found = []
    planned = blueprint_marks(paper)
    if planned is not None and planned != paper.total_marks:
        found.append(f"The blueprint plans {_marks(planned)} marks; the paper is for {_marks(paper.total_marks)}.")
    items = list(paper.items.select_related("question", "section"))
    if not items:
        return found + ["The paper has no questions."]
    total = scored_marks(paper, items)
    if total != paper.total_marks:
        found.append(f"The questions add up to {_marks(total)} marks; the paper is for {_marks(paper.total_marks)}.")
    for item in items:
        if item.question.status != Question.Status.APPROVED:
            found.append(f"A question in {item.section.title} is no longer approved ({item.question.get_status_display().lower()}). Remove it.")
    by_id = {i.id: i for i in items}
    for item in items:
        main = by_id.get(item.alternative_of_id)
        if main is not None and item.marks != main.marks:
            found.append(f"In {item.section.title}, an \"OR\" question carries {_marks(item.marks)} marks but its pair carries {_marks(main.marks)}.")
    for section in paper.sections.prefetch_related("rules__chapter"):
        everything = [i for i in items if i.section_id == section.id]
        in_section = main_items(everything)
        if section.attempt_count:
            if len(in_section) <= section.attempt_count:
                found.append(f"{section.title} lets students answer any {section.attempt_count}, so it needs more than {section.attempt_count} questions; it has {len(in_section)}.")
            if len({i.marks for i in in_section}) > 1:
                found.append(f"{section.title} lets students answer any {section.attempt_count}, so all its questions must carry the same marks.")
            if len(everything) != len(in_section):
                found.append(f"{section.title} lets students answer any {section.attempt_count}, so it cannot also have \"OR\" questions.")
        rules = list(section.rules.all())
        if rules:
            needed = sum(r.count for r in rules)
            if len(in_section) != needed:
                found.append(f"{section.title} has {len(in_section)} questions; its blueprint asks for {needed}.")
            for rule, short in unmet_rules(section, in_section):
                found.append(f"{section.title} needs {short} more {describe_rule(rule)}.")
        elif not in_section:
            found.append(f"{section.title} has no questions.")
    if not paper.allow_shared_questions:
        shared = _sibling_question_ids(paper) & {i.question_id for i in items}
        if shared:
            found.append(f"{len(shared)} question(s) are also in another set of this paper.")
    try:
        expected = scheduled_max_marks(paper.examination, paper.subject)
    except serializers.ValidationError as exc:
        found.append(str(exc.detail["total_marks"]))
    else:
        if expected is not None and expected != paper.total_marks:
            found.append(f"The exam schedule now gives this subject {_marks(expected)} marks; change the paper's total to match.")
    return found


# --- Building a draft ---------------------------------------------------------------------------------------------

def add_question(*, paper, section, question, alternative_of=None):
    """Put an approved question in a section; with ``alternative_of``, as the "OR" choice to that question."""
    with transaction.atomic():
        paper = _locked(paper)
        _require_draft(paper)
        if section.paper_id != paper.id:
            raise serializers.ValidationError({"section": "That section belongs to another paper."})
        if alternative_of is not None:
            main = PaperQuestion.objects.select_for_update().select_related("section").get(pk=alternative_of.pk)
            if main.paper_id != paper.id or main.section_id != section.id:
                raise serializers.ValidationError({"alternative_of": "An \"OR\" question goes in the same section as its pair."})
            if main.alternative_of_id is not None:
                raise serializers.ValidationError({"alternative_of": "That question is itself an \"OR\" choice. Pair with the main question."})
            if PaperQuestion.objects.filter(alternative_of=main).exists():
                raise serializers.ValidationError({"alternative_of": "That question already has an \"OR\" choice."})
            if main.section.attempt_count:
                raise serializers.ValidationError({"alternative_of": "This section lets students answer any of its questions, so it has no \"OR\" questions."})
            if question.marks != main.marks:
                raise serializers.ValidationError({"question": f"An \"OR\" question must carry the same marks as its pair ({_marks(main.marks)})."})
        question = Question.objects.select_for_update().get(pk=question.pk)
        if question.subject_id != paper.subject_id:
            raise serializers.ValidationError({"question": "That question is for another subject."})
        if question.status != Question.Status.APPROVED:
            raise serializers.ValidationError({"question": "Only approved questions can go in a paper."})
        if paper.items.filter(question=question).exists():
            raise serializers.ValidationError({"question": "This question is already in the paper."})
        if not paper.allow_shared_questions and question.id in _sibling_question_ids(paper):
            raise serializers.ValidationError({"question": "This question is already in another set of this paper."})
        order = (section.items.order_by("-order").values_list("order", flat=True).first() or 0) + 1
        return PaperQuestion.objects.create(
            paper=paper, section=section, question=question, question_version=question.version, order=order, marks=question.marks,
            alternative_of=alternative_of,
        )


def remove_question(*, item):
    with transaction.atomic():
        paper = _locked(item.paper)
        _require_draft(paper)
        item.delete()


def autofill(*, paper, section=None, seed=None):
    """Fill one section, or every section with a blueprint, from its rules: the section's questions are replaced
    by a random choice of eligible questions. All or nothing: if any rule cannot be met, nothing changes and the
    shortfall is reported."""
    rng = random.Random(seed)
    with transaction.atomic():
        paper = _locked(paper)
        _require_draft(paper)
        sections = [section] if section is not None else list(paper.sections.all())
        if section is not None and section.paper_id != paper.id:
            raise serializers.ValidationError({"section": "That section belongs to another paper."})
        targets = [s for s in sections if s.rules.exists()]
        if not targets:
            raise serializers.ValidationError({"section": "Add blueprint rules to the section first."})
        PaperQuestion.objects.filter(paper=paper, section__in=targets).delete()
        pool = list(eligible_questions(paper).select_related("chapter"))
        rng.shuffle(pool)
        used, shortfall, chosen = set(), [], []
        for target in targets:
            for rule in sorted(target.rules.select_related("chapter"), key=_specificity):
                picks = [q for q in pool if q.id not in used and _matches(rule, q)][: rule.count]
                used.update(q.id for q in picks)
                chosen.extend((target, q) for q in picks)
                if len(picks) < rule.count:
                    shortfall.append(f"{target.title}: only {len(picks)} of {rule.count} {describe_rule(rule)} are available.")
        if shortfall:
            transaction.set_rollback(True)
            raise serializers.ValidationError({"blueprint": shortfall})
        order = {}
        rows = []
        for target, question in chosen:
            order[target.id] = order.get(target.id, 0) + 1
            rows.append(PaperQuestion(paper=paper, section=target, question=question, question_version=question.version,
                                      order=order[target.id], marks=question.marks))
        PaperQuestion.objects.bulk_create(rows)
    return len(rows)


# --- Approval and release -----------------------------------------------------------------------------------------

def submit(*, request, paper):
    with transaction.atomic():
        paper = _locked(paper)
        _require_status(paper, (Status.DRAFT,), "submitted")
        found = problems(paper)
        if found:
            raise serializers.ValidationError({"paper": found})
        paper.status, paper.submitted_at, paper.review_comment = Status.SUBMITTED, timezone.now(), ""
        paper.save(update_fields=["status", "submitted_at", "review_comment", "updated_at"])
        tell(holders_of("approve_papers", exclude=paper.prepared_by_user_id), f"Paper waiting for approval: {paper.title} (Set {paper.set_label})",
             f"{paper.subject.name}, {paper.examination.name}.", paper)
    return paper


def send_back(*, request, paper, comment):
    comment = (comment or "").strip()
    if not comment:
        raise serializers.ValidationError({"comment": "Tell the preparer what to change."})
    with transaction.atomic():
        paper = _locked(paper)
        _require_status(paper, (Status.SUBMITTED,), "sent back")
        paper.status, paper.review_comment = Status.DRAFT, comment[:2000]
        paper.save(update_fields=["status", "review_comment", "updated_at"])
        tell([paper.prepared_by_user_id], f"Paper sent back: {paper.title} (Set {paper.set_label})", comment[:300], paper)
    return paper


def freeze(paper):
    """The full, final content of the paper: what is printed, and what the answer key shows."""
    def entry(item, number):
        q = item.question
        return {
            "number": number, "marks": str(item.marks), "question_id": str(item.question_id), "version": item.question_version,
            "type": q.question_type, "difficulty": q.difficulty, "body": q.body,
            "options": [o["text"] for o in q.options],
            "correct": [i for i, o in enumerate(q.options) if o["is_correct"]],
            "answer": q.answer, "explanation": q.explanation, "marking_scheme": q.marking_scheme,
            "chapter": q.chapter.name if q.chapter_id else "",
            "parts": [{
                "body": p["body"], "marks": p["marks"], "options": [o["text"] for o in p.get("options") or []],
                "correct": [i for i, o in enumerate(p.get("options") or []) if o["is_correct"]],
                "answer": p.get("answer", ""), "marking_scheme": p.get("marking_scheme", ""),
            } for p in q.parts or []],
            "parts_to_attempt": q.parts_to_attempt,
        }

    # Numbered straight through the paper (1, 2, 3 ... across sections); an "OR" choice shares its pair's number.
    sections, number = [], 0
    for section in paper.sections.all():
        items = list(section.items.select_related("question__chapter", "question__topic"))
        alternatives = {i.alternative_of_id: i for i in items if i.alternative_of_id}
        questions = []
        for item in main_items(items):
            number += 1
            row = entry(item, number)
            alt = alternatives.get(item.id)
            row["alternative"] = entry(alt, number) if alt else None
            questions.append(row)
        sections.append({"title": section.title, "instructions": section.instructions, "attempt_count": section.attempt_count,
                         "questions": questions})
    return {
        "title": paper.title, "set_label": paper.set_label, "instructions": paper.instructions,
        "examination": paper.examination.name, "subject": paper.subject.name, "level": paper.subject.level.name,
        "total_marks": str(paper.total_marks), "duration_minutes": paper.duration_minutes, "sections": sections,
    }


def approve(*, request, paper):
    with transaction.atomic():
        paper = _locked(paper)
        _require_status(paper, (Status.SUBMITTED,), "approved")
        if paper.prepared_by_user_id == request.user.id:
            raise serializers.ValidationError({"paper": "Someone other than the person who prepared this paper must approve it."})
        found = problems(paper)
        if found:
            raise serializers.ValidationError({"paper": found})
        # Lock the questions too, so none can be archived while the paper is frozen.
        list(Question.objects.select_for_update().filter(paper_items__paper=paper))
        paper.frozen_content = freeze(paper)
        paper.status, paper.approved_by_user_id, paper.approved_at = Status.APPROVED, request.user.id, timezone.now()
        paper.save(update_fields=["frozen_content", "status", "approved_by_user_id", "approved_at", "updated_at"])
        tell([paper.prepared_by_user_id], f"Paper approved: {paper.title} (Set {paper.set_label})", "It is now frozen.", paper)
    return paper


def schedule_release(*, paper, release_at):
    with transaction.atomic():
        paper = _locked(paper)
        _require_status(paper, (Status.DRAFT, Status.SUBMITTED, Status.APPROVED), "scheduled")
        if release_at is not None and release_at <= timezone.now():
            raise serializers.ValidationError({"release_at": "Choose a time in the future, or release the paper now."})
        paper.release_at = release_at
        paper.save(update_fields=["release_at", "updated_at"])
    return paper


def release(*, paper):
    with transaction.atomic():
        paper = _locked(paper)
        _require_status(paper, (Status.APPROVED,), "released")
        paper.status, paper.released_at = Status.RELEASED, timezone.now()
        paper.save(update_fields=["status", "released_at", "updated_at"])
        tell(subject_teacher_user_ids(paper.subject_id), f"Question paper released: {paper.subject.name} (Set {paper.set_label})",
             f"{paper.examination.name}. You can now open the paper and its answer key.", paper)
    return paper


def withdraw(*, paper, reason):
    reason = (reason or "").strip()
    if not reason:
        raise serializers.ValidationError({"reason": "Give the reason, for example a suspected leak."})
    with transaction.atomic():
        paper = _locked(paper)
        _require_status(paper, (Status.APPROVED, Status.RELEASED), "withdrawn")
        paper.status, paper.withdraw_reason, paper.withdrawn_at = Status.WITHDRAWN, reason[:255], timezone.now()
        paper.save(update_fields=["status", "withdraw_reason", "withdrawn_at", "updated_at"])
    return paper


def holders_of(codename, exclude=None):
    """Users of this school whose roles grant ``codename`` (the owner always does)."""
    from roles.models import UserRole

    ids = set(
        UserRole.objects.filter(
            Q(role__slug="owner") | Q(role__permissions__codename=codename),
            is_active=True,
        ).values_list("user_id", flat=True)
    )
    ids.discard(exclude)
    return ids


def subject_teacher_user_ids(subject_id):
    from academics.models import SubjectAssignment

    return set(
        SubjectAssignment.objects.filter(subject_id=subject_id, instructor__isnull=False)
        .exclude(instructor__staff_member__profile__user_id__isnull=True)
        .values_list("instructor__staff_member__profile__user_id", flat=True)
    )


def tell(user_ids, title, body, paper):
    """In-app notices once the change has committed; a notice that fails never undoes the change."""
    user_ids = [u for u in set(user_ids) if u]
    if not user_ids:
        return
    link = f"/dashboard/question-bank/papers/{paper.id}"

    def send():
        from notifications.services import notify_many

        try:
            notify_many(recipient_user_ids=user_ids, title=title[:200], body=body[:500], category="question_bank", link=link)
        except Exception:  # pragma: no cover - best effort
            pass

    transaction.on_commit(send)


def log_access(request, paper, kind):
    PaperAccessLog.objects.create(paper=paper, user_id=request.user.id, kind=kind, status_at_access=paper.status)


def content_for(paper):
    """The approved content once frozen; the live content of a draft or submitted paper (for its preparers)."""
    return paper.frozen_content or freeze(paper)


def paper_marks(paper):
    return scored_marks(paper)


ANSWER_KEYS = ("correct", "answer", "explanation", "marking_scheme")


def without_answers(content):
    """The printable paper: every answer, correct option and marking note removed, at every level."""
    def strip(question):
        if not question:
            return
        for key in ANSWER_KEYS:
            question.pop(key, None)
        for part in question.get("parts") or []:
            for key in ANSWER_KEYS:
                part.pop(key, None)
        strip(question.get("alternative"))

    for section in content["sections"]:
        for question in section["questions"]:
            strip(question)
    return content

