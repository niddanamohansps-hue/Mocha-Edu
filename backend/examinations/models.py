import uuid

from django.core.exceptions import ValidationError
from django.db import models


class ExamType(models.Model):
    """
    Configurable exam category (e.g. "Mid-Term", "Unit Test", "Annual
    Examination"). Deliberately NOT a hardcoded Python choices list - naming
    varies too much by school/region to fix in code, and unlike Attendance's
    status choices, an exam type carries no differential system behavior.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    order = models.IntegerField(default=1)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "name"]

    def __str__(self):
        return self.name


class Examination(models.Model):
    """
    A named examination event (e.g. "Mid-Term 2026"). academic_year is a
    plain string, matching the project-wide convention already used by
    StudentLevel/AttendanceSession/TimetableEntry - no dedicated AcademicYear
    model exists or is introduced here.

    Publication is whole-exam, not per-schedule: once is_published=True, an
    ExamResult snapshot exists per participating student and must not be
    silently recalculated.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    academic_year = models.CharField(max_length=20)
    academic_year_ref = models.ForeignKey(
        "academics.AcademicYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    name = models.CharField(max_length=200)
    exam_type = models.ForeignKey(ExamType, on_delete=models.PROTECT, related_name="examinations")
    start_date = models.DateField()
    end_date = models.DateField()

    is_published = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    # Two-person publishing (see ExaminationSettings): who asked for the results to be published, and when.
    publication_requested_by_user_id = models.UUIDField(null=True, blank=True)
    publication_requested_at = models.DateTimeField(null=True, blank=True)
    published_by_user_id = models.UUIDField(null=True, blank=True)

    # The date sheet is announced to students and parents on request. Each announcement has a number, so sending
    # it again after a change notifies everyone again, while a repeated run of the same one never does.
    date_sheet_published_at = models.DateTimeField(null=True, blank=True)
    date_sheet_version = models.PositiveIntegerField(default=0)

    # The day by which teachers should have entered every paper's marks. Optional; drives the progress board and
    # the automatic reminders.
    marks_due_date = models.DateField(null=True, blank=True)

    # Set on a supplementary (re-sit) examination: the published examination whose failed students it is for.
    supplementary_of = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="supplementaries"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.name} ({self.academic_year})"


class ExamSchedule(models.Model):
    """
    Examination + Subject + Section, with its own authoritative date/time -
    NOT a reference to timetable.TimetableEntry, which represents a
    recurring WEEKLY template, not a one-off dated event. Regular timetable
    entries are not authoritative on examination days (classes are commonly
    suspended), so exam scheduling is deliberately independent of them.

    timetable.Room and timetable.Period are reused directly (both optional -
    an exam may run outside normal periods/rooms), never duplicated.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name="schedules")
    academic_year = models.CharField(max_length=20)
    academic_year_ref = models.ForeignKey(
        "academics.AcademicYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    subject = models.ForeignKey(
        "academics.Subject", on_delete=models.CASCADE, related_name="exam_schedules"
    )
    section = models.ForeignKey(
        "academics.Section", on_delete=models.CASCADE, related_name="exam_schedules"
    )

    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    period = models.ForeignKey(
        "timetable.Period", on_delete=models.SET_NULL, null=True, blank=True, related_name="exam_schedules"
    )
    room = models.ForeignKey(
        "timetable.Room", on_delete=models.SET_NULL, null=True, blank=True, related_name="exam_schedules"
    )

    max_marks = models.DecimalField(max_digits=6, decimal_places=2)
    pass_marks = models.DecimalField(max_digits=6, decimal_places=2)

    is_locked = models.BooleanField(default=False)
    locked_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("examination", "subject", "section")
        ordering = ["date", "start_time"]

    def __str__(self):
        return f"{self.examination} - {self.subject} - {self.section}"


class ExamScheduleComponent(models.Model):
    """
    Sub-component of an ExamSchedule (e.g. Theory, Practical, Internal Assessment).
    Allows schools to define custom component splits with independent maximum
    and passing marks, plus optional separate pass enforcement.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    exam_schedule = models.ForeignKey(
        ExamSchedule, on_delete=models.CASCADE, related_name="components"
    )
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20)
    max_marks = models.DecimalField(max_digits=6, decimal_places=2)
    pass_marks = models.DecimalField(max_digits=6, decimal_places=2)
    is_theory = models.BooleanField(default=True)
    requires_separate_pass = models.BooleanField(
        default=False,
        help_text="If True, student must score >= pass_marks in this component to pass the subject.",
    )
    order = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "name"]
        unique_together = ("exam_schedule", "code")

    def __str__(self):
        return f"{self.exam_schedule} - {self.name} ({self.code})"

    def clean(self):
        if self.max_marks is not None and self.max_marks <= 0:
            raise ValidationError({"max_marks": "Maximum marks must be greater than zero."})
        if self.pass_marks is not None and self.max_marks is not None:
            if self.pass_marks > self.max_marks:
                raise ValidationError({"pass_marks": "Pass marks cannot exceed maximum marks."})
            if self.pass_marks < 0:
                raise ValidationError({"pass_marks": "Pass marks cannot be negative."})


class ExamMark(models.Model):
    """
    Raw, source-of-truth marks for one student in one ExamSchedule.

    marks_obtained is nullable: NULL + is_absent=False means "not yet
    graded"; is_absent=True means the student was absent. These two states
    must remain distinguishable - NULL is never silently treated as absent.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # PROTECT: marks are evidence. A paper, student or examination with marks cannot be deleted.
    exam_schedule = models.ForeignKey(ExamSchedule, on_delete=models.PROTECT, related_name="marks")
    student = models.ForeignKey(
        "students.Student", on_delete=models.PROTECT, related_name="exam_marks"
    )
    class Attendance(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        MEDICAL = "medical", "Absent (medical)"
        MALPRACTICE = "malpractice", "Malpractice"
        EXEMPT = "exempt", "Exempt"

    # Attendance values that count as "did not sit": no marks, and the subject is failed.
    NOT_SAT = ("absent", "medical", "malpractice")

    marks_obtained = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    # is_absent is kept in step with attendance (absent, medical and malpractice) for older readers.
    is_absent = models.BooleanField(default=False)
    attendance = models.CharField(max_length=12, choices=Attendance.choices, default=Attendance.PRESENT)
    # Grace marks are added on top of marks_obtained, never beyond the schedule's maximum.
    grace_marks = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    remarks = models.CharField(max_length=255, blank=True)

    entered_by = models.ForeignKey(
        "staff.StaffMember", on_delete=models.SET_NULL, null=True, blank=True, related_name="entered_exam_marks"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("exam_schedule", "student")
        indexes = [
            models.Index(fields=["student", "-created_at"], name="exammark_student_idx"),
        ]

    def __str__(self):
        return f"{self.student} - {self.exam_schedule} - {self.marks_obtained}"

    @property
    def effective_marks(self):
        """Marks that count: obtained plus grace, capped at the maximum. None when not marked or not sat."""
        if self.marks_obtained is None or self.attendance != self.Attendance.PRESENT:
            return None
        total = self.marks_obtained + (self.grace_marks or 0)
        return min(total, self.exam_schedule.max_marks)


class ExamMarkChange(models.Model):
    """Append-only history of one mark: every first entry and every change, with who, when and why."""

    class Kind(models.TextChoices):
        ENTRY = "entry", "Entered"
        CORRECTION = "correction", "Corrected"
        IMPORT = "import", "Imported"
        GRACE = "grace", "Grace marks"
        RECHECK = "recheck", "Recheck"
        MODERATION = "moderation", "Moderation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mark = models.ForeignKey(ExamMark, on_delete=models.PROTECT, related_name="changes")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    old_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    new_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    old_attendance = models.CharField(max_length=12, blank=True)
    new_attendance = models.CharField(max_length=12, blank=True)
    old_grace = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    new_grace = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    reason = models.CharField(max_length=500, blank=True)
    changed_by_user_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["mark", "-created_at"], name="exammarkchange_mark_idx")]


class RecheckRequest(models.Model):
    """A request to re-check one published mark. Someone with manage_marks accepts (with the revised marks)
    or rejects it; accepting updates the mark and that student's published result, both on record."""

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mark = models.ForeignKey(ExamMark, on_delete=models.PROTECT, related_name="rechecks")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    reason = models.CharField(max_length=1000)
    original_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    revised_marks = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    decision_comment = models.CharField(max_length=1000, blank=True)
    # The fee in force when the request was made (zero when rechecks are free), and when it was collected.
    fee_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    fee_paid_at = models.DateTimeField(null=True, blank=True)
    fee_received_by_user_id = models.UUIDField(null=True, blank=True)
    fee_reference = models.CharField(max_length=100, blank=True)
    fee_refunded_at = models.DateTimeField(null=True, blank=True)
    fee_refund_reference = models.CharField(max_length=100, blank=True)
    requested_by_user_id = models.UUIDField(null=True, blank=True)
    decided_by_user_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    @property
    def refund_due(self):
        """The fee was paid and the recheck changed the mark, so the family is owed it back (until it is refunded)."""
        return bool(
            self.status == self.Status.ACCEPTED
            and self.fee_paid_at
            and not self.fee_refunded_at
            and self.revised_marks is not None
            and self.original_marks is not None
            and self.revised_marks != self.original_marks
        )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["mark"], condition=models.Q(status="pending"), name="exam_recheck_one_pending_per_mark"
            ),
        ]


