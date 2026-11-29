"""Evaluator assignment and script issue (C2): suggestion, conflict warnings, issuing what the Exam Cell received,
the evaluator's acknowledgment and its shortfalls, who may do what, the switch, audit rollback and a race."""
import datetime
import importlib

from django.db import IntegrityError, connection, transaction
from django.utils import timezone
from django_tenants.utils import tenant_context
from profiles.models import Profile
from rest_framework.test import force_authenticate
from staff.models import StaffMember

from . import evaluation
from .evaluation import Actor
from .evaluation_views import EvaluationStatusView, PaperEvaluationViewSet
from .handover import HandoverError
from .models import (
    EvaluationEvent, EvaluationIssue, ExamInvigilation, ExamSeat, Examination, PaperEvaluation, ScriptDiscrepancy,
)
from .tests_handover import HandoverBase, key
from .tests_sitting_consistency import HOLD
from .views import ExaminationSettingsView, ExamScheduleViewSet


class EvaluationBase(HandoverBase):
    """On top of HandoverBase: ``assigner`` may assign evaluators; ``ev1`` and ``ev2`` are teachers with logins and
    no duty in R1. The subject teacher of class B's Math is ``self.teachers[1]``."""

    def setUp(self):
        super().setUp()
        with tenant_context(self.school):
            self.assigner = self._role_user("eval_assigner", ["assign_evaluators"], "assigner")
            self.ev1 = self._teacher("E1", login=True)
            self.ev2 = self._teacher("E2", login=True)

    def _received(self, ordinary=3, got=None, note=""):
        batch = self._sent_batch(lines=self._lines(ordinary=ordinary), note="" if ordinary == 3 else "absent")
        extra = {"lines": self._lines(ordinary=ordinary if got is None else got)}
        if note:
            extra["note"] = note
        r = self._close("receive", batch, **extra)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data["batch"]

    def _assign(self, staff, user=None, version=None, request_key=None):
        body = {"schedule": str(self.paper_b2.pk), "staff": str(staff.pk), "request_key": request_key or key()}
        if version is not None:
            body["version"] = version
        return self._req(PaperEvaluationViewSet, {"post": "assign"}, "post", user or self.assigner, body)

    def _do(self, verb, ev, user=None, version=None, request_key=None, **extra):
        body = {"version": ev["version"] if version is None else version, "request_key": request_key or key(), **extra}
        return self._req(PaperEvaluationViewSet, {"post": verb}, "post", user or self.assigner, body, pk=ev["id"])

    def _issued(self, staff=None, **issue_extra):
        ev = self._assign(staff or self.ev1).data
        r = self._do("issue", ev, **issue_extra)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def _list(self, user=None):
        return self._req(PaperEvaluationViewSet, {"get": "list"}, "get", user or self.assigner,
                         {"examination": str(self.exam.pk)})

    def _state(self):
        with tenant_context(self.school):
            return (sorted(PaperEvaluation.objects.values_list("id", "state", "version", "evaluator_id")),
                    EvaluationEvent.objects.count(), ScriptDiscrepancy.objects.count())


