"""C3: the evaluator enters the marks of a paper they hold, returns its scripts, the Exam Cell receives them, and
shortfalls from every stage are resolved (never changed). Uses the C1/C2 fixtures."""
from django_tenants.utils import tenant_context

from . import evaluation
from .evaluation_views import PaperEvaluationViewSet, ShortfallViewSet
from .models import EvaluationEvent, EvaluationReturn, Examination, PaperEvaluation, ScriptDiscrepancy
from .services import user_can_access_schedule
from .tests_evaluation import EvaluationBase
from .tests_handover import key

FULL = {"ordinary": 3, "damaged": 0, "malpractice": 0}


def counts(ordinary):
    return {"ordinary": ordinary, "damaged": 0, "malpractice": 0}


class _Request:
    def __init__(self, user, tenant):
        self.user, self.tenant = user, tenant


class ReturnBase(EvaluationBase):
    def _acked(self):
        self._received()
        ev = self._issued()
        r = self._do("acknowledge", ev, user=self.ev1.login_user, counts=FULL)
        self.assertEqual(r.status_code, 200, r.data)
        return r.data

    def _return(self, ev, n=3, user=None, **extra):
        return self._do("return_scripts", ev, user=user or self.ev1.login_user, counts=counts(n), **extra)

    def _receive(self, ev, n=3, user=None, **extra):
        return self._do("receive_return", ev, user=user or self.assigner, counts=counts(n), **extra)

    def _may_enter(self, user):
        with tenant_context(self.school):
            return user_can_access_schedule(_Request(user, self.school), self.paper_b2, marks_entry=True)


class ReturnTests(ReturnBase):
    def test_a_full_return_and_receipt_closes_custody(self):
        ev = self._acked()
        self.assertEqual(ev["holding"], FULL)
        r = self._return(ev)
        self.assertEqual((r.status_code, r.data["state"], r.data["holding"]), (200, "returned", counts(0)), r.data)
        [ret] = r.data["returns"]
        self.assertEqual((ret["kind"], ret["held"], ret["counts"], ret["state"]), ("original", FULL, FULL, "returned"))
        done = self._receive(r.data)
        self.assertEqual((done.status_code, done.data["state"]), (200, "received_back"), done.data)
        self.assertEqual(done.data["returns"][0]["received"], FULL)
        with tenant_context(self.school):
            self.assertEqual(ScriptDiscrepancy.objects.filter(evaluation_return__isnull=False).count(), 0)
            actions = list(EvaluationEvent.objects.order_by("created_at").values_list("action", flat=True))
        self.assertEqual(actions[-2:], ["returned", "return_received"])
        self.assertEqual(len(self._audits("exam_scripts_returned")), 1)

    def test_only_the_evaluator_returns_and_someone_else_receives(self):
        ev = self._acked()
        self.assertEqual(self._return(ev, user=self.assigner).data["code"], "not_the_evaluator")
        r = self._return(ev)
        self.assertEqual(self._receive(r.data, user=self.ev1.login_user).status_code, 403)
        self.assertEqual(self._receive(r.data, user=self.viewer).status_code, 403)

    def test_counts_are_checked_and_a_shortfall_needs_a_note(self):
        ev = self._acked()
        self.assertEqual(self._return(ev, n=4).data["code"], "over_held")
        self.assertEqual(self._return(ev, n=0).data["code"], "nothing_returned")
        self.assertEqual(self._return(ev, n=2).data["code"], "explanation_required")
        r = self._return(ev, n=2, note="one script is with the HOD")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self._receive(r.data, n=3).data["code"], "over_returned")
        self.assertEqual(self._receive(r.data, n=1).data["code"], "explanation_required")
        done = self._receive(r.data, n=1, note="only one in the bundle")
        self.assertEqual((done.status_code, done.data["state"], done.data["holding"]), (200, "received_back", counts(0)))
        with tenant_context(self.school):
            found = {d.category: (d.should_be, d.actual, d.explanation)
                     for d in ScriptDiscrepancy.objects.filter(evaluation_return__isnull=False)}
        self.assertEqual(found, {"return_short_ordinary": (3, 2, "one script is with the HOD"),
                                 "return_missing_ordinary": (2, 1, "only one in the bundle")})

    def test_returning_waits_for_any_open_issue_and_one_return_at_a_time(self):
        self._received()
        ev = self._issued()
        self.assertEqual(self._return(ev).data["code"], "invalid_state")  # nothing acknowledged yet
        ev = self._do("acknowledge", ev, user=self.ev1.login_user, counts=FULL).data
        r = self._return(ev, n=1, note="rest later")
        self.assertEqual(self._return(r.data, n=1, note="again").data["code"], "invalid_state")

    def test_cancelling_a_return_gives_the_scripts_back_to_the_evaluator(self):
        ev = self._acked()
        r = self._return(ev).data
        self.assertEqual(self._do("cancel_return", r, user=self.ev1.login_user).data["code"], "reason_required")
        c = self._do("cancel_return", r, user=self.ev1.login_user, reason="forgot two answer sheets")
        self.assertEqual((c.status_code, c.data["state"], c.data["holding"]), (200, "acknowledged", FULL), c.data)
        self.assertEqual(self._receive(c.data).data["code"], "invalid_state")
        again = self._return(c.data)
        self.assertEqual([x["state"] for x in again.data["returns"]], ["cancelled", "returned"])
        self.assertEqual(again.data["returns"][1]["kind"], "original", "a cancelled return does not count")

    def test_request_keys_replay_and_cannot_be_reused_elsewhere(self):
        ev = self._acked()
        k = key()
        first = self._return(ev, request_key=k)
        replay = self._return(ev, request_key=k)
        self.assertEqual((replay.status_code, replay.data["replayed"], len(replay.data["returns"])), (200, True, 1))
        reused = self._do("cancel_return", first.data, user=self.ev1.login_user, request_key=k, reason="x")
        self.assertEqual((reused.status_code, reused.data["code"]), (409, "request_key_reused"))
        stale = self._receive(first.data, version=first.data["version"] - 1)
        self.assertEqual(stale.status_code, 409)

    def test_a_return_never_changes_and_is_never_deleted(self):
        r = self._return(self._acked()).data
        with tenant_context(self.school):
            ret = EvaluationReturn.objects.get(pk=r["returns"][0]["id"])
            ret.counts = counts(1)
            with self.assertRaises(ValueError):
                ret.save()
            with self.assertRaises(ValueError):
                ret.delete()

    def test_publication_counts_scripts_not_back_and_open_shortfalls(self):
        ev = self._acked()
        with tenant_context(self.school):
            c = evaluation.publication_counts(self.exam.pk)
        self.assertEqual((c["papers_scripts_not_returned"], c["open_shortfalls"]), (1, 0))
        r = self._return(ev, n=2, note="one lost")
        self._receive(r.data, n=2)
        with tenant_context(self.school):
            c = evaluation.publication_counts(self.exam.pk)
        self.assertEqual((c["papers_scripts_not_returned"], c["open_shortfalls"]), (0, 1))
        with tenant_context(self.school):
            from .handover import publication_warnings

            w = publication_warnings(Examination.objects.get(pk=self.exam.pk))
        self.assertEqual(w["open_shortfalls"], 1)
        self.assertTrue(w["has_warnings"])


