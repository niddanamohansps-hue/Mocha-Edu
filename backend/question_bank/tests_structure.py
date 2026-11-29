"""Paper structure: "OR" questions (internal choice), "answer any N" sections, and case-based questions with parts.

Creates tenant schemas, so it needs a disposable PostgreSQL database.
"""
from django_tenants.utils import tenant_context

from .models import PaperQuestion, Question, QuestionPaper
from .tests_papers import PAPERS, PaperFixture


def case(subject, body="Read the passage about rivers.", parts=None, **kw):
    return {
        "subject": str(subject.id), "question_type": "case_based", "marks": "1", "body": body,
        "parts": parts if parts is not None else [
            {"body": "Name the longest river.", "marks": "1", "answer": "The Ganga."},
            {"body": "Which one is a tributary?", "marks": "1",
             "options": [{"text": "Yamuna", "is_correct": True}, {"text": "Indus", "is_correct": False}]},
            {"body": "Explain how a delta forms.", "marks": "2", "answer": "Silt settles where the river slows.",
             "marking_scheme": "1 for silt, 1 for slowing"},
        ],
        **kw,
    }


class OrQuestionTests(PaperFixture):
    def item(self, pid, qid):
        with tenant_context(self.school):
            return str(PaperQuestion.objects.get(paper_id=pid, question_id=qid).pk)

    def add_or(self, pid, qid, main_qid, section=None):
        return self._call(self.controller, "post", f"{PAPERS}{pid}/questions/",
                          {"section": section or self.section_id(pid), "question": qid, "alternative_of": self.item(pid, main_qid)})

    def test_an_or_pair_counts_once_and_the_paper_can_be_submitted(self):
        pid = self.ready_paper()  # five 1-mark MCQs and one 5-mark long answer = 10
        self.assertEqual(self.add_or(pid, self.long[1], self.long[0]).status_code, 200)
        data = self.detail(pid)
        self.assertEqual((data["marks_so_far"], data["question_count"], data["problems"]), ("10.00", 6, []))
        self.assertEqual(self._call(self.controller, "post", f"{PAPERS}{pid}/submit/").status_code, 200)

    def test_an_or_question_must_carry_the_same_marks_and_pair_only_once(self):
        pid = self.ready_paper()
        resp = self.add_or(pid, self.mcq_easy[5], self.long[0])
        self.assertEqual(resp.status_code, 400)
        self.assertIn("same marks", str(resp.data))
        self.assertEqual(self.add_or(pid, self.long[1], self.long[0]).status_code, 200)
        self.assertIn("already has", str(self.add_or(pid, self.long[2], self.long[0]).data))
        self.assertIn("itself an", str(self.add_or(pid, self.long[2], self.long[1]).data))

    def test_an_or_question_stays_in_its_pair_s_section(self):
        pid = self.ready_paper()
        other = self._call(self.controller, "post", "paper-sections/", {"paper": pid, "order": 2, "title": "Section B"}).data["id"]
        resp = self.add_or(pid, self.long[1], self.long[0], section=other)
        self.assertEqual(resp.status_code, 400)
        self.assertIn("same section", str(resp.data))

    def test_removing_the_main_question_removes_its_or_choice(self):
        pid = self.ready_paper()
        self.add_or(pid, self.long[1], self.long[0])
        main = self.item(pid, self.long[0])
        self.assertEqual(self._call(self.controller, "delete", f"{PAPERS}{pid}/questions/{main}/").status_code, 200)
        with tenant_context(self.school):
            self.assertFalse(PaperQuestion.objects.filter(paper_id=pid, question_id=self.long[1]).exists())

    def test_the_blueprint_counts_slots_not_or_choices(self):
        pid = self.paper(total="10")
        section = self.section_id(pid)
        self.rule(section, 5, question_type="mcq", marks="1")
        self.rule(section, 1, question_type="long", marks="5")
        for qid in self.mcq_easy[:5] + self.long[:1]:
            self.add(pid, qid)
        self.add_or(pid, self.long[1], self.long[0])
        self.assertEqual(self.detail(pid)["problems"], [])


