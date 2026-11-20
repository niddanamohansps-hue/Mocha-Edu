"""
The one place examination results are calculated.

Every path that produces or changes a result goes through here: publishing (bulk), refreshing a published
result after a recheck or grace marks, the seed commands, and the completeness check that runs before
publishing. ``services.calculate_*`` are thin wrappers kept for their existing callers.

Rounding policy (applies to every percentage this module produces):
    percentage = (marks obtained / maximum marks) x 100, computed in Decimal, then rounded to 2 decimal
    places with ROUND_HALF_UP (so 32.995 -> 33.00 and 89.994 -> 89.99). Marks themselves are stored with
    2 decimal places and are never rounded. A grade is found by comparing that rounded percentage, as a
    Decimal, with the grade boundaries (min <= percentage <= max); when two boundaries share an edge, the
    higher band wins. Pass or fail compares the marks (not the percentage) with the pass marks.

Snapshot shape: ``subject_breakdown`` items keep the shape stored since the module began (numbers as
JSON floats), so existing published results, report cards and the frontend read them unchanged.
"""
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

PLACES = Decimal("0.01")
HUNDRED = Decimal("100")
ROUNDING = ROUND_HALF_UP

# How each mark row counts. "missing" is never a valid final state: it blocks publishing.
MISSING = "missing"
ENTERED = "entered"
NOT_SAT = ("absent", "medical", "malpractice")
EXEMPT = "exempt"


def dec(value):
    return value if isinstance(value, Decimal) else Decimal(str(value))


def round_pct(value):
    """The documented rounding: 2 decimal places, half up."""
    return dec(value).quantize(PLACES, rounding=ROUNDING)


def percent(obtained, maximum):
    if maximum is None or dec(maximum) == 0:
        return None
    return round_pct(dec(obtained) * HUNDRED / dec(maximum))


class Grading:
    """One academic year's grade boundaries, loaded once and matched in Decimal."""

    def __init__(self, academic_year):
        from .models import GradeBoundary

        self.boundaries = list(GradeBoundary.objects.filter(academic_year=academic_year).order_by("-min_percentage"))

    def boundary(self, percentage):
        if percentage is None:
            return None
        exact = round_pct(percentage)
        for b in self.boundaries:
            if b.min_percentage <= exact <= b.max_percentage:
                return b
        return None

    def grade(self, percentage):
        b = self.boundary(percentage)
        return (b.grade_label, b.grade_point) if b else (None, None)


# --- one subject ------------------------------------------------------------------------------------------

def _components_of(schedule):
    return list(schedule.components.all())


def _component_breakdown(mark, components):
    rows, failed_separate_pass, missing = [], False, False
    by_component = {cm.component_id: cm for cm in mark.component_marks.all()} if mark is not None else {}
    for comp in components:
        cm = by_component.get(comp.id)
        c_absent = cm.is_absent if cm is not None else (mark.is_absent if mark else True)
        c_obtained = cm.marks_obtained if (cm is not None and not c_absent) else None
        if not c_absent and c_obtained is None:
            missing = True
        c_pass = c_obtained is not None and c_obtained >= comp.pass_marks
        if comp.requires_separate_pass and not c_pass:
            failed_separate_pass = True
        rows.append({
            "component_id": str(comp.id),
            "name": comp.name,
            "code": comp.code,
            "is_theory": comp.is_theory,
            "requires_separate_pass": comp.requires_separate_pass,
            "max_marks": float(comp.max_marks),
            "pass_marks": float(comp.pass_marks),
            "marks_obtained": float(c_obtained) if c_obtained is not None else None,
            "is_absent": c_absent,
            "is_pass": c_pass,
        })
    return rows, failed_separate_pass, missing


def raw_marks(mark, schedule, components=None):
    """The marks a student scored before grace: the paper's marks, or the sum of its parts when it has parts.
    None when nothing countable was entered."""
    components = _components_of(schedule) if components is None else components
    if components:
        by_component = {cm.component_id: cm for cm in mark.component_marks.all()}
        scores = [cm.marks_obtained for c in components if (cm := by_component.get(c.id)) and not cm.is_absent
                  and cm.marks_obtained is not None]
        if scores:
            return sum(scores, Decimal("0"))
        # No part marks at all: the paper's single total counts, as it always has.
    return mark.marks_obtained


def paper_maximum(schedule, components=None):
    components = _components_of(schedule) if components is None else components
    return sum((c.max_marks for c in components), Decimal("0")) if components else schedule.max_marks


def mark_status(mark, schedule, components=None):
    """How one student's row for one paper counts: missing, entered, absent/medical/malpractice, or exempt."""
    if mark is None:
        return MISSING
    if mark.attendance == EXEMPT:
        return EXEMPT
    if mark.is_absent or mark.attendance in NOT_SAT:
        return mark.attendance if mark.attendance in NOT_SAT else "absent"
    components = _components_of(schedule) if components is None else components
    if components and mark.component_marks.all():
        _, _, missing = _component_breakdown(mark, components)
        return MISSING if missing else ENTERED
    # A paper with parts may also be marked as one total, as before parts existed.
    return ENTERED if mark.marks_obtained is not None else MISSING