class AssignmentTests(EvaluationBase):
    def test_the_list_shows_what_is_held_and_suggests_the_subject_teacher(self):
        from academics.models import SubjectAssignment

        with tenant_context(self.school):  # T2 is class B's Math subject teacher
            SubjectAssignment.objects.create(section=self.section_b, subject=self.math,
                                             instructor=self.teachers[1].instructor_record)
        self._received()
        r = self._list()
        self.assertEqual(r.status_code, 200, r.data)
        [row] = r.data
        self.assertEqual(row["paper"]["id"], str(self.paper_b2.pk))
        self.assertEqual(row["held"]["counts"], {"ordinary": 3, "damaged": 0, "malpractice": 0})
        self.assertEqual((row["held"]["pending_batches"], row["held"]["rooms_without_batch"]), (0, 0))
        self.assertEqual(row["suggested"]["id"], str(self.teachers[1].pk))
        self.assertIsNone(row["evaluation"])

    def test_assigning_needs_the_permission_and_records_history_and_audit(self):
        self.assertEqual(self._assign(self.ev1, user=self.inv.login_user).status_code, 403)
        self.assertEqual(self._assign(self.ev1, user=self.viewer).status_code, 403)
        r = self._assign(self.ev1)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data["state"], r.data["evaluator"]["id"], r.data["assignment_warnings"]),
                         ("assigned", str(self.ev1.pk), []))
        self.assertEqual(len(self._audits("exam_evaluator_assigned")), 1)
        manager = self._assign(self.ev2, user=self.manager, version=1)  # a handover manager may assign too
        self.assertEqual(manager.status_code, 200, manager.data)

    def test_conflicts_are_warnings_never_refusals(self):
        r = self._assign(self.inv)  # on duty in R1, where this paper was written
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([w["code"] for w in r.data["assignment_warnings"]], ["invigilated"])

    def test_reassigning_needs_the_current_version_and_stops_once_issued(self):
        self._received()
        first = self._assign(self.ev1).data
        self.assertEqual(self._assign(self.ev2).data["code"], "version_required")
        self.assertEqual(self._assign(self.ev2, version=7).status_code, 409)
        changed = self._assign(self.ev2, version=first["version"])
        self.assertEqual((changed.status_code, changed.data["evaluator"]["id"]), (200, str(self.ev2.pk)))
        issued = self._do("issue", changed.data).data
        late = self._assign(self.ev1, version=issued["version"])
        self.assertEqual((late.status_code, late.data["code"]), (409, "invalid_state"))

    def test_a_repeated_request_key_changes_nothing(self):
        k = key()
        self.assertEqual(self._assign(self.ev1, request_key=k).status_code, 200)
        before = self._state()
        again = self._assign(self.ev1, request_key=k)
        self.assertEqual((again.status_code, again.data["replayed"]), (200, True))
        self.assertEqual(self._state(), before)


class IssueTests(EvaluationBase):
    def test_scripts_still_on_their_way_cannot_be_issued(self):
        self._sent_batch()
        ev = self._assign(self.ev1).data
        r = self._do("issue", ev)
        self.assertEqual((r.status_code, r.data["code"]), (409, "scripts_not_received"))

    def test_issued_counts_are_what_the_exam_cell_received_and_the_issuer_is_not_the_evaluator(self):
        self._received()
        with tenant_context(self.school):
            cell_staff = self._teacher("E3", login=True)
        ev = self._assign(cell_staff).data
        own = self._do("issue", ev, user=self.manager)
        self.assertEqual(own.status_code, 200)  # manager issuing to someone else is fine
        self.assertEqual(own.data["issued"], {"ordinary": 3, "damaged": 0, "malpractice": 0})
        self.assertEqual(len(self._audits("exam_scripts_issued")), 1)

    def test_an_evaluator_cannot_issue_to_themselves(self):
        self._received()
        # The evaluator also holds the assign permission (an Exam Cell member named as an evaluator).
        ev = self._assign(self.ev1).data
        with tenant_context(self.school):
            with self.assertRaises(HandoverError) as caught:
                evaluation.issue(ev["id"], {"version": ev["version"], "request_key": key()},
                                 actor=Actor(self.ev1.login_user, assigner=True))
        self.assertEqual(caught.exception.code, "evaluator_cannot_issue")

    def test_a_partial_receipt_needs_the_warnings_confirmed(self):
        self._received(got=2, note="one lost")
        ev = self._assign(self.ev1).data
        r = self._do("issue", ev)
        self.assertEqual((r.status_code, r.data["code"]), (409, "confirm_warnings"))
        ok = self._do("issue", ev, confirm_warnings=True)
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(ok.data["issued"]["ordinary"], 2)
        self.assertEqual([w["code"] for w in ok.data["issue_warnings"]], ["open_discrepancies"])

    def test_cancelling_an_issue_needs_a_reason_and_is_impossible_after_acknowledgment(self):
        self._received()
        ev = self._issued()
        self.assertEqual(self._do("cancel_issue", ev).data["code"], "reason_required")
        back = self._do("cancel_issue", ev, reason="wrong teacher")
        self.assertEqual((back.status_code, back.data["state"], back.data["issued"]), (200, "assigned", None))
        again = self._do("issue", back.data).data
        self._do("acknowledge", again, user=self.ev1.login_user, counts={"ordinary": 3, "damaged": 0, "malpractice": 0})
        late = self._do("cancel_issue", {**again, "version": again["version"] + 1}, reason="x")
        self.assertEqual((late.status_code, late.data["code"]), (409, "invalid_state"))


