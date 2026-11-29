"""Question bank (Stage Q1 and Q2): reusable questions written by subject teachers and approved by subject
reviewers, organised by chapter and topic.

A question belongs to a ``academics.Subject``, which already belongs to one class (``AcademicLevel``), so
"class and subject" is a single link. Questions are independent of any examination: an approved question can
be used in many papers later. Every content change is kept as a ``QuestionVersion``, and every review decision
as a ``QuestionReview``, so nothing about a question's history is ever overwritten.

Answers, explanations and marking schemes are staff-only data: students and parents have no access to this app.
"""
import uuid
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class Chapter(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, related_name="chapters")
    name = models.CharField(max_length=150)
    order = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["subject", "order", "name"]
        constraints = [models.UniqueConstraint(fields=["subject", "name"], name="qb_chapter_unique_name")]

    def __str__(self):
        return self.name


class Topic(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chapter = models.ForeignKey(Chapter, on_delete=models.CASCADE, related_name="topics")
    name = models.CharField(max_length=150)
    order = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["chapter", "order", "name"]
        constraints = [models.UniqueConstraint(fields=["chapter", "name"], name="qb_topic_unique_name")]

    def __str__(self):
        return self.name


class SubjectReviewer(models.Model):
    """A staff member named by the school to review the questions of one subject."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey("academics.Subject", on_delete=models.CASCADE, related_name="question_reviewers")
    staff = models.ForeignKey("staff.StaffMember", on_delete=models.CASCADE, related_name="question_review_subjects")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["subject", "staff"]
        constraints = [models.UniqueConstraint(fields=["subject", "staff"], name="qb_reviewer_unique")]

    def __str__(self):
        return f"{self.staff} reviews {self.subject}"


class Question(models.Model):
    class Type(models.TextChoices):
        MCQ = "mcq", "Multiple choice (one answer)"
        MULTI_SELECT = "multi_select", "Multiple choice (several answers)"
        TRUE_FALSE = "true_false", "True or false"
        SHORT = "short", "Short answer"
        LONG = "long", "Long answer"
        CASE_BASED = "case_based", "Case-based"

    class Difficulty(models.TextChoices):
        EASY = "easy", "Easy"
        MEDIUM = "medium", "Medium"
        HARD = "hard", "Hard"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Waiting for review"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        ARCHIVED = "archived", "Archived"

    CHOICE_TYPES = (Type.MCQ, Type.MULTI_SELECT, Type.TRUE_FALSE)
    EDITABLE_STATUSES = (Status.DRAFT, Status.CHANGES_REQUESTED)
    # The content a version records and a duplicate check compares.
    CONTENT_FIELDS = (
        "question_type", "difficulty", "marks", "body", "options", "answer", "explanation", "marking_scheme",
        "learning_outcome", "chapter_id", "topic_id", "parts", "parts_to_attempt",
    )
    MAX_PARTS = 8

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject = models.ForeignKey("academics.Subject", on_delete=models.PROTECT, related_name="questions")
    chapter = models.ForeignKey(Chapter, null=True, blank=True, on_delete=models.PROTECT, related_name="questions")
    topic = models.ForeignKey(Topic, null=True, blank=True, on_delete=models.PROTECT, related_name="questions")
    question_type = models.CharField(max_length=20, choices=Type.choices)
    difficulty = models.CharField(max_length=10, choices=Difficulty.choices, default=Difficulty.MEDIUM)
    marks = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(Decimal("0.5"))])
    body = models.TextField()
    # For choice questions: [{"text": "...", "is_correct": true}, ...]. Empty for written answers.
    options = models.JSONField(default=list, blank=True)
    answer = models.TextField(blank=True, help_text="The expected or model answer.")
    explanation = models.TextField(blank=True)
    marking_scheme = models.TextField(blank=True, help_text="How marks are given, for written answers.")
    learning_outcome = models.CharField(max_length=255, blank=True)
    # A case-based question's parts (i), (ii)...: [{"body", "marks", "options": [{"text", "is_correct"}], "answer",
    # "marking_scheme"}]. The question's marks are what a student can score: the sum of the parts, or, when students
    # answer only ``parts_to_attempt`` of them (which then all carry the same marks), that many parts' marks.
    parts = models.JSONField(default=list, blank=True)
    parts_to_attempt = models.PositiveSmallIntegerField(null=True, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    version = models.PositiveIntegerField(default=1)
    # sha256 of the normalised body, per subject: finds the same question typed twice.
    content_hash = models.CharField(max_length=64, db_index=True)

    author = models.ForeignKey("staff.StaffMember", null=True, blank=True, on_delete=models.SET_NULL, related_name="authored_questions")
    created_by_user_id = models.UUIDField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by_user_id = models.UUIDField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["subject", "status"], name="qb_question_subject_status"),
            models.Index(fields=["created_by_user_id", "status"], name="qb_question_author_status"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(marks__gt=0), name="qb_question_marks_positive"),
            models.CheckConstraint(condition=Q(version__gte=1), name="qb_question_version_positive"),
        ]

    def __str__(self):
        return self.body[:60]


def question_image_path(instance, filename):
    """question_bank/<school schema>/<random id>.<png|jpg>: never guessable, never the uploaded name."""
    from django.db import connection

    return f"question_bank/{connection.schema_name}/{instance.id}.{instance.extension}"


class QuestionImage(models.Model):
    """A picture placed in a question's text as ``[[img:<id>]]``. Never changed after upload: a new picture is a new
    row, so every version of a question and every frozen paper keeps showing what it was approved with. Files are
    served only through the API, never as public media."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey("Question", on_delete=models.CASCADE, related_name="images")
    file = models.FileField(upload_to=question_image_path)
    extension = models.CharField(max_length=4)
    content_type = models.CharField(max_length=20)
    sha256 = models.CharField(max_length=64)
    width = models.PositiveIntegerField()
    height = models.PositiveIntegerField()
    size_bytes = models.PositiveIntegerField()
    uploaded_by_user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [models.CheckConstraint(condition=Q(extension__in=["png", "jpg"]), name="qb_image_extension_known")]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("A question image cannot be changed. Upload a new one.")
        super().save(*args, **kwargs)


class QuestionVersion(models.Model):
    """The full content of a question as it was saved. Never changed or deleted."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="versions")
    number = models.PositiveIntegerField()
    content = models.JSONField()
    created_by_user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["question", "-number"]
        constraints = [models.UniqueConstraint(fields=["question", "number"], name="qb_version_unique_number")]


class QuestionReview(models.Model):
    """One review decision on one version of a question."""

    class Decision(models.TextChoices):
        APPROVED = "approved", "Approved"
        CHANGES_REQUESTED = "changes_requested", "Changes requested"
        REJECTED = "rejected", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="reviews")
    version = models.PositiveIntegerField()
    decision = models.CharField(max_length=20, choices=Decision.choices)
    comment = models.TextField(blank=True)
    reviewer = models.ForeignKey("staff.StaffMember", null=True, blank=True, on_delete=models.SET_NULL, related_name="question_reviews")
    reviewer_user_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["question", "-created_at"]


# --- Question papers (Stage Q3 and Q4) -------------------------------------------------------------------------


class QuestionPaper(models.Model):
    """One set (A, B, ...) of the paper for one subject in one examination.

    Prepared from approved questions only, approved by someone other than its preparer, then frozen: on approval
    the full content of every question is copied into ``frozen_content``, so editing or archiving a question later
    never changes an approved paper. Before release only the preparer and approvers can open it; after release the
    teachers of the subject can open it to print and mark. Students and parents never can.
    """

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Waiting for approval"
        APPROVED = "approved", "Approved"
        RELEASED = "released", "Released"
        WITHDRAWN = "withdrawn", "Withdrawn"

    EDITABLE = (Status.DRAFT,)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    examination = models.ForeignKey("examinations.Examination", on_delete=models.PROTECT, related_name="question_papers")
    subject = models.ForeignKey("academics.Subject", on_delete=models.PROTECT, related_name="question_papers")
    set_label = models.CharField(max_length=10, default="A")
    title = models.CharField(max_length=200)
    instructions = models.TextField(blank=True)
    total_marks = models.DecimalField(max_digits=6, decimal_places=2, validators=[MinValueValidator(Decimal("1"))])
    duration_minutes = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    allow_shared_questions = models.BooleanField(
        default=False, help_text="Allow questions also used in another set of the same paper."
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    release_at = models.DateTimeField(null=True, blank=True, help_text="Released automatically from this time.")
    frozen_content = models.JSONField(null=True, blank=True)
    review_comment = models.TextField(blank=True)
    withdraw_reason = models.CharField(max_length=255, blank=True)

    prepared_by_user_id = models.UUIDField()
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_by_user_id = models.UUIDField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    withdrawn_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # A set label is used once per exam and subject, not counting withdrawn papers (a replacement may reuse it).
            models.UniqueConstraint(
                fields=["examination", "subject", "set_label"], condition=~Q(status="withdrawn"), name="qb_paper_unique_live_set"
            ),
            models.CheckConstraint(condition=Q(total_marks__gt=0), name="qb_paper_marks_positive"),
        ]

    def __str__(self):
        return f"{self.title} (Set {self.set_label})"


class PaperSection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paper = models.ForeignKey(QuestionPaper, on_delete=models.CASCADE, related_name="sections")
    order = models.PositiveSmallIntegerField(default=1)
    title = models.CharField(max_length=100)
    instructions = models.CharField(max_length=500, blank=True)
    # "Answer any N of these": every main question in the section then carries the same marks, the section is worth
    # N times that, and none of its questions has an "OR" alternative.
    attempt_count = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(1)])

    class Meta:
        ordering = ["paper", "order"]
        constraints = [models.UniqueConstraint(fields=["paper", "order"], name="qb_section_unique_order")]

    def __str__(self):
        return self.title


class BlueprintRule(models.Model):
    """'This section needs N questions of this kind': any of chapter, difficulty and type may be left open."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    section = models.ForeignKey(PaperSection, on_delete=models.CASCADE, related_name="rules")
    count = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    question_type = models.CharField(max_length=20, choices=Question.Type.choices, blank=True)
    difficulty = models.CharField(max_length=10, choices=Question.Difficulty.choices, blank=True)
    chapter = models.ForeignKey(Chapter, null=True, blank=True, on_delete=models.PROTECT, related_name="blueprint_rules")
    marks = models.DecimalField(
        max_digits=5, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0.5"))],
        help_text="Marks of each question this rule picks. Empty means any marks.",
    )

    class Meta:
        ordering = ["section", "id"]
        constraints = [
            models.CheckConstraint(condition=Q(count__gte=1), name="qb_rule_count_positive"),
            models.CheckConstraint(condition=Q(marks__isnull=True) | Q(marks__gt=0), name="qb_rule_marks_positive"),
        ]


class PaperQuestion(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paper = models.ForeignKey(QuestionPaper, on_delete=models.CASCADE, related_name="items")
    section = models.ForeignKey(PaperSection, on_delete=models.CASCADE, related_name="items")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="paper_items")
    question_version = models.PositiveIntegerField()
    order = models.PositiveSmallIntegerField(default=1)
    marks = models.DecimalField(max_digits=5, decimal_places=2)
    # Internal choice: printed as "OR" under the main question, with the same marks and number; counts once.
    alternative_of = models.OneToOneField("self", null=True, blank=True, on_delete=models.CASCADE, related_name="alternative")

    class Meta:
        ordering = ["section__order", "order"]
        constraints = [models.UniqueConstraint(fields=["paper", "question"], name="qb_paper_question_once")]


class PaperAccessLog(models.Model):
    """Who opened a paper or its answer key, and when. Written for every view and print."""

    class Kind(models.TextChoices):
        PAPER = "paper", "Opened the paper"
        ANSWER_KEY = "answer_key", "Opened the answer key"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    paper = models.ForeignKey(QuestionPaper, on_delete=models.CASCADE, related_name="access_log")
    user_id = models.UUIDField()
    kind = models.CharField(max_length=12, choices=Kind.choices)
    status_at_access = models.CharField(max_length=10)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