class MarksAccessTests(ReturnBase):
    def test_the_evaluator_enters_marks_only_while_holding_the_scripts(self):
        user = self.ev1.login_user
        self._received()
        ev = self._issued()
        self.assertFalse(self._may_enter(user), "issued but not acknowledged: not yet")
        ev = self._do("acknowledge", ev, user=user, counts=FULL).data
        self.assertTrue(self._may_enter(user))
        with tenant_context(self.school):
            self.assertFalse(user_can_access_schedule(_Request(user, self.school), self.paper_b2),
                             "holding scripts allows marks entry only, not locking, history or rechecks")
        with tenant_context(self.school):
            from .views import schedules_visible_to
            from .models import ExamSchedule

            listed = schedules_visible_to(_Request(user, self.school), ExamSchedule.objects.all())
            self.assertIn(self.paper_b2.pk, list(listed.values_list("pk", flat=True)))
        self._receive(self._return(ev).data)
        self.assertFalse(self._may_enter(user), "returned: no longer")
        self.assertFalse(self._may_enter(self.ev2.login_user), "never the other evaluator")


class ShortfallTests(ReturnBase):
    def _shortfall(self):
        ev = self._acked()
        self._receive(self._return(ev, n=2, note="one lost").data, n=2)
        with tenant_context(self.school):
            return ScriptDiscrepancy.objects.get(category="return_short_ordinary")

    def _resolve(self, d, user, **body):
        return self._req(ShortfallViewSet, {"post": "resolve"}, "post", user, body, pk=str(d.pk))

    def test_listing_shows_every_stage_to_viewers(self):
        self._shortfall()
        r = self._req(ShortfallViewSet, {"get": "list"}, "get", self.viewer, {"examination": str(self.exam.pk), "status": "open"})
        self.assertEqual(r.status_code, 200, r.data)
        [row] = r.data["results"]
        self.assertEqual((row["stage"], row["difference"], r.data["can_resolve"]), ("return", 1, False))
        self.assertEqual(self._req(ShortfallViewSet, {"get": "list"}, "get", self.ev2.login_user, {}).status_code, 403)

    def test_a_manager_resolves_once_with_an_outcome_and_a_note(self):
        d = self._shortfall()
        self.assertEqual(self._resolve(d, self.viewer, resolution="found", note="x").status_code, 403)
        self.assertEqual(self._resolve(d, self.manager, resolution="lost", note="x").data["code"], "resolution_required")
        self.assertEqual(self._resolve(d, self.manager, resolution="found").data["code"], "note_required")
        r = self._resolve(d, self.manager, resolution="found", note="It was in the HOD's cupboard.")
        self.assertEqual((r.status_code, r.data["status"], r.data["resolution_label"]), (200, "resolved", "Found"))
        again = self._resolve(d, self.manager, resolution="recorded_in_error", note="y")
        self.assertEqual((again.status_code, again.data["code"]), (409, "already_resolved"))
        with tenant_context(self.school):
            fresh = ScriptDiscrepancy.objects.get(pk=d.pk)
            self.assertEqual((fresh.should_be, fresh.actual, fresh.explanation), (3, 2, "one lost"), "the record stays")
            fresh.actual = 3
            with self.assertRaises(ValueError):
                fresh.save()
        self.assertEqual(len(self._audits("exam_shortfall_resolved")), 1)