class AcknowledgeTests(EvaluationBase):
    def test_only_the_evaluator_acknowledges_in_full(self):
        self._received()
        ev = self._issued()
        full = {"counts": {"ordinary": 3, "damaged": 0, "malpractice": 0}}
        for other in (self.stranger.login_user, self.assigner):
            r = self._do("acknowledge", ev, user=other, **full)
            self.assertEqual((r.status_code, r.data["code"]), (403, "not_the_evaluator"))
        r = self._do("acknowledge", ev, user=self.ev1.login_user, **full)
        self.assertEqual((r.status_code, r.data["state"]), (200, "acknowledged"), r.data)
        mine = self._req(PaperEvaluationViewSet, {"get": "mine"}, "get", self.ev1.login_user)
        self.assertEqual([m["evaluation"]["state"] for m in mine.data], ["acknowledged"])
        with tenant_context(self.school):
            self.assertEqual(list(EvaluationEvent.objects.order_by("created_at", "version").values_list("action", flat=True)),
                             ["assigned", "issued", "acknowledged"])

    def test_a_shortfall_needs_a_note_and_is_recorded_more_is_refused(self):
        self._received()
        ev = self._issued()
        user = self.ev1.login_user
        more = self._do("acknowledge", ev, user=user, counts={"ordinary": 4, "damaged": 0, "malpractice": 0})
        self.assertEqual(more.data["code"], "over_issued")
        short = {"counts": {"ordinary": 2, "damaged": 0, "malpractice": 0}}
        self.assertEqual(self._do("acknowledge", ev, user=user, **short).data["code"], "explanation_required")
        r = self._do("acknowledge", ev, user=user, note="one script missing", **short)
        self.assertEqual((r.status_code, r.data["state"]), (200, "partially_acknowledged"))
        with tenant_context(self.school):
            [d] = ScriptDiscrepancy.objects.filter(evaluation_id=r.data["id"])
            self.assertEqual((d.category, d.should_be, d.actual, d.difference, d.status, d.batch_id),
                             ("evaluator_missing_ordinary", 3, 2, 1, "open", None))


class StatusAndSwitchTests(EvaluationBase):
    def test_the_marks_page_shows_the_evaluator_and_marks_entry_is_unchanged(self):
        self._assign(self.ev1)
        r = self._req(ExamScheduleViewSet, {"get": "marks"}, "get", self.owner, pk=self.paper_b2.pk)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["evaluator"]["state"], "assigned")

    def test_status_endpoint(self):
        self._received()
        self._issued()
        with tenant_context(self.school):
            request = self.factory.get("/x/")
            request.tenant = self.school
            force_authenticate(request, user=self.ev1.login_user)
            s = EvaluationStatusView.as_view()(request)
        self.assertEqual((s.data["enabled"], s.data["can_assign"], s.data["waiting_for_me"]), (True, False, 1))

    def test_switching_off_waits_for_open_issues_and_then_writes_are_refused(self):
        def patch(value):
            with tenant_context(self.school):
                request = self.factory.patch("/x/", {"script_handover_enabled": value}, format="json")
                request.tenant = self.school
                force_authenticate(request, user=self.owner)
                return ExaminationSettingsView.as_view()(request)

        self._received()
        ev = self._issued()
        refused = patch(False)
        self.assertEqual(refused.status_code, 400)
        self.assertIn("issued to an evaluator", str(refused.data))
        self._do("acknowledge", ev, user=self.ev1.login_user, counts={"ordinary": 3, "damaged": 0, "malpractice": 0})
        self.assertEqual(patch(False).status_code, 200)
        self.assertEqual(self._assign(self.ev2).data["code"], "feature_disabled")