class AnyNSectionTests(PaperFixture):
    def test_any_n_of_m_counts_n_questions(self):
        pid = self.paper(total="10")
        section = self.section_id(pid)
        resp = self._call(self.controller, "patch", f"paper-sections/{section}/", {"attempt_count": 2})
        self.assertEqual(resp.status_code, 200, resp.data)
        for qid in self.long[:3]:
            self.add(pid, qid)
        data = self.detail(pid)
        self.assertEqual((data["marks_so_far"], data["problems"]), ("10.00", []))

    def test_any_n_needs_more_questions_than_n_and_equal_marks(self):
        pid = self.paper(total="10")
        section = self.section_id(pid)
        self._call(self.controller, "patch", f"paper-sections/{section}/", {"attempt_count": 2})
        self.add(pid, self.long[0])
        self.add(pid, self.long[1])
        self.assertTrue(any("needs more than 2" in p for p in self.detail(pid)["problems"]))
        self.add(pid, self.mcq_easy[0])
        self.assertTrue(any("same marks" in p for p in self.detail(pid)["problems"]))

    def test_any_n_and_or_questions_do_not_mix(self):
        pid = self.ready_paper()
        section = self.section_id(pid)
        with tenant_context(self.school):
            main = str(PaperQuestion.objects.get(paper_id=pid, question_id=self.long[0]).pk)
        self._call(self.controller, "post", f"{PAPERS}{pid}/questions/", {"section": section, "question": self.long[1], "alternative_of": main})
        resp = self._call(self.controller, "patch", f"paper-sections/{section}/", {"attempt_count": 3})
        self.assertEqual(resp.status_code, 400)
        # And the other way round: no "OR" in an any-N section.
        pid2 = self.paper(total="10", label="B", allow_shared_questions=True)
        section2 = self.section_id(pid2)
        self._call(self.controller, "patch", f"paper-sections/{section2}/", {"attempt_count": 1})
        self.add(pid2, self.long[0])
        with tenant_context(self.school):
            main2 = str(PaperQuestion.objects.get(paper_id=pid2, question_id=self.long[0]).pk)
        resp = self._call(self.controller, "post", f"{PAPERS}{pid2}/questions/", {"section": section2, "question": self.long[1], "alternative_of": main2})
        self.assertEqual(resp.status_code, 400)


class CaseQuestionPartsTests(PaperFixture):
    def test_marks_are_worked_out_from_the_parts(self):
        qid = self.create(self.teacher, case(self.maths))
        with tenant_context(self.school):
            q = Question.objects.get(pk=qid)
            self.assertEqual((str(q.marks), len(q.parts), q.parts[1]["options"][0]["text"]), ("4.00", 3, "Yamuna"))

    def test_answering_some_parts_needs_equal_marks(self):
        parts = [{"body": f"Part {i}", "marks": "2", "answer": "x"} for i in range(5)]
        qid = self.create(self.teacher, case(self.maths, body="Answer any four.", parts=parts, parts_to_attempt=4))
        with tenant_context(self.school):
            self.assertEqual(str(Question.objects.get(pk=qid).marks), "8.00")
        uneven = [{"body": "A", "marks": "1", "answer": "x"}, {"body": "B", "marks": "2", "answer": "y"}, {"body": "C", "marks": "1", "answer": "z"}]
        resp = self._call(self.teacher, "post", "questions/", case(self.maths, body="Uneven", parts=uneven, parts_to_attempt=2))
        self.assertEqual(resp.status_code, 400)
        self.assertIn("same marks", str(resp.data))

    def test_parts_are_checked(self):
        bad = [
            ({**case(self.maths), "question_type": "long", "answer": "x"}, "Only a case-based"),
            (case(self.maths, parts=[{"body": "Only one", "marks": "1", "answer": "x"}]), "between 2"),
            (case(self.maths, parts=[{"body": "", "marks": "1", "answer": "x"}, {"body": "B", "marks": "1", "answer": "y"}]), "Part i"),
            (case(self.maths, parts=[{"body": "A", "marks": "0", "answer": "x"}, {"body": "B", "marks": "1", "answer": "y"}]), "more than 0"),
            (case(self.maths, parts=[{"body": "A", "marks": "1"}, {"body": "B", "marks": "1", "answer": "y"}]), "expected answer"),
            (case(self.maths, parts=[{"body": "A", "marks": "1", "answer": "x", "secret": 1}, {"body": "B", "marks": "1", "answer": "y"}]), "cannot be set"),
        ]
        for data, message in bad:
            resp = self._call(self.teacher, "post", "questions/", data)
            self.assertEqual(resp.status_code, 400, (message, resp.data))
            self.assertIn(message, str(resp.data))
        # A part's bad options read as a sentence, never as Python's ErrorDetail(...).
        one_option = [{"body": "A", "marks": "1", "options": [{"text": "only", "is_correct": True}]},
                      {"body": "B", "marks": "1", "answer": "y"}]
        resp = self._call(self.teacher, "post", "questions/", case(self.maths, parts=one_option))
        self.assertEqual(resp.status_code, 400, resp.data)
        self.assertEqual(str(resp.data["parts"]), "Part i: Give between 2 and 8 options.")
        self.assertNotIn("ErrorDetail", str(resp.data["parts"]))

    def test_parts_are_versioned_with_the_question(self):
        qid = self.create(self.teacher, case(self.maths))
        changed = case(self.maths)["parts"]
        changed[0] = {**changed[0], "body": "Name the longest river of India."}
        resp = self._call(self.teacher, "patch", f"questions/{qid}/", {"parts": changed})
        self.assertEqual(resp.status_code, 200, resp.data)
        with tenant_context(self.school):
            q = Question.objects.get(pk=qid)
            self.assertEqual(q.version, 2)
            self.assertEqual(q.versions.get(number=1).content["parts"][0]["body"], "Name the longest river.")