class SummaryStateTests(ReturnBase):
    def test_states_after_acknowledgment(self):
        ev = self._acked()
        with tenant_context(self.school):
            pe = PaperEvaluation.objects.get(pk=ev["id"])
            self.assertEqual(evaluation.summary_state(pe), "acknowledged")
        r = self._return(ev).data
        with tenant_context(self.school):
            self.assertEqual(evaluation.summary_state(PaperEvaluation.objects.get(pk=ev["id"])), "returned")
        self._receive(r)
        with tenant_context(self.school):
            self.assertEqual(evaluation.summary_state(PaperEvaluation.objects.get(pk=ev["id"])), "received_back")


class ReviewFixTests(ReturnBase):
    """Fixes from the branch review: re-linking a changed login while scripts are held, switching handover off with
    a return waiting, and deleting a paper or examination that has an evaluator."""

    def test_a_changed_login_is_re_linked_with_a_reason_and_the_scripts_can_come_back(self):
        from profiles.models import Profile

        ev = self._acked()
        with tenant_context(self.school):
            other = self._teacher("E8", login=True).login_user
            Profile.objects.filter(pk=self.ev1.profile_id).update(user_id=other.id)
        self.assertEqual(self._return(ev, user=other).data["code"], "evaluator_login_changed")
        body = {"schedule": str(self.paper_b2.pk), "staff": str(self.ev1.pk), "request_key": key(), "version": ev["version"]}
        no_reason = self._req(PaperEvaluationViewSet, {"post": "assign"}, "post", self.assigner, body)
        self.assertEqual(no_reason.data["code"], "reason_required")
        relinked = self._req(PaperEvaluationViewSet, {"post": "assign"}, "post", self.assigner,
                             {**body, "request_key": key(), "reason": "New login after a password reset"})
        self.assertEqual(relinked.status_code, 200, relinked.data)
        r = self._return(relinked.data, user=other)
        self.assertEqual(r.status_code, 200, r.data)
        other_staff = {**body, "staff": str(self.ev2.pk), "request_key": key(), "version": r.data["version"], "reason": "x"}
        self.assertEqual(self._req(PaperEvaluationViewSet, {"post": "assign"}, "post", self.assigner, other_staff)
                         .data["code"], "invalid_state", "a different evaluator is still refused once scripts are out")

    def test_handover_cannot_be_switched_off_while_a_return_waits(self):
        from rest_framework.test import force_authenticate

        from .views import ExaminationSettingsView

        def patch(value):
            with tenant_context(self.school):
                request = self.factory.patch("/x/", {"script_handover_enabled": value}, format="json")
                request.tenant = self.school
                force_authenticate(request, user=self.owner)
                return ExaminationSettingsView.as_view()(request)

        returned = self._return(self._acked()).data
        refused = patch(False)
        self.assertEqual(refused.status_code, 400)
        self.assertIn("waiting for the Exam Cell", str(refused.data))
        self._receive(returned)
        self.assertEqual(patch(False).status_code, 200)

    def test_a_paper_with_only_an_evaluator_is_refused_for_custody_not_marks(self):
        from rest_framework import serializers

        from .services import lock_for_schedule_delete

        self._assign(self.ev1)
        with tenant_context(self.school):
            from django.db import transaction

            with self.assertRaises(serializers.ValidationError) as caught, transaction.atomic():
                lock_for_schedule_delete(self.paper_b2)
        self.assertIn("evaluator assigned", str(caught.exception.detail))