class IntegrityTests(EvaluationBase):
    def test_history_is_append_only_and_a_discrepancy_has_exactly_one_source(self):
        self._assign(self.ev1)
        with tenant_context(self.school):
            e = EvaluationEvent.objects.first()
            with self.assertRaises(ValueError):
                e.save()
            with self.assertRaises(ValueError):
                e.delete()
            with self.assertRaises(ValueError):
                EvaluationEvent.objects.all().delete()
            with self.assertRaises(IntegrityError), transaction.atomic():
                ScriptDiscrepancy.objects.create(category="evaluator_missing_ordinary", should_be=2, actual=1,
                                                 difference=1, explanation="x")

    def test_every_write_rolls_back_when_its_audit_record_fails(self):
        self._received()
        with self._broken():
            self.assertEqual(self._assign(self.ev1).status_code, 503)
        self.assertEqual(self._state(), ([], 0, 0))
        ev = self._assign(self.ev1).data
        before = self._state()
        with self._broken():
            self.assertEqual(self._do("issue", ev).status_code, 503)
        self.assertEqual(self._state(), before)
        ev = self._do("issue", ev).data
        before = self._state()
        with self._broken():
            r = self._do("acknowledge", ev, user=self.ev1.login_user, note="x",
                         counts={"ordinary": 1, "damaged": 0, "malpractice": 0})
            self.assertEqual(r.status_code, 503)
        self.assertEqual(self._state(), before)  # no state change, no event, no discrepancy


class RaceTests(EvaluationBase):
    def test_two_issues_at_once_issue_once(self):
        self._received()
        ev = self._assign(self.ev1).data
        go = lambda user: evaluation.issue(ev["id"], {"version": ev["version"], "request_key": key()},  # noqa: E731
                                           actor=Actor(user, assigner=True))
        first, second, took = self._first_then_second(lambda: go(self.assigner), lambda: go(self.manager),
                                                      evaluation, "_audit")
        self.assertEqual(first[0].state, "issued")
        self.assertGreater(took, HOLD / 2, "the second issue did not wait for the first one's locks")
        self.assertIsInstance(second, HandoverError)
        self.assertEqual(second.status, 409)

    def test_h1_an_issue_waits_for_a_receipt_under_way_and_counts_what_it_received(self):
        """The original race: a receipt committing while the issue counts. The issue now share-locks the paper's
        batches, so it waits for the receipt and issues exactly what was received."""
        from . import handover

        ev = self._assign(self.ev1).data
        batch = self._sent_batch()
        receive = lambda: handover.receive(  # noqa: E731
            batch["open_transfer"]["id"], {"version": batch["version"], "request_key": key(), "lines": self._lines()},
            actor=handover.Actor(self.cell, receiver=True))
        issue = lambda: evaluation.issue(ev["id"], {"version": ev["version"], "request_key": key()},  # noqa: E731
                                         actor=Actor(self.assigner, assigner=True))
        first, second, took = self._first_then_second(receive, issue, handover, "_audit")
        self.assertEqual(first[0].state, "received")
        self.assertGreater(took, HOLD / 2, "the issue did not wait for the receipt's batch lock")
        self.assertNotIsInstance(second, Exception, second)
        with tenant_context(self.school):
            [i] = EvaluationIssue.objects.all()
            self.assertEqual(i.counts, {"ordinary": 3, "damaged": 0, "malpractice": 0})


class CorrectionBase(EvaluationBase):
    def _full(self, n):
        return {"ordinary": n, "damaged": 0, "malpractice": 0}

    def _ack(self, ev, n, note="", **extra):
        body = {"counts": self._full(n), **extra}
        if note:
            body["note"] = note
        return self._do("acknowledge", ev, user=self.ev1.login_user, **body)

    def _one(self):
        return self._req(PaperEvaluationViewSet, {"get": "list"}, "get", self.assigner,
                         {"examination": str(self.exam.pk)}).data[0]


