"""Importing questions from Excel: template, checking every row, skipping duplicates, and saving drafts in one go.

Creates tenant schemas, so it needs a disposable PostgreSQL database.
"""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django_tenants.utils import tenant_context
from openpyxl import Workbook, load_workbook
from rest_framework.test import APIClient

from .importer import COLUMNS
from .models import Question
from .tests import BASE, QuestionBankFixture, mcq

HEADER = [c.name for c in COLUMNS]


def row(**kw):
    base = {"subject": "Mathematics", "type": "MCQ", "marks": 1, "question": "What is 2 + 2?",
            "option_a": "3", "option_b": "4", "correct": "B", "difficulty": "Easy"}
    base.update(kw)
    return [base.get(h, "") for h in HEADER]


def xlsx(rows):
    book = Workbook()
    sheet = book.active
    sheet.append(HEADER)
    for r in rows:
        sheet.append(r)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


class ImportFixture(QuestionBankFixture):
    def upload(self, user, content, confirm=False, name="questions.xlsx"):
        client = APIClient()
        client.force_authenticate(user=user)
        data = {"file": SimpleUploadedFile(name, content, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}
        if confirm:
            data["confirm"] = "true"
        return client.post(f"{BASE}/import/", data, format="multipart", HTTP_HOST=self.DOMAIN_A)

    def count(self):
        with tenant_context(self.school):
            return Question.objects.count()


class ImportTests(ImportFixture):
    def test_the_template_has_every_column_and_a_how_to_fill_sheet(self):
        client = APIClient()
        client.force_authenticate(user=self.teacher)
        resp = client.get(f"{BASE}/import/template/", HTTP_HOST=self.DOMAIN_A)
        self.assertEqual(resp.status_code, 200)
        book = load_workbook(io.BytesIO(resp.content))
        self.assertEqual([c.value for c in book.worksheets[0][1]], HEADER)
        self.assertEqual(book.sheetnames[1], "How to fill")

    def test_checking_saves_nothing_and_confirming_creates_drafts(self):
        content = xlsx([
            row(),
            row(subject="Mathematics (Class 8)", type="Multiple answers", question="Which are even?", option_c="6", correct="B,C"),
            row(subject="MAT8", type="True or false", question="Zero is even.", option_a="", option_b="", correct="True"),
            row(type="Long answer", question="Explain place value.", option_a="", option_b="", correct="", answer="Each digit's value depends on its place.", marks=5),
        ])
        resp = self.upload(self.teacher, content)
        self.assertEqual((resp.status_code, resp.data["ready"], resp.data["error_count"], self.count()), (200, 4, 0, 0))
        self.assertEqual(resp.data["preview"][1]["type"], "Multiple choice (several answers)")
        resp = self.upload(self.teacher, content, confirm=True)
        self.assertEqual((resp.status_code, resp.data["saved"]), (201, 4))
        with tenant_context(self.school):
            for q in Question.objects.all():
                self.assertEqual((q.status, q.version, q.created_by_user_id), ("draft", 1, self.teacher.id))
                self.assertEqual(q.versions.count(), 1)
            tf = Question.objects.get(question_type="true_false")
            self.assertEqual(tf.options, [{"text": "True", "is_correct": True}, {"text": "False", "is_correct": False}])

    def test_rows_with_problems_are_listed_by_row_and_nothing_is_saved(self):
        content = xlsx([
            row(),
            row(subject="Science", question="Not my subject"),
            row(question="Bad letter", correct="E"),
            row(type="Long answer", question="No answer given", option_a="", option_b="", correct=""),
            row(type="Case-based", question="Has parts"),
            row(question="Bad marks", marks="two"),
            row(chapter="No such chapter", question="Bad chapter"),
        ])
        resp = self.upload(self.teacher, content, confirm=True)
        self.assertEqual(resp.status_code, 400)
        rows = {e["row"]: e["message"] for e in resp.data["errors"]}
        self.assertEqual(sorted(rows), [3, 4, 5, 6, 7, 8])
        self.assertIn("not a subject you write", rows[3])
        self.assertIn("one of the options", rows[4])
        self.assertIn("expected answer", rows[5])
        self.assertIn("added in the app", rows[6])
        self.assertIn("number", rows[7])
        self.assertIn("not a chapter", rows[8])
        self.assertEqual(self.count(), 0, "one bad row stops the whole import")

    def test_duplicates_are_skipped_and_listed(self):
        self.create(self.teacher, mcq(self.maths, body="What is 2 + 3?"))
        content = xlsx([row(question="What is 2 + 3?"), row(question="New one"), row(question="new  ONE")])
        resp = self.upload(self.teacher, content, confirm=True)
        self.assertEqual((resp.status_code, resp.data["saved"]), (201, 1))
        reasons = {s["row"]: s["reason"] for s in resp.data["skipped"]}
        self.assertIn("Already in the bank", reasons[2])
        self.assertIn("same question as row 3", reasons[4])
        self.assertEqual(self.count(), 2)

    def test_file_limits(self):
        self.assertEqual(self.upload(self.teacher, b"a,b\n1,2", name="questions.csv").status_code, 400)
        many = xlsx([row(question=f"Question {i}") for i in range(501)])
        resp = self.upload(self.teacher, many)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("At most 500", str(resp.data))

    def test_only_people_who_write_questions_can_import(self):
        plain = self._user("plain", self.school, codenames=["view_question_bank"])
        self.assertEqual(self.upload(plain, xlsx([row()])).status_code, 403)
        client = APIClient()
        client.force_authenticate(user=plain)
        self.assertEqual(client.get(f"{BASE}/import/template/", HTTP_HOST=self.DOMAIN_A).status_code, 403)