class ExamComponentMark(models.Model):
    """
    Component-level score for one student mark record (e.g. Theory 65/80, Practical 18/20).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    mark = models.ForeignKey(
        ExamMark, on_delete=models.CASCADE, related_name="component_marks"
    )
    component = models.ForeignKey(
        ExamScheduleComponent, on_delete=models.PROTECT, related_name="student_marks"
    )
    marks_obtained = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    is_absent = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("mark", "component")
        ordering = ["component__order", "component__name"]

    def __str__(self):
        return f"{self.mark.student} - {self.component.name}: {self.marks_obtained}"

    def clean(self):
        if self.marks_obtained is not None and self.component_id:
            if self.marks_obtained < 0:
                raise ValidationError({"marks_obtained": "Marks cannot be negative."})
            if self.marks_obtained > self.component.max_marks:
                raise ValidationError(
                    {"marks_obtained": f"Marks cannot exceed maximum component marks ({self.component.max_marks})."}
                )


class ExamResult(models.Model):
    """
    Immutable publication snapshot. Created ONCE, atomically, when an
    Examination is published - never recalculated afterward, even if
    GradeBoundary or ExamMark data changes later. subject_breakdown carries
    enough per-subject detail (marks/max/percentage/grade/absence) that
    rendering a student's published result never needs to re-derive
    anything from mutable configuration.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    examination = models.ForeignKey(Examination, on_delete=models.PROTECT, related_name="results")
    student = models.ForeignKey(
        "students.Student", on_delete=models.PROTECT, related_name="exam_results"
    )
    academic_year = models.CharField(max_length=20)
    academic_year_ref = models.ForeignKey(
        "academics.AcademicYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    total_marks_obtained = models.DecimalField(max_digits=8, decimal_places=2)
    total_max_marks = models.DecimalField(max_digits=8, decimal_places=2)
    percentage = models.DecimalField(max_digits=5, decimal_places=2)
    overall_grade = models.CharField(max_length=20, blank=True)
    is_pass = models.BooleanField()

    subject_breakdown = models.JSONField(default=list)

    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("examination", "student")
        ordering = ["-published_at"]

    def __str__(self):
        return f"{self.student} - {self.examination} - {self.percentage}%"


class GradeBoundary(models.Model):
    """
    Tenant-configurable grading scale (e.g. 90-100 -> A+). Deliberately not
    hardcoded - grading scales vary by school/country. Overlap/ordering is
    validated at the application layer (clean()/save()), not via a
    PostgreSQL EXCLUDE constraint, which would be excessive for a small,
    admin-managed table.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    academic_year = models.CharField(max_length=20)
    academic_year_ref = models.ForeignKey(
        "academics.AcademicYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    min_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    max_percentage = models.DecimalField(max_digits=5, decimal_places=2)
    grade_label = models.CharField(max_length=20)
    grade_point = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["academic_year", "-min_percentage"]
        verbose_name_plural = "Grade Boundaries"

    def clean(self):
        if self.min_percentage is None or self.max_percentage is None:
            return
        if self.min_percentage < 0 or self.max_percentage > 100:
            raise ValidationError("Percentage values must be between 0 and 100.")
        if self.min_percentage >= self.max_percentage:
            raise ValidationError({"min_percentage": "min_percentage must be less than max_percentage."})

        overlapping = GradeBoundary.objects.filter(
            academic_year=self.academic_year,
            min_percentage__lt=self.max_percentage,
            max_percentage__gt=self.min_percentage,
        ).exclude(id=self.id)
        if overlapping.exists():
            raise ValidationError(
                f"This range overlaps with an existing grade boundary "
                f"({overlapping.first().grade_label}) for {self.academic_year}."
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.grade_label} ({self.min_percentage}-{self.max_percentage}%, {self.academic_year})"


class ExaminationSettings(models.Model):
    """The school's examination rules: exactly one row per school. Reading never writes: with no row, ``load()``
    returns the defaults. Two-person publishing is off by default, so nothing changes until a school turns it on."""

    EDITABLE_FIELDS = (
        "require_separate_publisher", "show_rank_to_families", "report_card_style", "recheck_fee",
        "require_marks_approval", "min_paper_gap_enabled", "min_paper_gap_minutes", "script_handover_enabled",
    )
    MIN_PAPER_GAP_RANGE = (5, 240)
    REAPPROVAL_POLICIES = (("controller", "Controller approves again"),)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    singleton = models.BooleanField(default=True, unique=True, editable=False)
    # When on, one person requests publication of an examination's results and a different person publishes them.
    require_separate_publisher = models.BooleanField(default=False)
    # When on, a student's section rank is shown on the report card that students and parents see. Off by default:
    # many schools do not publish ranks to families.
    show_rank_to_families = models.BooleanField(default=False)
    # How the printed report card is laid out. "standard" is the original layout; "cbse" and "state" follow the
    # common Indian board formats.
    REPORT_CARD_STYLES = (("standard", "Standard"), ("cbse", "CBSE style"), ("state", "State board style"))
    report_card_style = models.CharField(max_length=10, choices=REPORT_CARD_STYLES, default="standard")
    # What a family pays to ask for a recheck of one mark. Zero means rechecks are free.
    recheck_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    # When on, every paper's marks go teacher -> HOD -> examination controller before results can be published
    # (examinations.approval). Off by default: existing schools keep today's behaviour until they turn it on.
    require_marks_approval = models.BooleanField(default=False)
    # What an authorized adjustment (grace, moderation, recheck) to an approved, unpublished paper requires.
    reapproval_after_adjustment = models.CharField(max_length=12, choices=REAPPROVAL_POLICIES, default="controller")
    # When on, two papers of the same section on the same day must be at least min_paper_gap_minutes apart, from the
    # end of the earlier paper to the start of the later one (exactly the gap is allowed). Off by default. The minutes
    # are kept while the rule is off, so turning it back on restores the school's chosen gap.
    min_paper_gap_enabled = models.BooleanField(default=False)
    min_paper_gap_minutes = models.PositiveSmallIntegerField(default=30)
    # When on, invigilators hand each room's answer scripts to the Exam Cell through examinations.handover, with a
    # custody record. Off by default. Switching it off never removes custody records; it is refused while any batch
    # is in transit, so nothing is left half-handed-over.
    script_handover_enabled = models.BooleanField(default=False)
    updated_by_user_id = models.UUIDField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "Examination settings"
        constraints = [
            models.CheckConstraint(condition=models.Q(singleton=True), name="exam_settings_singleton_true"),
            models.CheckConstraint(
                condition=models.Q(min_paper_gap_minutes__gte=5, min_paper_gap_minutes__lte=240),
                name="exam_settings_paper_gap_range",
            ),
        ]

    @classmethod
    def load(cls):
        return cls.objects.filter(singleton=True).first() or cls()


class TermWeightage(models.Model):
    """
    Configurable term weightage per academic year and class level.
    Used to consolidate multi-term examinations into a final composite academic score
    (e.g., Periodic Test 10% + Mid-Term 30% + Final 60% = 100%).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    academic_year = models.CharField(max_length=20)
    academic_year_ref = models.ForeignKey(
        "academics.AcademicYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    level = models.ForeignKey(
        "academics.AcademicLevel", on_delete=models.CASCADE, related_name="term_weightages"
    )
    examination = models.ForeignKey(
        Examination, on_delete=models.CASCADE, related_name="term_weightages"
    )
    weightage_percentage = models.DecimalField(max_digits=5, decimal_places=2)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("academic_year", "level", "examination")
        ordering = ["examination__start_date", "examination__name"]

    def __str__(self):
        return f"{self.level.name} - {self.examination.name} ({self.weightage_percentage}%) [{self.academic_year}]"

    def clean(self):
        if self.weightage_percentage is not None:
            if self.weightage_percentage <= 0 or self.weightage_percentage > 100:
                raise ValidationError({"weightage_percentage": "Weightage percentage must be between 0 and 100."})


class CoScholasticActivity(models.Model):
    """
    Co-scholastic domains prescribed by boards/schools
    (e.g., Art Education, Work Education, Health & Physical Education, Discipline).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100, unique=True)
    code = models.CharField(max_length=30, blank=True, default="")
    description = models.CharField(max_length=255, blank=True, default="")
    order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "name"]
        verbose_name_plural = "Co-scholastic activities"

    def __str__(self):
        return self.name


class CoScholasticGrade(models.Model):
    """
    Direct letter grade awarded to a student in a co-scholastic activity for an examination.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        "students.Student", on_delete=models.CASCADE, related_name="co_scholastic_grades"
    )
    examination = models.ForeignKey(
        Examination, on_delete=models.CASCADE, related_name="co_scholastic_grades"
    )
    activity = models.ForeignKey(
        CoScholasticActivity, on_delete=models.CASCADE, related_name="grades"
    )
    grade = models.CharField(max_length=10)
    remarks = models.CharField(max_length=255, blank=True, default="")
    recorded_by = models.ForeignKey(
        "staff.StaffMember",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recorded_co_scholastic_grades",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("student", "examination", "activity")
        ordering = ["activity__order", "activity__name"]

    def __str__(self):
        return f"{self.student} - {self.activity.name}: {self.grade} ({self.examination.name})"


class ExamSitting(models.Model):
    """All the papers of one examination that start at the same date and time. Rooms and invigilators are
    allocated per sitting. Rows are created and kept in step with the schedules by allocation.sync_sittings."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name="sittings")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["date", "start_time"]
        constraints = [
            models.UniqueConstraint(fields=["examination", "date", "start_time"], name="uniq_exam_sitting_slot"),
        ]

    def __str__(self):
        return f"{self.examination} {self.date} {self.start_time:%H:%M}"


class ExamSeat(models.Model):
    """One student's seat for a sitting, for the paper they are sitting there."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sitting = models.ForeignKey(ExamSitting, on_delete=models.CASCADE, related_name="seats")
    room = models.ForeignKey("timetable.Room", on_delete=models.PROTECT, related_name="exam_seats")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="exam_seats")
    schedule = models.ForeignKey(ExamSchedule, on_delete=models.CASCADE, related_name="seats")
    seat_number = models.PositiveIntegerField()

    # Who sat the paper, as the invigilator recorded it in the hall. Blank until marked. A late student sat the paper:
    # they count as present for marks and as an expected script, and carry the time they arrived.
    class HallStatus(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"

    # The statuses that mean the student sat the paper. Count attendance with this, never with "present" alone.
    ATTENDED = ("present", "late")

    hall_status = models.CharField(max_length=10, choices=HallStatus.choices, blank=True, default="")
    # When a late student arrived: a time of day in the school's timezone. Set only for late, empty otherwise.
    hall_arrival_time = models.TimeField(null=True, blank=True)
    hall_marked_by_user_id = models.UUIDField(null=True, blank=True)
    hall_marked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["room__name", "seat_number"]
        constraints = [
            models.UniqueConstraint(fields=["sitting", "student"], name="uniq_exam_seat_student"),
            models.UniqueConstraint(fields=["sitting", "room", "seat_number"], name="uniq_exam_seat_position"),
            # An arrival time exactly when the student is late.
            models.CheckConstraint(
                condition=(models.Q(hall_status="late") & models.Q(hall_arrival_time__isnull=False))
                | (~models.Q(hall_status="late") & models.Q(hall_arrival_time__isnull=True)),
                name="exam_seat_arrival_time_only_when_late",
            ),
        ]


class ExamInvigilation(models.Model):
    """A staff member's duty in a room for a sitting."""

    class Role(models.TextChoices):
        CHIEF = "chief", "Chief invigilator"
        INVIGILATOR = "invigilator", "Invigilator"
        RELIEF = "relief", "Relief"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sitting = models.ForeignKey(ExamSitting, on_delete=models.CASCADE, related_name="invigilations")
    room = models.ForeignKey("timetable.Room", on_delete=models.PROTECT, related_name="exam_invigilations")
    # PROTECT: a staff record that has an exam duty on file is part of the exam record.
    staff = models.ForeignKey("staff.StaffMember", on_delete=models.PROTECT, related_name="exam_invigilations")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.INVIGILATOR)
    created_by_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["room__name", "role"]
        constraints = [
            models.UniqueConstraint(fields=["sitting", "staff"], name="uniq_exam_duty_staff_per_sitting"),
        ]