class SupplementaryIssueTests(CorrectionBase):
    """H2: paper B2 split over R1 (2 seats) and R2 (1 seat); R2's scripts arrive after the original issue."""

    def setUp(self):
        super().setUp()
        with tenant_context(self.school):
            seat = ExamSeat.objects.filter(sitting=self.sitting2, room=self.room_small).order_by("seat_number").last()
            ExamSeat.objects.filter(pk=seat.pk).update(room=self.room_small2, seat_number=1)
            # One duty per person per sitting: T8 moves from R1 (T9 stays there) to R2.
            ExamInvigilation.objects.filter(sitting=self.sitting2, staff=self.inv2).update(room=self.room_small2)

    def _r2_received(self):
        prepared = self._prepare(user=self.inv2.login_user, lines=self._lines(ordinary=1), room=self.room_small2)
        self.assertEqual(prepared.status_code, 200, prepared.data)
        sent = self._send(prepared.data["batch"], user=self.inv2.login_user).data["batch"]
        r = self._close("receive", sent, lines=self._lines(ordinary=1))
        self.assertEqual(r.status_code, 200, r.data)

    def test_late_scripts_are_outstanding_and_go_out_in_their_own_issue(self):
        self._received(ordinary=2)
        ev = self._assign(self.ev1).data
        self.assertEqual(self._do("issue", ev).data["code"], "confirm_warnings")  # R2 has handed nothing over
        original = self._do("issue", ev, confirm_warnings=True).data
        self.assertEqual((original["issued"], original["issues"][0]["kind"]), (self._full(2), "original"))

        self._r2_received()
        self.assertEqual(self._one()["outstanding"], self._full(1))
        blocked = self._do("issue", original, confirm_warnings=True)
        self.assertEqual((blocked.status_code, blocked.data["code"]), (409, "invalid_state"))  # one open at a time
        acked = self._ack(original, 2).data
        self.assertEqual(acked["state"], "acknowledged")

        supp = self._do("issue", acked).data
        self.assertEqual(supp["state"], "issued")
        self.assertEqual([(i["number"], i["kind"], i["counts"]) for i in supp["issues"]],
                         [(1, "original", self._full(2)), (2, "supplementary", self._full(1))])
        self.assertEqual((supp["issued"], supp["acknowledged"]), (self._full(2), self._full(2)))  # never added to
        self.assertEqual(supp["outstanding"], self._full(0))

        cancelled = self._do("cancel_issue", supp, reason="wrong bundle").data
        self.assertEqual((cancelled["state"], cancelled["outstanding"]), ("acknowledged", self._full(1)))
        self.assertEqual([i["state"] for i in cancelled["issues"]], ["acknowledged", "cancelled"])
        self.assertEqual(cancelled["issued"], self._full(2))  # the original is untouched

        third = self._do("issue", cancelled).data
        short = self._ack(third, 0, note="the R2 script was not in the bundle").data
        self.assertEqual(short["state"], "partially_acknowledged")
        with tenant_context(self.school):
            [d] = ScriptDiscrepancy.objects.filter(evaluation_id=short["id"])
            self.assertEqual((d.evaluation_issue.number, d.should_be, d.actual), (3, 1, 0))
        # The missing script stays counted as issued: nothing is outstanding, so it is never issued again.
        self.assertEqual(short["outstanding"], self._full(0))
        self.assertEqual(self._do("issue", short).data["code"], "nothing_held")
        with tenant_context(self.school):
            self.assertEqual(list(EvaluationEvent.objects.order_by("created_at", "version")
                                  .values_list("action", "issue__number")),
                             [("assigned", None), ("issued", 1), ("acknowledged", 1), ("issued", 2),
                              ("issue_cancelled", 2), ("issued", 3), ("partially_acknowledged", 3)])

    def test_an_issue_cannot_be_changed_or_deleted(self):
        self._received(ordinary=2)
        self._do("issue", self._assign(self.ev1).data, confirm_warnings=True)
        with tenant_context(self.school):
            i = EvaluationIssue.objects.get()
            i.counts = self._full(9)
            with self.assertRaises(ValueError):
                i.save()
            with self.assertRaises(ValueError):
                EvaluationIssue.objects.get().delete()