def subject_result(mark, schedule, grading, components=None):
    """The per-subject result for one student and one paper, in the stored snapshot shape."""
    components = _components_of(schedule) if components is None else components
    maximum = paper_maximum(schedule, components)
    comp_rows, failed_separate_pass = [], False
    if components:
        comp_rows, failed_separate_pass, _ = _component_breakdown(mark, components)

    base = {
        "subject": str(schedule.subject_id),
        "subject_name": schedule.subject.name,
        "max_marks": float(maximum),
        "attendance": mark.attendance if mark is not None else "absent",
        "grace_marks": float(mark.grace_marks or 0) if mark is not None else 0.0,
    }

    obtained = None
    if mark is not None and not mark.is_absent and mark.attendance == "present":
        raw = raw_marks(mark, schedule, components)
        if raw is not None:
            obtained = min(raw + (mark.grace_marks or 0), maximum)

    if obtained is None:
        res = {**base, "marks_obtained": None, "percentage": None, "grade": None,
               "is_absent": mark is None or mark.is_absent, "is_pass": False}
    else:
        pct = percent(obtained, maximum)
        res = {**base, "marks_obtained": float(obtained), "percentage": float(pct),
               "grade": grading.grade(pct)[0], "is_absent": False,
               "is_pass": obtained >= schedule.pass_marks and not failed_separate_pass}
    if components:
        res["components"] = comp_rows
    # Key order as stored before, so snapshots compare equal.
    order = ["subject", "subject_name", "marks_obtained", "max_marks", "percentage", "grade", "is_absent",
             "is_pass", "attendance", "grace_marks", "components"]
    return {k: res[k] for k in order if k in res}


# --- one examination ----------------------------------------------------------------------------------------

@dataclass
class ExamData:
    examination: object
    schedules: list
    components: dict
    marks: dict = field(default_factory=dict)  # student_id -> {schedule_id: mark}
    grading: Grading = None


def load(examination, student_ids=None):
    """Everything one examination's results need, each loaded once."""
    from .models import ExamMark, ExamSchedule

    schedules = list(
        ExamSchedule.objects.filter(examination=examination).select_related("subject", "section")
        .prefetch_related("components").order_by("date", "start_time", "id")
    )
    marks_qs = ExamMark.objects.filter(exam_schedule__examination=examination).prefetch_related("component_marks")
    if student_ids is not None:
        marks_qs = marks_qs.filter(student_id__in=list(student_ids))
    data = ExamData(examination=examination, schedules=schedules,
                    components={s.id: _components_of(s) for s in schedules}, grading=Grading(examination.academic_year))
    for m in marks_qs:
        data.marks.setdefault(m.student_id, {})[m.exam_schedule_id] = m
    return data


def student_result(data, student_id):
    """The aggregate result for one student, or None when they took no paper of this examination.
    A paper without a mark row is not counted; ``completeness`` decides whether that is allowed."""
    mine = data.marks.get(student_id, {})
    breakdown, total_obtained, total_max, any_fail, participated = [], Decimal("0"), Decimal("0"), False, False
    for schedule in data.schedules:
        mark = mine.get(schedule.id)
        if mark is None or mark.attendance == EXEMPT:
            continue
        participated = True
        item = subject_result(mark, schedule, data.grading, data.components[schedule.id])
        breakdown.append(item)
        total_max += dec(item["max_marks"])
        if item["marks_obtained"] is None:
            any_fail = True
            continue
        total_obtained += dec(item["marks_obtained"])
        if not item["is_pass"]:
            any_fail = True
    if not participated or total_max == 0:
        return None
    pct = percent(total_obtained, total_max)
    return {
        "total_marks_obtained": total_obtained,
        "total_max_marks": total_max,
        "percentage": pct,
        "overall_grade": data.grading.grade(pct)[0] or "",
        "is_pass": not any_fail,
        "subject_breakdown": breakdown,
    }


def results_for(examination, students):
    """{student id: result or None} for many students with one load."""
    ids = [s.id for s in students]
    data = load(examination, ids)
    return {sid: student_result(data, sid) for sid in ids}


def result_for(examination, student):
    return results_for(examination, [student])[student.id]


# --- completeness ------------------------------------------------------------------------------------------

def required_student_ids(examination, schedule):
    """Who must have a status on this paper: the section's current active students, or, for a re-sit
    examination, the students entitled to re-sit that subject."""
    from .services import get_section_roster_student_ids

    if examination.supplementary_of_id:
        from .supplementary import candidate_student_ids

        return candidate_student_ids(examination.id, schedule.subject_id)
    return get_section_roster_student_ids(schedule.section_id)


def completeness(examination, schedule_ids=None):
    """What is still missing before results can be published.

    Every required student needs, on every paper, marks (all parts, for a paper with parts) or an explicit
    status: absent, medical, malpractice or exempt. Zero is a mark, not a gap.

    ``schedule_ids`` limits the report to those papers (a teacher's own); publishing never passes it, so the
    publish gate always checks every paper.
    """
    from students.models import Student

    data = load(examination)
    gaps, counts = [], {}
    wanted = None if schedule_ids is None else {str(s) for s in schedule_ids}
    for schedule in data.schedules:
        if wanted is not None and str(schedule.id) not in wanted:
            continue
        comps = data.components[schedule.id]
        required = required_student_ids(examination, schedule)
        with_rows = {str(sid) for sid, by_schedule in data.marks.items() if schedule.id in by_schedule}
        for sid in sorted(required | with_rows):
            mark = data.marks.get(_uuid(sid), {}).get(schedule.id)
            status = mark_status(mark, schedule, comps)
            counts[status] = counts.get(status, 0) + 1
            if status == MISSING:
                gaps.append({"schedule": str(schedule.id), "subject": schedule.subject.name,
                             "section": schedule.section.name if schedule.section_id else "",
                             "student": sid, "reason": "no mark entered" if mark is None else "marks not filled in"})
    names = {
        str(s.id): f"{s.profile.first_name} {s.profile.last_name}".strip()
        for s in Student.objects.filter(id__in={g["student"] for g in gaps}).select_related("profile")
    }
    for g in gaps:
        g["student_name"] = names.get(g["student"], "")
    return {"complete": not gaps, "missing": len(gaps), "statuses": counts, "gaps": gaps}


def _uuid(value):
    import uuid

    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