class MalpracticeCase(models.Model):
    """A report that a student cheated, and what the school decided. One case per student per paper. Reporting does
    not change the student's marks: they change only when the decision cancels them."""

    class Status(models.TextChoices):
        REPORTED = "reported", "Reported"
        DECIDED = "decided", "Decided"

    class Decision(models.TextChoices):
        DISMISSED = "dismissed", "Dismissed, no action"
        WARNING = "warning", "Warning, marks stand"
        MARKS_CANCELLED = "marks_cancelled", "This paper's marks cancelled"
        ALL_PAPERS_CANCELLED = "all_papers_cancelled", "All papers in this examination cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name="malpractice_cases")
    schedule = models.ForeignKey(ExamSchedule, on_delete=models.CASCADE, related_name="malpractice_cases")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="malpractice_cases")

    description = models.TextField(help_text="What happened")
    evidence_notes = models.TextField(blank=True, help_text="What was found: items, witnesses, answer-sheet notes")
    reported_by_user_id = models.UUIDField(null=True, blank=True)
    reported_by_name = models.CharField(max_length=150, blank=True)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.REPORTED, db_index=True)
    decision = models.CharField(max_length=20, choices=Decision.choices, blank=True)
    decision_notes = models.TextField(blank=True)
    decided_by_user_id = models.UUIDField(null=True, blank=True)
    decided_by_name = models.CharField(max_length=150, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["schedule", "student"], name="uniq_malpractice_case_per_paper"),
        ]