class RequestKeyTests(CorrectionBase):
    """M1, C2 and C1: a key replays only the same action on the same record, and only after the permission check."""

    def test_c2_same_action_replays_without_duplicates_and_other_uses_are_409(self):
        self._received(ordinary=3, got=2, note="one lost")
        ev = self._assign(self.ev1).data
        k_issue = key()
        issued = self._do("issue", ev, request_key=k_issue, confirm_warnings=True).data
        for verb, user, extra in (("acknowledge", self.ev1.login_user, {"counts": self._full(2)}),
                                  ("cancel_issue", self.assigner, {"reason": "x"})):
            r = self._do(verb, issued, user=user, request_key=k_issue, **extra)
            self.assertEqual((r.status_code, r.data["code"]), (409, "request_key_reused"), verb)
        k_ack = key()
        first = self._ack(issued, 1, note="one more missing", request_key=k_ack)
        self.assertEqual(first.status_code, 200, first.data)
        before = self._state()
        again = self._ack(issued, 1, note="one more missing", request_key=k_ack)
        self.assertEqual((again.status_code, again.data["replayed"]), (200, True))
        self.assertEqual(self._state(), before)  # no second event, no second discrepancy
        stranger = self._do("acknowledge", issued, user=self.stranger.login_user, request_key=k_ack,
                            counts=self._full(1))
        self.assertEqual(stranger.status_code, 403)  # a replay never skips the permission check
        reused = self._assign(self.ev2, request_key=k_ack, version=first.data["version"])
        self.assertEqual((reused.status_code, reused.data["code"]), (409, "request_key_reused"))

    def test_c1_keys_are_bound_to_action_and_transfer_and_checked_after_permission(self):
        k = key()
        prepared = self._prepare(request_key=k)
        sent = self._send(prepared.data["batch"], request_key=k)
        self.assertEqual((sent.status_code, sent.data["code"]), (409, "request_key_reused"))
        batch = self._send(prepared.data["batch"]).data["batch"]
        k_recv = key()
        self.assertEqual(self._close("receive", batch, request_key=k_recv, lines=self._lines()).status_code, 200)
        refused = self._close("refuse", batch, request_key=k_recv, reason="x")
        self.assertEqual((refused.status_code, refused.data["code"]), (409, "request_key_reused"))
        sender = self._close("receive", batch, user=self.inv.login_user, request_key=k_recv, lines=self._lines())
        self.assertEqual(sender.status_code, 403)
        replay = self._close("receive", batch, request_key=k_recv, lines=self._lines())
        self.assertEqual((replay.status_code, replay.data["replayed"]), (200, True))