class PrintedStructureTests(PaperFixture):
    def test_numbers_run_through_the_paper_and_or_and_parts_print_without_answers(self):
        cid = self.approved(case(self.maths))  # 4 marks
        pid = self.paper(total="10")
        first = self.section_id(pid)
        for qid in self.mcq_easy[:1]:
            self.add(pid, qid, section=first)
        second = self._call(self.controller, "post", "paper-sections/", {"paper": pid, "order": 2, "title": "Section B"}).data["id"]
        self.add(pid, self.long[0], section=second)
        with tenant_context(self.school):
            main = str(PaperQuestion.objects.get(paper_id=pid, question_id=self.long[0]).pk)
        self._call(self.controller, "post", f"{PAPERS}{pid}/questions/", {"section": second, "question": self.long[1], "alternative_of": main})
        self.add(pid, cid, section=second)
        self.assertEqual(self.detail(pid)["problems"], [])

        printed = self._call(self.controller, "get", f"{PAPERS}{pid}/printable/").data
        numbers = [q["number"] for s in printed["sections"] for q in s["questions"]]
        self.assertEqual(numbers, [1, 2, 3])
        long_q, case_q = printed["sections"][1]["questions"]
        self.assertEqual((long_q["alternative"]["number"], long_q["alternative"]["body"]), (2, "Long 1"))
        self.assertNotIn("answer", long_q["alternative"])
        self.assertEqual(len(case_q["parts"]), 3)
        for part in case_q["parts"]:
            self.assertNotIn("answer", part)
            self.assertNotIn("correct", part)

        key = self._call(self.controller, "get", f"{PAPERS}{pid}/answer-key/").data
        case_key = key["sections"][1]["questions"][1]
        self.assertEqual((case_key["parts"][0]["answer"], case_key["parts"][1]["correct"]), ("The Ganga.", [0]))
        self.assertIn("answer", key["sections"][1]["questions"][0]["alternative"])

    def test_a_paper_frozen_before_this_change_prints_as_it_did(self):
        pid = self.approved_paper()
        old = {
            "title": "Old", "set_label": "A", "instructions": "", "examination": "Half-Yearly 2026", "subject": "Mathematics",
            "level": "Class 5", "total_marks": "10.00", "duration_minutes": 90,
            "sections": [{"title": "Section A", "instructions": "", "questions": [
                {"number": 1, "marks": "10.00", "body": "Old question", "options": [], "correct": [], "answer": "Old answer",
                 "explanation": "", "marking_scheme": "", "type": "long", "difficulty": "easy", "chapter": "", "question_id": "x", "version": 1},
            ]}],
        }
        with tenant_context(self.school):
            QuestionPaper.objects.filter(pk=pid).update(frozen_content=old)
        printed = self._call(self.principal, "get", f"{PAPERS}{pid}/printable/").data
        question = printed["sections"][0]["questions"][0]
        self.assertEqual((question["body"], "answer" in question), ("Old question", False))
        key = self._call(self.principal, "get", f"{PAPERS}{pid}/answer-key/").data
        self.assertEqual(key["sections"][0]["questions"][0]["answer"], "Old answer")