class SupplementaryCandidate(models.Model):
    """One student's right to re-sit one subject in a supplementary examination, because they failed or missed it in
    the original. Only candidates can be given marks in that examination's paper for the subject."""

    class Reason(models.TextChoices):
        FAILED = "failed", "Failed"
        ABSENT = "absent", "Absent"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name="supplementary_candidates")
    student = models.ForeignKey("students.Student", on_delete=models.CASCADE, related_name="supplementary_candidacies")
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, related_name="supplementary_candidacies")
    reason = models.CharField(max_length=10, choices=Reason.choices)
    original_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["subject__name", "student__enrollment_id"]
        constraints = [
            models.UniqueConstraint(fields=["examination", "student", "subject"], name="uniq_supplementary_candidate"),
        ]


class ExamRoomReport(models.Model):
    """The invigilator's report for one room at one sitting: how many answer scripts were collected, and anything
    that went wrong. One per room per sitting; resubmitting replaces it."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sitting = models.ForeignKey(ExamSitting, on_delete=models.CASCADE, related_name="room_reports")
    room = models.ForeignKey("timetable.Room", on_delete=models.PROTECT, related_name="exam_room_reports")
    scripts_collected = models.PositiveIntegerField()
    incidents = models.TextField(blank=True)
    submitted_by_user_id = models.UUIDField(null=True, blank=True)
    submitted_by_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["sitting__date", "sitting__start_time", "room__name"]
        constraints = [
            models.UniqueConstraint(fields=["sitting", "room"], name="uniq_exam_room_report"),
        ]



# --- Marks approval (teacher -> HOD -> examination controller) -----------------------------------------------
# Used only when ExaminationSettings.require_marks_approval is on. The rules live in examinations.approval.


class ExamResponsibility(models.Model):
    """Who may review (HOD) or finally approve (controller) marks, and for what.

    A HOD covers one subject, optionally only one class level; a controller covers the whole school or one class
    level. Each assignment is for one academic year and a date range. Assignments are deactivated, never deleted,
    so the record of who was responsible stays."""

    class Kind(models.TextChoices):
        HOD = "hod", "Head of department"
        CONTROLLER = "controller", "Examination controller"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=12, choices=Kind.choices)
    staff_member = models.ForeignKey("staff.StaffMember", on_delete=models.PROTECT, related_name="exam_responsibilities")
    subject = models.ForeignKey("academics.Subject", on_delete=models.PROTECT, null=True, blank=True,
                                related_name="exam_responsibilities")
    level = models.ForeignKey("academics.AcademicLevel", on_delete=models.PROTECT, null=True, blank=True,
                              related_name="exam_responsibilities")
    academic_year = models.ForeignKey("academics.AcademicYear", on_delete=models.PROTECT,
                                      related_name="exam_responsibilities")
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_by_user_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    deactivated_by_user_id = models.UUIDField(null=True, blank=True)
    deactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["kind", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(kind="hod", subject__isnull=False) | models.Q(kind="controller", subject__isnull=True)),
                name="exam_resp_subject_matches_kind",
            ),
            models.CheckConstraint(
                condition=models.Q(valid_to__isnull=True) | models.Q(valid_to__gte=models.F("valid_from")),
                name="exam_resp_valid_dates",
            ),
            # One active assignment per person and scope. NULLs are distinct in a unique index, so scopes with
            # no level get their own constraints below.
            models.UniqueConstraint(
                fields=["kind", "staff_member", "subject", "level", "academic_year"],
                condition=models.Q(is_active=True), name="uniq_active_exam_resp",
            ),
            models.UniqueConstraint(
                fields=["kind", "staff_member", "subject", "academic_year"],
                condition=models.Q(is_active=True, level__isnull=True), name="uniq_active_exam_resp_all_levels",
            ),
            models.UniqueConstraint(
                fields=["kind", "staff_member", "academic_year"],
                condition=models.Q(is_active=True, subject__isnull=True, level__isnull=True),
                name="uniq_active_exam_resp_schoolwide",
            ),
            # Level-restricted controllers (no subject): one active row per person, level and year.
            models.UniqueConstraint(
                fields=["kind", "staff_member", "level", "academic_year"],
                condition=models.Q(is_active=True, subject__isnull=True), name="uniq_active_exam_resp_no_subject",
            ),
        ]
        indexes = [
            models.Index(fields=["kind", "academic_year", "is_active"], name="exam_resp_kind_year_idx"),
            models.Index(fields=["subject", "level"], name="exam_resp_scope_idx"),
        ]


class MarksSubmission(models.Model):
    """Where one paper's marks are in the approval workflow. One row per paper (ExamSchedule).

    ``version`` counts the marks under review: it goes up when a returned paper is submitted again and when an
    authorized adjustment changes approved marks. ``marks_digest`` is a SHA-256 of the paper's marks at the last
    transition, recalculated on every action, so an approval can never refer to marks that changed since."""

    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        HOD_APPROVED = "hod_approved", "HOD approved"
        CONTROLLER_APPROVED = "controller_approved", "Controller approved"
        RETURNED = "returned", "Returned for correction"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    schedule = models.OneToOneField(ExamSchedule, on_delete=models.PROTECT, related_name="marks_submission")
    state = models.CharField(max_length=20, choices=State.choices, default=State.DRAFT, db_index=True)
    version = models.PositiveIntegerField(default=1)
    marks_digest = models.CharField(max_length=64, blank=True)
    # The version the HOD approved. The controller must be a different person from that HOD approver.
    hod_approved_version = models.PositiveIntegerField(null=True, blank=True)
    submitted_by_user_id = models.UUIDField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    hod_decided_by_user_id = models.UUIDField(null=True, blank=True)
    hod_decided_at = models.DateTimeField(null=True, blank=True)
    controller_decided_by_user_id = models.UUIDField(null=True, blank=True)
    controller_decided_at = models.DateTimeField(null=True, blank=True)
    # After publication an adjustment cannot hold back the refreshed result, which families already see. The
    # controller's later note is an acknowledgment, kept apart from approval.
    needs_acknowledgment = models.BooleanField(default=False)
    acknowledged_by_user_id = models.UUIDField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class MarksSubmissionEvent(models.Model):
    """Append-only history of a paper's approval workflow. Rows are never updated or deleted."""

    class Action(models.TextChoices):
        INITIALIZED = "initialized", "Approval started for existing marks"
        SUBMIT = "submit", "Submitted"
        HOD_APPROVE = "hod_approve", "Approved by HOD"
        HOD_RETURN = "hod_return", "Returned by HOD"
        CONTROLLER_APPROVE = "controller_approve", "Approved by controller"
        CONTROLLER_RETURN = "controller_return", "Returned by controller"
        REOPEN = "reopen", "Reopened by controller"
        ADJUSTED = "adjusted", "Adjusted after approval"
        ACKNOWLEDGE = "acknowledge", "Post-publication adjustment acknowledged"

    class Capacity(models.TextChoices):
        TEACHER = "teacher", "Teacher"
        HOD = "hod", "HOD"
        CONTROLLER = "controller", "Controller"
        OWNER = "owner", "Owner"
        SYSTEM = "system", "System"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    submission = models.ForeignKey(MarksSubmission, on_delete=models.PROTECT, related_name="events")
    version = models.PositiveIntegerField()
    action = models.CharField(max_length=20, choices=Action.choices)
    from_state = models.CharField(max_length=20, blank=True)
    to_state = models.CharField(max_length=20)
    actor_user_id = models.UUIDField(null=True, blank=True)
    actor_capacity = models.CharField(max_length=12, choices=Capacity.choices)
    comment = models.CharField(max_length=500, blank=True)
    marks_digest = models.CharField(max_length=64, blank=True)
    mark_count = models.PositiveIntegerField(default=0)
    gaps = models.JSONField(default=list, blank=True)
    gap_reason = models.CharField(max_length=500, blank=True)
    snapshot = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["submission", "created_at"], name="marks_sub_event_idx")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Approval history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Approval history is append-only.")