class EvaluatorIdentityTests(CorrectionBase):
    def test_m2_an_evaluator_with_the_assign_permission_cannot_cancel_their_own_issue(self):
        self._received()
        ev = self._issued()
        with tenant_context(self.school):
            with self.assertRaises(HandoverError) as caught:
                evaluation.cancel_issue(ev["id"], {"version": ev["version"], "request_key": key(), "reason": "x"},
                                        actor=Actor(self.ev1.login_user, assigner=True))
        self.assertEqual((caught.exception.status, caught.exception.code), (403, "evaluator_cannot_cancel"))

    def test_m3_inactive_staff_or_logins_are_refused(self):
        self._received()
        with tenant_context(self.school):
            StaffMember.objects.filter(pk=self.ev2.pk).update(is_active=False)
        self.assertEqual(self._assign(self.ev2).data["code"], "staff_inactive")
        ev = self._assign(self.ev1).data
        self.ev1.login_user.is_active = False
        self.ev1.login_user.save(update_fields=["is_active"])
        r = self._do("issue", ev)
        self.assertEqual((r.status_code, r.data["code"]), (409, "evaluator_inactive"))

    def test_m4_warnings_say_when_they_were_checked_and_are_checked_again_at_issue(self):
        self._received()
        ev = self._assign(self.inv).data
        [w] = ev["assignment_warnings"]
        self.assertEqual(w["code"], "invigilated")
        self.assertTrue(w["checked_at"])
        issued = self._do("issue", ev).data  # a conflict alone needs no confirmation
        self.assertEqual([x["code"] for x in issued["issues"][0]["warnings"]], ["invigilated"])
        self.assertTrue(issued["issues"][0]["warnings"][0]["checked_at"])

    def test_m6_the_evaluator_is_their_current_login(self):
        self._received()
        ev = self._assign(self.ev1).data
        with tenant_context(self.school):
            other = self._teacher("E9", login=True).login_user
            Profile.objects.filter(pk=self.ev1.profile_id).update(user_id=other.id)
        self.assertEqual(self._do("issue", ev).data["code"], "evaluator_login_changed")
        mine = self._req(PaperEvaluationViewSet, {"get": "mine"}, "get", other)
        self.assertEqual(len(mine.data), 1)  # found by the login the person has now
        # The old login no longer belongs to the school at all, so it is turned away before seeing anything.
        self.assertEqual(self._req(PaperEvaluationViewSet, {"get": "mine"}, "get", self.ev1.login_user).status_code, 403)
        again = self._assign(self.ev1, version=ev["version"])  # assigning the same person again refreshes it
        self.assertEqual(again.status_code, 200, again.data)
        issued = self._do("issue", again.data).data
        r = self._do("acknowledge", issued, user=other, counts=self._full(3))
        self.assertEqual((r.status_code, r.data["state"]), (200, "acknowledged"), r.data)

    def test_stale_versions_are_409_for_every_issue_write(self):
        self._received()
        ev = self._assign(self.ev1).data
        self.assertEqual(self._do("issue", ev, version=99).data["code"], "stale_version")
        issued = self._do("issue", ev).data
        self.assertEqual(self._do("cancel_issue", issued, version=1, reason="x").data["code"], "stale_version")
        self.assertEqual(self._ack(issued, 3, version=1).data["code"], "stale_version")

    def test_m7_publication_warnings_include_scripts_with_the_evaluator(self):
        self._received()
        self._issued()
        with tenant_context(self.school):
            from .handover import publication_warnings

            w = publication_warnings(Examination.objects.get(pk=self.exam.pk))
        self.assertEqual((w["issues_awaiting_acknowledgment"], w["papers_not_fully_issued"], w["has_warnings"]),
                         (1, 0, True))