# --- Answer-script handover (examinations.handover) ----------------------------------------------------------
# A room's scripts travel as one batch from the invigilator to the Exam Cell. Every move is a ScriptTransfer, every
# action an append-only ScriptHandoverEvent, and every shortfall a ScriptDiscrepancy. Nothing here is ever deleted:
# the examination, sitting, room, papers and the batch itself are all held with PROTECT.
#
# Counts on a paper line (the rules are in handover.py):
#   expected = seats for that paper in the room at the sitting, minus students the hall marked absent
#   declared = ordinary + damaged + malpractice (one physical script is in exactly one of the three)
#   received = the same three classes, as counted by the Exam Cell


class ScriptBatch(models.Model):
    class Kind(models.TextChoices):
        ROOM = "room", "Room batch"  # C1. Paper-wise batches (C2) will be another kind of the same model.

    class State(models.TextChoices):
        PREPARED = "prepared", "Prepared"
        SENT = "sent", "Sent to the Exam Cell"
        REFUSED = "refused", "Refused by the Exam Cell"
        RECEIVED = "received", "Received"
        PARTIALLY_RECEIVED = "partially_received", "Partially received"

    class Holder(models.TextChoices):
        INVIGILATOR = "invigilator", "Invigilator"
        EXAM_CELL = "exam_cell", "Exam Cell"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.ROOM)
    examination = models.ForeignKey(Examination, on_delete=models.PROTECT, related_name="script_batches")
    sitting = models.ForeignKey(ExamSitting, on_delete=models.PROTECT, null=True, blank=True, related_name="script_batches")
    room = models.ForeignKey("timetable.Room", on_delete=models.PROTECT, null=True, blank=True, related_name="script_batches")
    state = models.CharField(max_length=20, choices=State.choices, default=State.PREPARED, db_index=True)
    # Who physically has the scripts now. The Exam Cell holds them only once a receiver has acknowledged them.
    holder_kind = models.CharField(max_length=12, choices=Holder.choices, default=Holder.INVIGILATOR)
    holder_user_id = models.UUIDField(null=True, blank=True)
    holder_name = models.CharField(max_length=150, blank=True)
    # Goes up on every change; a request naming an older version is refused (409), so no update is lost.
    version = models.PositiveIntegerField(default=1)
    # Why fewer scripts are declared than expected (required when they are).
    shortfall_note = models.CharField(max_length=500, blank=True)
    created_by_user_id = models.UUIDField(null=True, blank=True)
    created_by_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            # BD1: one batch per room per sitting.
            models.UniqueConstraint(fields=["sitting", "room"], condition=models.Q(kind="room"), name="uniq_script_batch_room"),
            models.CheckConstraint(
                condition=~models.Q(kind="room") | models.Q(sitting__isnull=False, room__isnull=False),
                name="script_batch_room_has_sitting_and_room",
            ),
            models.CheckConstraint(
                condition=models.Q(state__in=["prepared", "sent", "refused", "received", "partially_received"]),
                name="script_batch_state_valid",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="script_batch_version_positive"),
        ]
        indexes = [models.Index(fields=["examination", "state"], name="script_batch_exam_state_idx")]


class ScriptBatchLine(models.Model):
    """One paper's scripts inside a batch. The received counts stay empty until the Exam Cell counts them."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(ScriptBatch, on_delete=models.PROTECT, related_name="lines")
    schedule = models.ForeignKey(ExamSchedule, on_delete=models.PROTECT, related_name="script_lines")
    expected_count = models.PositiveIntegerField()
    declared_ordinary = models.PositiveIntegerField()
    declared_damaged = models.PositiveIntegerField()
    declared_malpractice = models.PositiveIntegerField()
    received_ordinary = models.PositiveIntegerField(null=True, blank=True)
    received_damaged = models.PositiveIntegerField(null=True, blank=True)
    received_malpractice = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["schedule__subject__name", "schedule__section__name"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "schedule"], name="uniq_script_line_paper"),
            # All three received counts are recorded together, or none is.
            models.CheckConstraint(
                condition=models.Q(received_ordinary__isnull=True, received_damaged__isnull=True, received_malpractice__isnull=True)
                | models.Q(received_ordinary__isnull=False, received_damaged__isnull=False, received_malpractice__isnull=False),
                name="script_line_received_together",
            ),
            # Received never exceeds declared, class by class (C1 has no extra-script or reclassification flow).
            models.CheckConstraint(
                condition=models.Q(received_ordinary__isnull=True)
                | models.Q(received_ordinary__lte=models.F("declared_ordinary"), received_damaged__lte=models.F("declared_damaged"),
                           received_malpractice__lte=models.F("declared_malpractice")),
                name="script_line_received_within_declared",
            ),
        ]

    @property
    def declared_total(self):
        return self.declared_ordinary + self.declared_damaged + self.declared_malpractice


class ScriptTransfer(models.Model):
    """One move of a batch from its holder to another. A closed transfer is kept exactly as it was closed."""

    class State(models.TextChoices):
        SENT = "sent", "In transit"
        RECEIVED = "received", "Received"
        PARTIALLY_RECEIVED = "partially_received", "Partially received"
        REFUSED = "refused", "Refused"
        CANCELLED = "cancelled", "Cancelled by the sender"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(ScriptBatch, on_delete=models.PROTECT, related_name="transfers")
    # A transfer sent again after a refusal or a cancellation points at the one it follows.
    previous = models.ForeignKey("self", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    from_kind = models.CharField(max_length=12, choices=ScriptBatch.Holder.choices, default=ScriptBatch.Holder.INVIGILATOR)
    to_kind = models.CharField(max_length=12, choices=ScriptBatch.Holder.choices, default=ScriptBatch.Holder.EXAM_CELL)
    state = models.CharField(max_length=20, choices=State.choices, default=State.SENT, db_index=True)
    batch_version = models.PositiveIntegerField()  # the batch version this transfer was sent at
    request_key = models.CharField(max_length=64)
    sent_by_user_id = models.UUIDField()
    sent_by_name = models.CharField(max_length=150, blank=True)
    sent_at = models.DateTimeField()
    declared = models.JSONField(default=list)  # [{schedule, ordinary, damaged, malpractice}] as sent
    received = models.JSONField(null=True, blank=True)  # the same shape, as counted on receipt
    received_by_user_id = models.UUIDField(null=True, blank=True)
    received_by_name = models.CharField(max_length=150, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    receipt_note = models.CharField(max_length=500, blank=True)
    refusal_reason = models.CharField(max_length=500, blank=True)
    cancellation_reason = models.CharField(max_length=500, blank=True)
    closed_by_user_id = models.UUIDField(null=True, blank=True)
    closed_by_name = models.CharField(max_length=150, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sent_at"]
        constraints = [
            models.UniqueConstraint(fields=["batch"], condition=models.Q(state="sent"), name="uniq_script_transfer_open"),
            models.UniqueConstraint(fields=["batch", "request_key"], name="uniq_script_transfer_request"),
            # BD4: the receiver is never the sender.
            models.CheckConstraint(
                condition=models.Q(received_by_user_id__isnull=True) | ~models.Q(received_by_user_id=models.F("sent_by_user_id")),
                name="script_transfer_receiver_not_sender",
            ),
        ]


class AppendOnlyQuerySet(models.QuerySet):
    """Bulk update() and delete() refused too, not only save() and delete() on one row."""

    def update(self, **kwargs):
        raise ValueError("Script handover history is append-only.")

    def delete(self):
        raise ValueError("Script handover history is append-only.")


class ScriptHandoverEvent(models.Model):
    """Append-only history of a batch. Rows are never updated or deleted."""

    class Action(models.TextChoices):
        PREPARED = "prepared", "Prepared"
        UPDATED = "updated", "Counts changed"
        SENT = "sent", "Sent to the Exam Cell"
        RECEIVED = "received", "Received"
        PARTIALLY_RECEIVED = "partially_received", "Partially received"
        REFUSED = "refused", "Refused"
        CANCELLED = "cancelled", "Transfer cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(ScriptBatch, on_delete=models.PROTECT, related_name="events")
    transfer = models.ForeignKey(ScriptTransfer, on_delete=models.PROTECT, null=True, blank=True, related_name="events")
    action = models.CharField(max_length=20, choices=Action.choices)
    from_state = models.CharField(max_length=20, blank=True)
    to_state = models.CharField(max_length=20)
    batch_version = models.PositiveIntegerField()  # the version this action produced
    request_key = models.CharField(max_length=64, blank=True)
    actor_user_id = models.UUIDField(null=True, blank=True)
    actor_name = models.CharField(max_length=150, blank=True)
    note = models.CharField(max_length=500, blank=True)
    counts_before = models.JSONField(null=True, blank=True)
    counts_after = models.JSONField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["created_at", "batch_version"]
        constraints = [
            # A retried request (same key) is answered from the first one, never recorded twice.
            models.UniqueConstraint(fields=["batch", "request_key"], condition=~models.Q(request_key=""),
                                    name="uniq_script_event_request"),
        ]
        indexes = [models.Index(fields=["batch", "created_at"], name="script_event_batch_idx"),
                   models.Index(fields=["request_key"], name="script_event_key_idx")]  # keys are checked school-wide

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Script handover history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Script handover history is append-only.")


class ScriptDiscrepancy(models.Model):
    """A shortfall between what should have travelled and what did, for one paper line. Recorded automatically and
    kept as recorded. Resolving it is a later phase (C3), which must add its own fields, never overwrite these."""

    class Category(models.TextChoices):
        SHORT_AT_SEND = "short_at_send", "Fewer scripts sent than expected"
        MISSING_ORDINARY = "missing_ordinary", "Ordinary scripts missing on receipt"
        MISSING_DAMAGED = "missing_damaged", "Damaged scripts missing on receipt"
        MISSING_MALPRACTICE = "missing_malpractice", "Malpractice-seized scripts missing on receipt"
        # C2: the evaluator counted fewer scripts than the Exam Cell issued.
        EVALUATOR_MISSING_ORDINARY = "evaluator_missing_ordinary", "Ordinary scripts missing at the evaluator"
        EVALUATOR_MISSING_DAMAGED = "evaluator_missing_damaged", "Damaged scripts missing at the evaluator"
        EVALUATOR_MISSING_MALPRACTICE = "evaluator_missing_malpractice", "Malpractice-seized scripts missing at the evaluator"
        # C3: the evaluator returned fewer scripts than they held, or the Exam Cell received fewer than were returned.
        RETURN_SHORT_ORDINARY = "return_short_ordinary", "Ordinary scripts not returned by the evaluator"
        RETURN_SHORT_DAMAGED = "return_short_damaged", "Damaged scripts not returned by the evaluator"
        RETURN_SHORT_MALPRACTICE = "return_short_malpractice", "Malpractice-seized scripts not returned by the evaluator"
        RETURN_MISSING_ORDINARY = "return_missing_ordinary", "Returned ordinary scripts missing at the Exam Cell"
        RETURN_MISSING_DAMAGED = "return_missing_damaged", "Returned damaged scripts missing at the Exam Cell"
        RETURN_MISSING_MALPRACTICE = "return_missing_malpractice", "Returned malpractice-seized scripts missing at the Exam Cell"

    class Resolution(models.TextChoices):
        FOUND = "found", "Found"
        CONFIRMED_MISSING = "confirmed_missing", "Confirmed missing"
        RECORDED_IN_ERROR = "recorded_in_error", "Recorded in error"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        RESOLVED = "resolved", "Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # A room-to-Exam-Cell shortfall (C1) has batch, line and transfer; an Exam-Cell-to-evaluator one (C2) has evaluation
    # and evaluation_issue; an evaluator-to-Exam-Cell one (C3) has evaluation and evaluation_return.
    batch = models.ForeignKey(ScriptBatch, on_delete=models.PROTECT, related_name="discrepancies", null=True, blank=True)
    line = models.ForeignKey(ScriptBatchLine, on_delete=models.PROTECT, related_name="discrepancies", null=True, blank=True)
    transfer = models.ForeignKey(ScriptTransfer, on_delete=models.PROTECT, related_name="discrepancies", null=True,
                                 blank=True)
    evaluation = models.ForeignKey("PaperEvaluation", on_delete=models.PROTECT, related_name="discrepancies", null=True,
                                   blank=True)
    # The issue (original or supplementary) the evaluator counted short against. Set together with ``evaluation``.
    evaluation_issue = models.ForeignKey("EvaluationIssue", on_delete=models.PROTECT, related_name="discrepancies",
                                         null=True, blank=True)
    # C3: the return (original or supplementary) the shortfall was found on. Set together with ``evaluation``.
    evaluation_return = models.ForeignKey("EvaluationReturn", on_delete=models.PROTECT, related_name="discrepancies",
                                          null=True, blank=True)
    category = models.CharField(max_length=32, choices=Category.choices)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    # short_at_send: expected (should_be) against declared total (actual). missing_*: declared against received.
    should_be = models.PositiveIntegerField()
    actual = models.PositiveIntegerField()
    difference = models.PositiveIntegerField()
    explanation = models.CharField(max_length=500)
    recorded_by_user_id = models.UUIDField(null=True, blank=True)
    recorded_by_name = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # C3 resolution: added beside the record, never changing what was recorded above.
    resolution = models.CharField(max_length=20, choices=Resolution.choices, blank=True)
    resolution_note = models.CharField(max_length=500, blank=True)
    resolved_by_user_id = models.UUIDField(null=True, blank=True)
    resolved_by_name = models.CharField(max_length=150, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(models.Q(status="open", resolution="", resolved_at__isnull=True)
                           | (models.Q(status="resolved", resolved_at__isnull=False)
                              & ~models.Q(resolution="") & ~models.Q(resolution_note=""))),
                name="script_discrepancy_resolution_complete",
            ),
            models.CheckConstraint(
                condition=models.Q(actual__lt=models.F("should_be"))
                & models.Q(difference=models.F("should_be") - models.F("actual")),
                name="script_discrepancy_is_a_shortfall",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(batch__isnull=False, line__isnull=False, transfer__isnull=False, evaluation__isnull=True,
                             evaluation_issue__isnull=True, evaluation_return__isnull=True)
                    | models.Q(batch__isnull=True, line__isnull=True, transfer__isnull=True, evaluation__isnull=False,
                               evaluation_issue__isnull=False, evaluation_return__isnull=True)
                    | models.Q(batch__isnull=True, line__isnull=True, transfer__isnull=True, evaluation__isnull=False,
                               evaluation_issue__isnull=True, evaluation_return__isnull=False)
                ),
                name="script_discrepancy_one_source",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            before = type(self).objects.filter(pk=self.pk).values(*DISCREPANCY_FIXED_FIELDS).first()
            if before and any(before[f] != getattr(self, f) for f in DISCREPANCY_FIXED_FIELDS):
                raise ValueError("A recorded shortfall cannot be changed; resolve it instead.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Recorded shortfalls are never deleted.")


DISCREPANCY_FIXED_FIELDS = (
    "batch_id", "line_id", "transfer_id", "evaluation_id", "evaluation_issue_id", "evaluation_return_id", "category",
    "should_be", "actual", "difference", "explanation", "recorded_by_user_id", "recorded_by_name", "created_at",
)


# --- Evaluator assignment and issue (examinations.evaluation, Feature C2) ---------------------------------------
# One PaperEvaluation per paper: who evaluates its scripts, and the custody step from the Exam Cell to that evaluator.
#   assigned -> issued -> acknowledged | partially_acknowledged
#            <- (issue cancelled before acknowledgment)
# Reassignment is possible only while assigned. Returning scripts after marking is deferred.


class PaperEvaluation(models.Model):
    class State(models.TextChoices):
        ASSIGNED = "assigned", "Assigned"
        ISSUED = "issued", "Issued to evaluator"
        ACKNOWLEDGED = "acknowledged", "Acknowledged by evaluator"
        PARTIALLY_ACKNOWLEDGED = "partially_acknowledged", "Acknowledged with scripts missing"
        # C3: the evaluator returned the scripts and the Exam Cell has not received them yet; then received.
        RETURNED = "returned", "Returned, waiting for the Exam Cell"
        RECEIVED_BACK = "received_back", "Back with the Exam Cell"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    examination = models.ForeignKey(Examination, on_delete=models.PROTECT, related_name="evaluations")
    schedule = models.OneToOneField(ExamSchedule, on_delete=models.PROTECT, related_name="evaluation")
    state = models.CharField(max_length=24, choices=State.choices, default=State.ASSIGNED)
    version = models.PositiveIntegerField(default=1)
    evaluator = models.ForeignKey("staff.StaffMember", on_delete=models.PROTECT, related_name="paper_evaluations")
    evaluator_user_id = models.UUIDField(null=True, blank=True)
    evaluator_name = models.CharField(max_length=150)
    # Conflict warnings found when the evaluator was assigned (BD-C2-3: warnings only), as shown to the assigner.
    assignment_warnings = models.JSONField(default=list, blank=True)
    assigned_by_user_id = models.UUIDField(null=True, blank=True)
    assigned_by_name = models.CharField(max_length=150, blank=True)
    assigned_at = models.DateTimeField()
    # What the Exam Cell held and issued, {ordinary, damaged, malpractice}, and the warnings acknowledged at issue.
    issued = models.JSONField(null=True, blank=True)
    issue_warnings = models.JSONField(default=list, blank=True)
    issued_by_user_id = models.UUIDField(null=True, blank=True)
    issued_by_name = models.CharField(max_length=150, blank=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    acknowledged = models.JSONField(null=True, blank=True)
    acknowledgment_note = models.CharField(max_length=500, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(state__in=["assigned", "issued", "acknowledged", "partially_acknowledged", "returned",
                                              "received_back"]),
                name="paper_evaluation_state_valid",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="paper_evaluation_version_positive"),
            models.CheckConstraint(
                condition=models.Q(state="assigned") | models.Q(issued__isnull=False, issued_at__isnull=False),
                name="paper_evaluation_issued_has_counts",
            ),
            # ``issued`` / ``acknowledged`` describe the original issue (kept for older clients); with supplementary
            # issues the summary state can be "issued" while the original is already acknowledged.
            models.CheckConstraint(
                condition=models.Q(acknowledged__isnull=True) | models.Q(issued__isnull=False),
                name="paper_evaluation_ack_needs_issue",
            ),
        ]
        indexes = [models.Index(fields=["examination", "state"], name="paper_evaluation_exam_idx")]


ISSUE_FIXED_FIELDS = ("evaluation_id", "number", "kind", "counts", "warnings", "issued_by_user_id", "issued_by_name",
                      "issued_at", "request_key")


class EvaluationIssue(models.Model):
    """One handover of scripts from the Exam Cell to the evaluator: the original issue, or a supplementary one for
    scripts the Exam Cell received after it. Never deleted; what was issued never changes. Only its own outcome is
    recorded later (acknowledged, or cancelled before that), so cancelling one issue never touches another."""

    class Kind(models.TextChoices):
        ORIGINAL = "original", "Original issue"
        SUPPLEMENTARY = "supplementary", "Supplementary issue"

    class State(models.TextChoices):
        ISSUED = "issued", "Waiting for acknowledgment"
        ACKNOWLEDGED = "acknowledged", "Acknowledged"
        PARTIALLY_ACKNOWLEDGED = "partially_acknowledged", "Acknowledged with scripts missing"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evaluation = models.ForeignKey(PaperEvaluation, on_delete=models.PROTECT, related_name="issues")
    number = models.PositiveIntegerField()
    kind = models.CharField(max_length=16, choices=Kind.choices)
    state = models.CharField(max_length=24, choices=State.choices, default=State.ISSUED)
    version = models.PositiveIntegerField(default=1)
    counts = models.JSONField()  # {ordinary, damaged, malpractice} handed over in this issue
    warnings = models.JSONField(default=list, blank=True)  # confirmed at issue, and conflicts checked at issue
    issued_by_user_id = models.UUIDField(null=True, blank=True)
    issued_by_name = models.CharField(max_length=150, blank=True)
    issued_at = models.DateTimeField()
    request_key = models.CharField(max_length=64, blank=True)
    acknowledged = models.JSONField(null=True, blank=True)
    acknowledgment_note = models.CharField(max_length=500, blank=True)
    acknowledged_by_user_id = models.UUIDField(null=True, blank=True)
    acknowledged_by_name = models.CharField(max_length=150, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=500, blank=True)
    cancelled_by_user_id = models.UUIDField(null=True, blank=True)
    cancelled_by_name = models.CharField(max_length=150, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["evaluation", "number"]
        constraints = [
            models.UniqueConstraint(fields=["evaluation", "number"], name="uniq_evaluation_issue_number"),
            # Approved decision 1: at most one issue per paper waits for acknowledgment at a time.
            models.UniqueConstraint(fields=["evaluation"], condition=models.Q(state="issued"),
                                    name="uniq_evaluation_open_issue"),
            models.CheckConstraint(
                condition=models.Q(state__in=["issued", "acknowledged", "partially_acknowledged", "cancelled"]),
                name="evaluation_issue_state_valid",
            ),
            models.CheckConstraint(
                condition=(models.Q(state__in=["acknowledged", "partially_acknowledged"], acknowledged__isnull=False,
                                    acknowledged_at__isnull=False)
                           | models.Q(~models.Q(state__in=["acknowledged", "partially_acknowledged"]),
                                      acknowledged__isnull=True)),
                name="evaluation_issue_acknowledged_has_counts",
            ),
            models.CheckConstraint(
                condition=(models.Q(state="cancelled", cancelled_at__isnull=False) & ~models.Q(cancellation_reason="")
                           | models.Q(~models.Q(state="cancelled"), cancelled_at__isnull=True)),
                name="evaluation_issue_cancelled_has_reason",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="evaluation_issue_version_positive"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            before = type(self).objects.filter(pk=self.pk).values(*ISSUE_FIXED_FIELDS).first()
            if before and any(before[f] != getattr(self, f) for f in ISSUE_FIXED_FIELDS):
                raise ValueError("What an issue handed over cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Evaluation issues are never deleted.")


RETURN_FIXED_FIELDS = ("evaluation_id", "number", "kind", "held", "counts", "note", "returned_by_user_id",
                       "returned_by_name", "returned_at", "request_key")


class EvaluationReturn(models.Model):
    """C3: one handover of scripts back from the evaluator to the Exam Cell - the original return, or a supplementary
    one for scripts issued after it. Never deleted; what was returned never changes. ``held`` is what the evaluator
    held at the time, so a return always closes their custody: anything held but not returned is recorded as a
    shortfall when the Exam Cell receives it."""

    class Kind(models.TextChoices):
        ORIGINAL = "original", "Original return"
        SUPPLEMENTARY = "supplementary", "Supplementary return"

    class State(models.TextChoices):
        RETURNED = "returned", "Waiting for the Exam Cell"
        RECEIVED = "received", "Received"
        PARTIALLY_RECEIVED = "partially_received", "Received with scripts missing"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evaluation = models.ForeignKey(PaperEvaluation, on_delete=models.PROTECT, related_name="returns")
    number = models.PositiveIntegerField()
    kind = models.CharField(max_length=16, choices=Kind.choices)
    state = models.CharField(max_length=24, choices=State.choices, default=State.RETURNED)
    version = models.PositiveIntegerField(default=1)
    held = models.JSONField()  # {ordinary, damaged, malpractice} the evaluator held when returning
    counts = models.JSONField()  # what they handed back, each at most what they held
    note = models.CharField(max_length=500, blank=True)  # needed when fewer than held are returned
    returned_by_user_id = models.UUIDField(null=True, blank=True)
    returned_by_name = models.CharField(max_length=150, blank=True)
    returned_at = models.DateTimeField()
    request_key = models.CharField(max_length=64, blank=True)
    received = models.JSONField(null=True, blank=True)
    receipt_note = models.CharField(max_length=500, blank=True)
    received_by_user_id = models.UUIDField(null=True, blank=True)
    received_by_name = models.CharField(max_length=150, blank=True)
    received_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=500, blank=True)
    cancelled_by_user_id = models.UUIDField(null=True, blank=True)
    cancelled_by_name = models.CharField(max_length=150, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["evaluation", "number"]
        constraints = [
            models.UniqueConstraint(fields=["evaluation", "number"], name="uniq_evaluation_return_number"),
            # At most one return per paper waits for the Exam Cell at a time.
            models.UniqueConstraint(fields=["evaluation"], condition=models.Q(state="returned"),
                                    name="uniq_evaluation_open_return"),
            models.CheckConstraint(
                condition=models.Q(state__in=["returned", "received", "partially_received", "cancelled"]),
                name="evaluation_return_state_valid",
            ),
            models.CheckConstraint(
                condition=(models.Q(state__in=["received", "partially_received"], received__isnull=False,
                                    received_at__isnull=False)
                           | models.Q(~models.Q(state__in=["received", "partially_received"]), received__isnull=True)),
                name="evaluation_return_received_has_counts",
            ),
            models.CheckConstraint(
                condition=(models.Q(state="cancelled", cancelled_at__isnull=False) & ~models.Q(cancellation_reason="")
                           | models.Q(~models.Q(state="cancelled"), cancelled_at__isnull=True)),
                name="evaluation_return_cancelled_has_reason",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="evaluation_return_version_positive"),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            before = type(self).objects.filter(pk=self.pk).values(*RETURN_FIXED_FIELDS).first()
            if before and any(before[f] != getattr(self, f) for f in RETURN_FIXED_FIELDS):
                raise ValueError("What a return handed back cannot be changed.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Evaluation returns are never deleted.")


class EvaluationEvent(models.Model):
    """Append-only history of a paper's evaluation custody."""

    class Action(models.TextChoices):
        ASSIGNED = "assigned", "Evaluator assigned"
        REASSIGNED = "reassigned", "Evaluator changed"
        ISSUED = "issued", "Scripts issued"
        ISSUE_CANCELLED = "issue_cancelled", "Issue cancelled"
        ACKNOWLEDGED = "acknowledged", "Scripts acknowledged"
        PARTIALLY_ACKNOWLEDGED = "partially_acknowledged", "Acknowledged with scripts missing"
        RETURNED = "returned", "Scripts returned"
        RETURN_CANCELLED = "return_cancelled", "Return cancelled"
        RETURN_RECEIVED = "return_received", "Return received"
        RETURN_PARTIALLY_RECEIVED = "return_partially_received", "Return received with scripts missing"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    evaluation = models.ForeignKey(PaperEvaluation, on_delete=models.PROTECT, related_name="events")
    # The issue this event created, cancelled or acknowledged (none for assignment events).
    issue = models.ForeignKey(EvaluationIssue, on_delete=models.PROTECT, null=True, blank=True, related_name="events")
    # C3: the return this event made, cancelled or received.
    evaluation_return = models.ForeignKey(EvaluationReturn, on_delete=models.PROTECT, null=True, blank=True,
                                          related_name="events")
    action = models.CharField(max_length=32, choices=Action.choices)
    from_state = models.CharField(max_length=24, blank=True)
    to_state = models.CharField(max_length=24)
    version = models.PositiveIntegerField()
    request_key = models.CharField(max_length=64)
    actor_user_id = models.UUIDField(null=True, blank=True)
    actor_name = models.CharField(max_length=150, blank=True)
    note = models.CharField(max_length=500, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["created_at", "version"]
        constraints = [
            models.UniqueConstraint(fields=["evaluation", "request_key"], name="uniq_evaluation_event_request"),
        ]
        indexes = [models.Index(fields=["evaluation", "created_at"], name="evaluation_event_idx"),
                   models.Index(fields=["request_key"], name="evaluation_event_key_idx")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Evaluation history is append-only.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Evaluation history is append-only.")