class MigrationBackfillTests(CorrectionBase):
    """0024 turns every existing C2 evaluation into issues without changing what it shows."""

    def _legacy(self, state):
        now = timezone.now()
        t = [now - datetime.timedelta(minutes=m) for m in (50, 40, 30, 20, 10)]
        counts, got = self._full(3), self._full(2)
        ev = PaperEvaluation.objects.create(
            examination=self.exam, schedule=self.paper_b2, evaluator=self.ev1, evaluator_user_id=self.ev1.login_user.id,
            evaluator_name="E1 Teacher", assigned_at=t[0], state=state, version=4,
            **({} if state == "assigned" else {
                "issued": counts, "issue_warnings": [{"code": "open_discrepancies", "message": "m"}],
                "issued_by_user_id": self.assigner.id, "issued_by_name": "assigner", "issued_at": t[3]}),
            **({"acknowledged": got, "acknowledgment_note": "one gone", "acknowledged_at": t[4]}
               if state in ("acknowledged", "partially_acknowledged") else {}))
        E = EvaluationEvent.objects
        E.create(evaluation=ev, action="assigned", to_state="assigned", version=1, request_key="k-assign")
        E.create(evaluation=ev, action="issued", to_state="issued", version=2, request_key="k-first",
                 metadata={"issued": counts, "warnings": []})
        E.create(evaluation=ev, action="issue_cancelled", from_state="issued", to_state="assigned", version=3,
                 request_key="k-cancel", note="wrong teacher", actor_name="assigner")
        if state != "assigned":
            E.create(evaluation=ev, action="issued", to_state="issued", version=4, request_key="k-second",
                     actor_name="assigner", metadata={"issued": counts, "warnings": ["open_discrepancies"]})
        if state in ("acknowledged", "partially_acknowledged"):
            E.create(evaluation=ev, action=state, from_state="issued", to_state=state, version=5, request_key="k-ack",
                     actor_user_id=self.ev1.login_user.id, actor_name="e1", note="one gone",
                     metadata={"acknowledged": got})
        if state == "partially_acknowledged":
            ScriptDiscrepancy.objects.create(evaluation=ev, category="evaluator_missing_ordinary", should_be=3,
                                             actual=2, difference=1, explanation="one gone")
        return ev

    def test_every_state_keeps_its_counts_notes_times_people_history_and_discrepancies(self):
        migration = importlib.import_module("examinations.migrations.0024_evaluation_issues")
        constraint = next(c for c in ScriptDiscrepancy._meta.constraints if c.name == "script_discrepancy_one_source")  # its name since 0025
        expect = {"assigned": ["cancelled"], "issued": ["cancelled", "issued"],
                  "acknowledged": ["cancelled", "acknowledged"],
                  "partially_acknowledged": ["cancelled", "partially_acknowledged"]}
        with tenant_context(self.school):
            for state, issue_states in expect.items():
                with self.subTest(state=state), transaction.atomic():
                    table = connection.ops.quote_name(ScriptDiscrepancy._meta.db_table)
                    with connection.cursor() as cursor:  # a 0023 database: discrepancies have no issue yet
                        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
                        cursor.execute(f"ALTER TABLE {table} DROP CONSTRAINT script_discrepancy_one_source")
                    ev = self._legacy(state)
                    before = PaperEvaluation.objects.filter(pk=ev.pk).values().get()
                    migration.backfill(PaperEvaluation, EvaluationIssue, EvaluationEvent, ScriptDiscrepancy)
                    with connection.cursor() as cursor:
                        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
                    with connection.schema_editor() as editor:
                        editor.add_constraint(ScriptDiscrepancy, constraint)  # every row now satisfies it
                    self.assertEqual(PaperEvaluation.objects.filter(pk=ev.pk).values().get(), before)
                    issues = list(EvaluationIssue.objects.filter(evaluation=ev).order_by("number"))
                    self.assertEqual([i.state for i in issues], issue_states)
                    self.assertEqual((issues[0].cancellation_reason, issues[0].request_key), ("wrong teacher", "k-first"))
                    self.assertEqual(evaluation.summary_state(ev), state)
                    if state != "assigned":
                        live = issues[1]
                        self.assertEqual((live.kind, live.counts, live.issued_at, live.issued_by_user_id,
                                          live.warnings, live.request_key),
                                         ("original", before["issued"], before["issued_at"],
                                          before["issued_by_user_id"], before["issue_warnings"], "k-second"))
                    if state in ("acknowledged", "partially_acknowledged"):
                        self.assertEqual((live.acknowledged, live.acknowledgment_note, live.acknowledged_at,
                                          live.acknowledged_by_user_id),
                                         (before["acknowledged"], "one gone", before["acknowledged_at"],
                                          self.ev1.login_user.id))
                    self.assertFalse(EvaluationEvent.objects.filter(evaluation=ev, issue__isnull=True)
                                     .exclude(action="assigned").exists())
                    if state == "partially_acknowledged":
                        [d] = ScriptDiscrepancy.objects.filter(evaluation=ev)
                        self.assertEqual(d.evaluation_issue_id, live.pk)
                    transaction.set_rollback(True)
