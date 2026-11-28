"""Answer-script handover, room to Exam Cell (C1): the batch, its counts, who may do what, the history, the custody
protection of seating, papers, examinations and room reports, the feature switch, audit rollback and races."""
import io
import threading
import time
import uuid

from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django_tenants.utils import tenant_context
from rest_framework.test import force_authenticate

from organizations.models import Domain, Organization
from roles.models import Permission, Role
from roles.signals import seed_default_roles

from . import allocation, handover, hall
from .allocation import AllocationError
from .handover import Actor, HandoverError
from .handover_views import HandoverStatusView, HandoverSummaryView, ScriptBatchViewSet, ScriptTransferViewSet
from .marks import record_marks
from .models import (
    ExamInvigilation, ExamMark, ExamRoomReport, ExamSchedule, ExamSitting, Examination, ExaminationSettings,
    ScriptBatch, ScriptBatchLine, ScriptDiscrepancy, ScriptHandoverEvent, ScriptTransfer,
)
from .tests_seating_protection import ProtectionBase
from .tests_sitting_consistency import HOLD, _run_named
from .views import ExaminationSettingsView, ExaminationViewSet, ExamScheduleViewSet

HANDOVER_PERMISSIONS = ("manage_script_handover", "receive_exam_scripts", "view_script_handover")


def key():
    return uuid.uuid4().hex


class HandoverBase(ProtectionBase):
    """Sitting 2 (class B's Math, DAY2): three students seated in R1. T9 and T8 are on duty there with logins.
    The school has turned script handover on. ``cell`` and ``cell2`` receive for the Exam Cell; ``manager`` manages
    handover; ``viewer`` may only look."""

    def setUp(self):
        super().setUp()
        with tenant_context(self.school):
            ExaminationSettings.objects.update_or_create(singleton=True, defaults={"script_handover_enabled": True})
            self.inv = self._teacher("T9", login=True)
            self.inv2 = self._teacher("T8", login=True)
            for member in (self.inv, self.inv2):
                ExamInvigilation.objects.create(sitting=self.sitting2, room=self.room_small, staff=member)
            self.stranger = self._teacher("T7", login=True)  # a teacher with no duty in R1
            self.cell = self._role_user("exam_cell", ["receive_exam_scripts"], "cell")
            self.cell2 = self._role_user("exam_cell", ["receive_exam_scripts"], "cell2")
            self.manager = self._role_user("script_mgr", ["manage_script_handover"], "mgr")
            self.viewer = self._role_user("script_view", ["view_script_handover"], "viewer")

    # --- helpers ---------------------------------------------------------------------------------------------

    def _role_user(self, slug, codenames, label):
        role, created = Role.objects.get_or_create(slug=slug, defaults={"name": slug.replace("_", " ").title()})
        if created:
            role.permissions.set(Permission.objects.filter(codename__in=codenames))
        return self._user(slug, label)

    def _req(self, viewset, mapping, method, user, data=None, **kwargs):
        with tenant_context(self.school):
            return self._call(viewset, mapping, method, user, data, **kwargs)

    def _plain(self, view, user, params=None):
        """GET an APIView (not a viewset) in this school."""
        with tenant_context(self.school):
            request = self.factory.get("/x/", params or {})
            request.tenant = self.school
            force_authenticate(request, user=user)
            return view.as_view()(request)

    def _lines(self, ordinary=3, damaged=0, malpractice=0, paper=None):
        return [{"schedule": str((paper or self.paper_b2).pk), "ordinary": ordinary, "damaged": damaged, "malpractice": malpractice}]

    def _prepare(self, user=None, lines=None, version=None, note="", request_key=None, sitting=None, room=None):
        body = {"sitting": str((sitting or self.sitting2).pk), "room": str((room or self.room_small).pk),
                "lines": self._lines() if lines is None else lines, "request_key": request_key or key()}
        if version is not None:
            body["version"] = version
        if note:
            body["shortfall_note"] = note
        return self._req(ScriptBatchViewSet, {"post": "room"}, "post", user or self.inv.login_user, body)

    def _room(self, user=None, sitting=None, room=None):
        return self._req(ScriptBatchViewSet, {"get": "room"}, "get", user or self.inv.login_user,
                         {"sitting": str((sitting or self.sitting2).pk), "room": str((room or self.room_small).pk)})

    def _send(self, batch, user=None, version=None, request_key=None):
        return self._req(ScriptBatchViewSet, {"post": "send"}, "post", user or self.inv.login_user,
                         {"version": batch["version"] if version is None else version, "request_key": request_key or key()},
                         pk=batch["id"])

    def _close(self, verb, batch, user=None, version=None, request_key=None, **extra):
        transfer = batch["open_transfer"]["id"] if batch.get("open_transfer") else batch["last_transfer"]["id"]
        body = {"version": batch["version"] if version is None else version, "request_key": request_key or key(), **extra}
        return self._req(ScriptTransferViewSet, {"post": verb}, "post", user or self.cell, body, pk=transfer)

    def _sent_batch(self, lines=None, note=""):
        prepared = self._prepare(lines=lines, note=note)
        self.assertEqual(prepared.status_code, 200, prepared.data)
        sent = self._send(prepared.data["batch"])
        self.assertEqual(sent.status_code, 200, sent.data)
        return sent.data["batch"]

    def _batch(self):
        with tenant_context(self.school):
            return ScriptBatch.objects.get(sitting=self.sitting2, room=self.room_small)

    def _events(self):
        with tenant_context(self.school):
            return list(ScriptHandoverEvent.objects.order_by("created_at", "batch_version").values_list("action", flat=True))

    def _custody(self):
        """Every handover row, for 'nothing changed' assertions."""
        with tenant_context(self.school):
            return (
                sorted(ScriptBatch.objects.values_list("id", "state", "version", "holder_kind", "holder_user_id")),
                sorted(ScriptBatchLine.objects.values_list("id", "declared_ordinary", "declared_damaged", "declared_malpractice",
                                                           "received_ordinary", "received_damaged", "received_malpractice")),
                sorted(ScriptTransfer.objects.values_list("id", "state")),
                ScriptHandoverEvent.objects.count(),
                ScriptDiscrepancy.objects.count(),
            )

    def _mark_hall(self, statuses):
        with tenant_context(self.school):
            records = []
            for student, status in statuses:
                record = {"student": str(student.pk), "status": status}
                if status == "late":
                    record["arrival_time"] = "09:30"
                records.append(record)
            return hall.mark_attendance(ExamSitting.objects.get(pk=self.sitting2.pk), self.room_small, records, user=self.owner)


# --- the feature switch and the model guarantees ---------------------------------------------------------------


class SettingAndModelTests(HandoverBase):
    def test_off_by_default_and_while_off_every_write_is_refused_but_reading_works(self):
        with tenant_context(self.school):
            self.assertFalse(ExaminationSettings().script_handover_enabled)
            ExaminationSettings.objects.update(script_handover_enabled=False)
        r = self._prepare()
        self.assertEqual((r.status_code, r.data["code"]), (400, "feature_disabled"))
        self.assertEqual(self._custody()[0], [])
        room = self._room()
        self.assertEqual(room.status_code, 200, room.data)
        self.assertFalse(room.data["enabled"])
        self.assertEqual([line["expected"] for line in room.data["draft"]], [3])
        status = self._plain(HandoverStatusView, self.viewer)
        self.assertEqual((status.data["enabled"], status.data["has_history"]), (False, False))

    def test_the_database_enforces_one_batch_per_room_and_clean_counts(self):
        batch = self._prepare().data["batch"]
        with tenant_context(self.school):
            row = ScriptBatch.objects.get(pk=batch["id"])
            line = row.lines.get()
            for attempt in (
                lambda: ScriptBatch.objects.create(examination=self.exam, sitting=self.sitting2, room=self.room_small),
                lambda: ScriptBatchLine.objects.create(batch=row, schedule=self.paper_b2, expected_count=3, declared_ordinary=1,
                                                       declared_damaged=0, declared_malpractice=0),
                lambda: ScriptBatchLine.objects.filter(pk=line.pk).update(declared_damaged=-1),
                lambda: ScriptBatchLine.objects.filter(pk=line.pk).update(received_ordinary=4, received_damaged=0, received_malpractice=0),
                lambda: ScriptBatchLine.objects.filter(pk=line.pk).update(received_ordinary=1),
                lambda: ScriptBatch.objects.filter(pk=row.pk).update(state="lost"),
                lambda: ScriptTransfer.objects.create(batch=row, batch_version=1, request_key="k1", sent_by_user_id=self.owner.id,
                                                      sent_at=row.created_at, received_by_user_id=self.owner.id),
            ):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    attempt()
            ScriptTransfer.objects.create(batch=row, batch_version=1, request_key="k2", sent_by_user_id=self.owner.id, sent_at=row.created_at)
            with self.assertRaises(IntegrityError), transaction.atomic():
                ScriptTransfer.objects.create(batch=row, batch_version=1, request_key="k3", sent_by_user_id=self.owner.id, sent_at=row.created_at)

    def test_history_is_append_only(self):
        self._prepare()
        with tenant_context(self.school):
            event = ScriptHandoverEvent.objects.get()
            event.note = "rewritten"
            for attempt in (event.save, event.delete, lambda: ScriptHandoverEvent.objects.update(note="x"),
                            lambda: ScriptHandoverEvent.objects.all().delete()):
                with self.assertRaises(ValueError):
                    attempt()
            self.assertEqual(ScriptHandoverEvent.objects.get().note, "")


# --- preparing a batch ---------------------------------------------------------------------------------------


class PrepareTests(HandoverBase):
    def test_expected_comes_from_the_seats_absent_left_out_late_and_unmarked_counted(self):
        self._mark_hall([(self.students_b[0], "absent"), (self.students_b[1], "late")])
        r = self._prepare(lines=self._lines(ordinary=1, damaged=1))
        self.assertEqual(r.status_code, 200, r.data)
        line = r.data["batch"]["lines"][0]
        self.assertEqual((line["expected"], line["declared"]), (2, {"ordinary": 1, "damaged": 1, "malpractice": 0}))
        self.assertEqual((r.data["batch"]["state"], r.data["batch"]["holder"]["kind"], r.data["batch"]["version"]),
                         ("prepared", "invigilator", 1))
        self.assertEqual(self._events(), ["prepared"])
        self.assertEqual(len(self._audits("exam_script_batch_prepared")), 1)

    def test_bad_counts_are_refused_and_nothing_is_saved(self):
        for lines, code in (
            ([], "invalid"),
            (self._lines(paper=self.paper_a), "wrong_paper"),
            (self._lines() + self._lines(), "duplicate_paper"),
            (self._lines(ordinary=-1), "invalid"),
            (self._lines(ordinary=True), "invalid"),
            (self._lines(ordinary="3"), "invalid"),
            (self._lines(ordinary=2, damaged=1, malpractice=1), "over_expected"),  # 4 scripts for 3 students
            (self._lines(ordinary=2), "shortfall_note_required"),
        ):
            r = self._prepare(lines=lines)
            self.assertEqual((r.status_code, r.data["code"]), (400, code), lines)
        self.assertEqual(self._custody(), ([], [], [], 0, 0))
        self.assertEqual(self._prepare(lines=self._lines(ordinary=2), note="One script blank and withdrawn").status_code, 200)

    def test_two_papers_in_a_room_get_a_line_each_and_one_bad_line_refuses_all(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_big.id])  # Math A (4) and English B (3)
            ExamInvigilation.objects.create(sitting=self.sitting1, room=self.room_big, staff=self.inv)
        good = self._lines(ordinary=3, damaged=0, malpractice=1, paper=self.paper_a) + self._lines(ordinary=2, damaged=1, paper=self.paper_b)
        bad = good[:1] + self._lines(ordinary=4, paper=self.paper_b)
        for lines in (bad, good[:1]):
            r = self._prepare(lines=lines, sitting=self.sitting1, room=self.room_big)
            self.assertEqual(r.status_code, 400, r.data)
        with tenant_context(self.school):
            self.assertFalse(ScriptBatch.objects.exists())
        r = self._prepare(lines=good, sitting=self.sitting1, room=self.room_big)
        self.assertEqual(r.status_code, 200, r.data)
        lines = {line["subject"]: line for line in r.data["batch"]["lines"]}
        self.assertEqual((lines["Math"]["expected"], lines["Math"]["declared"]), (4, {"ordinary": 3, "damaged": 0, "malpractice": 1}))
        self.assertEqual((lines["English"]["expected"], lines["English"]["declared"]), (3, {"ordinary": 2, "damaged": 1, "malpractice": 0}))

    def test_changes_need_the_current_version_and_stop_once_sent(self):
        first = self._prepare().data["batch"]
        changed = self._prepare(lines=self._lines(ordinary=2, damaged=1), version=1)
        self.assertEqual((changed.status_code, changed.data["batch"]["version"]), (200, 2))
        stale = self._prepare(lines=self._lines(), version=1)
        self.assertEqual((stale.status_code, stale.data["code"]), (409, "stale_version"))
        # No version sent means "I saw no batch": someone else prepared it meanwhile, so reload (409), not a 400.
        no_version = self._prepare(lines=self._lines())
        self.assertEqual((no_version.status_code, no_version.data["code"]), (409, "stale_version"))
        self.assertEqual(self._send({**first, "version": 2}).status_code, 200)
        late = self._prepare(lines=self._lines(), version=3)
        self.assertEqual((late.status_code, late.data["code"]), (409, "invalid_state"))
        with tenant_context(self.school):
            updated = ScriptHandoverEvent.objects.get(action="updated")
            self.assertEqual((updated.counts_before[0]["ordinary"], updated.counts_after[0]["damaged"]), (3, 1))

    def test_a_repeated_request_key_returns_the_batch_and_records_nothing_again(self):
        k = key()
        first = self._prepare(request_key=k)
        again = self._prepare(request_key=k, lines=self._lines(ordinary=1))
        self.assertEqual((again.status_code, again.data["replayed"]), (200, True))
        self.assertEqual(again.data["batch"]["lines"][0]["declared"]["ordinary"], 3)  # the original, not the retry's
        self.assertEqual(first.data["batch"]["id"], again.data["batch"]["id"])
        self.assertEqual(self._events(), ["prepared"])
        self.assertEqual(len(self._audits("exam_script_batch_prepared")), 1)
        self.assertEqual(self._prepare(request_key="short").data["code"], "request_key_required")


# --- who may do what ------------------------------------------------------------------------------------------


class PermissionTests(HandoverBase):
    def test_only_an_invigilator_on_duty_or_a_manager_may_prepare_and_send(self):
        for user in (self.stranger.login_user, self.clerk, self.cell, self.viewer):
            r = self._prepare(user=user)
            self.assertEqual(r.status_code, 403, user)
        self.assertEqual(self._room(user=self.stranger.login_user).status_code, 403)
        self.assertEqual(self._room(user=self.viewer).status_code, 200)  # viewers may look
        batch = self._prepare(user=self.manager).data["batch"]
        self.assertEqual(self._send(batch, user=self.stranger.login_user).status_code, 403)
        self.assertEqual(self._send(batch, user=self.inv2.login_user).status_code, 200)  # any invigilator on duty here

    def test_receiving_needs_the_permission_and_is_never_by_the_sender(self):
        batch = self._sent_batch()
        for user in (self.inv.login_user, self.inv2.login_user, self.clerk, self.viewer):
            self.assertEqual(self._close("receive", batch, user=user, lines=self._lines()).status_code, 403, user)
        # The sender takes it back; a handover manager sends it - and so may not receive it either.
        self.assertEqual(self._close("cancel", batch, user=self.inv.login_user, reason="Recount").status_code, 200)
        resent = self._send(self._batch_dict(), user=self.manager)
        self.assertEqual(resent.status_code, 200, resent.data)
        refused_self = self._close("receive", resent.data["batch"], user=self.manager, lines=self._lines())
        self.assertEqual((refused_self.status_code, refused_self.data["code"]), (403, "sender_cannot_receive"))
        self.assertEqual(self._close("refuse", resent.data["batch"], user=self.manager, reason="x").data["code"], "sender_cannot_receive")
        ok = self._close("receive", resent.data["batch"], user=self.owner, lines=self._lines())  # the owner passes every check
        self.assertEqual((ok.status_code, ok.data["batch"]["state"]), (200, "received"))

    def _batch_dict(self):
        with tenant_context(self.school):
            return handover.load_batch(self._batch().pk)

    def test_invigilators_see_their_own_rooms_and_staff_with_the_permission_see_all(self):
        batch = self._prepare().data["batch"]
        listed = lambda user: self._req(ScriptBatchViewSet, {"get": "list"}, "get", user)  # noqa: E731
        self.assertEqual([b["id"] for b in listed(self.inv.login_user).data], [batch["id"]])
        self.assertEqual(listed(self.stranger.login_user).data, [])
        for user in (self.viewer, self.cell, self.manager, self.owner):
            self.assertEqual(len(listed(user).data), 1, user)
        detail = lambda user: self._req(ScriptBatchViewSet, {"get": "retrieve"}, "get", user, pk=batch["id"])  # noqa: E731
        self.assertEqual(detail(self.stranger.login_user).status_code, 404)
        self.assertEqual(detail(self.viewer).status_code, 200)
        history = self._req(ScriptBatchViewSet, {"get": "history"}, "get", self.inv.login_user, pk=batch["id"])
        self.assertEqual([e["action"] for e in history.data], ["prepared"])
        self.assertEqual(self._plain(HandoverSummaryView, self.stranger.login_user).status_code, 403)
        self.assertEqual(self._plain(HandoverSummaryView, self.viewer).data["prepared"], 1)

    def test_another_schools_ids_are_not_found_there(self):
        batch = self._prepare().data["batch"]
        suffix = uuid.uuid4().hex[:8]
        connection.set_schema_to_public()
        other = Organization.objects.create(schema_name=f"hand_{suffix}", name="Other School")
        Domain.objects.create(domain=f"hand-{suffix}.localhost", tenant=other, is_primary=True)
        with tenant_context(other):
            seed_default_roles()
            owner = self._user("owner", "otherowner")
            ExaminationSettings.objects.create(singleton=True, script_handover_enabled=True)
            for mapping, method, pk in (({"get": "retrieve"}, "get", batch["id"]), ({"get": "history"}, "get", batch["id"]),
                                        ({"post": "send"}, "post", batch["id"])):
                request = self.factory.get("/x/") if method == "get" else self.factory.post("/x/", {"version": 1, "request_key": key()}, format="json")
                request.tenant = other
                force_authenticate(request, user=owner)
                self.assertEqual(ScriptBatchViewSet.as_view(mapping)(request, pk=pk).status_code, 404, mapping)
            request = self.factory.get("/x/")
            request.tenant = other
            force_authenticate(request, user=owner)
            self.assertEqual(ScriptBatchViewSet.as_view({"get": "list"})(request).data, [])

    def test_new_permissions_reach_existing_roles_only_through_grant_permissions(self):
        with tenant_context(self.school):
            self.assertEqual(set(Permission.objects.filter(codename__in=HANDOVER_PERMISSIONS).values_list("codename", flat=True)),
                             set(HANDOVER_PERMISSIONS))
            staff = Role.objects.get(slug="staff")
            self.assertFalse(staff.permissions.filter(codename__in=HANDOVER_PERMISSIONS).exists())
        batch = self._sent_batch()
        self.assertEqual(self._close("receive", batch, user=self.clerk, lines=self._lines()).status_code, 403)
        call_command("grant_permissions", permissions=["receive_exam_scripts"], roles=["staff"],
                     schemas=[self.school.schema_name], apply=True, stdout=io.StringIO())
        connection.set_schema_to_public()
        ok = self._close("receive", batch, user=self.clerk, lines=self._lines())
        self.assertEqual(ok.status_code, 200, ok.data)


# --- the workflow -----------------------------------------------------------------------------------------------


class WorkflowTests(HandoverBase):
    def test_prepare_send_receive_in_full(self):
        prepared = self._prepare().data["batch"]
        sent = self._send(prepared)
        self.assertEqual(sent.status_code, 200, sent.data)
        batch = sent.data["batch"]
        self.assertEqual((batch["state"], batch["holder"]["kind"], batch["holder"]["name"]),
                         ("sent", "invigilator", self.inv.login_user.get_username()))
        self.assertEqual(batch["open_transfer"]["sent_by"], self.inv.login_user.get_username())
        got = self._close("receive", batch, lines=self._lines())
        self.assertEqual(got.status_code, 200, got.data)
        done = got.data["batch"]
        self.assertEqual((done["state"], done["holder"]["kind"], done["holder"]["name"]), ("received", "exam_cell", self.cell.get_username()))
        self.assertEqual(done["lines"][0]["received"], {"ordinary": 3, "damaged": 0, "malpractice": 0})
        self.assertEqual((done["last_transfer"]["state"], done["last_transfer"]["received_by"]), ("received", self.cell.get_username()))
        self.assertEqual(self._events(), ["prepared", "sent", "received"])
        for action in ("exam_script_batch_sent", "exam_script_batch_received"):
            self.assertEqual(len(self._audits(action)), 1, action)
        with tenant_context(self.school):
            self.assertFalse(ScriptDiscrepancy.objects.exists())

    def test_partial_receipt_keeps_both_counts_and_records_each_missing_class(self):
        batch = self._sent_batch(lines=self._lines(ordinary=1, damaged=1, malpractice=1))
        for lines, code in ((self._lines(ordinary=1, damaged=0, malpractice=1), "explanation_required"),
                            (self._lines(ordinary=2, damaged=0, malpractice=1), "over_declared"),  # reclassified: refused
                            (self._lines(ordinary=1, damaged=2, malpractice=0), "over_declared")):
            r = self._close("receive", batch, lines=lines)
            self.assertEqual((r.status_code, r.data["code"]), (400, code), lines)
        r = self._close("receive", batch, lines=self._lines(ordinary=1, damaged=0, malpractice=0), note="Two scripts not in the packet")
        self.assertEqual(r.status_code, 200, r.data)
        done = r.data["batch"]
        self.assertEqual((done["state"], done["open_discrepancies"]), ("partially_received", 2))
        self.assertEqual(done["lines"][0]["declared"], {"ordinary": 1, "damaged": 1, "malpractice": 1})
        self.assertEqual(done["lines"][0]["received"], {"ordinary": 1, "damaged": 0, "malpractice": 0})
        with tenant_context(self.school):
            found = sorted(ScriptDiscrepancy.objects.values_list("category", "should_be", "actual", "difference", "explanation",
                                                                 "recorded_by_name"))
        self.assertEqual(found, [("missing_damaged", 1, 0, 1, "Two scripts not in the packet", self.cell.get_username()),
                                 ("missing_malpractice", 1, 0, 1, "Two scripts not in the packet", self.cell.get_username())])
        self.assertEqual(self._events()[-1], "partially_received")
        self.assertEqual(len(self._audits("exam_script_batch_partially_received")), 1)

    def test_fewer_scripts_than_expected_are_explained_and_recorded_on_sending(self):
        batch = self._sent_batch(lines=self._lines(ordinary=2), note="One student left a blank sheet uncollected")
        with tenant_context(self.school):
            gap = ScriptDiscrepancy.objects.get()
        self.assertEqual((gap.category, gap.should_be, gap.actual, gap.difference), ("short_at_send", 3, 2, 1))
        self.assertEqual(str(gap.transfer_id), batch["open_transfer"]["id"])

    def test_sending_the_same_shortfall_again_after_a_refusal_keeps_one_record(self):
        batch = self._sent_batch(lines=self._lines(ordinary=2), note="One student left a blank sheet uncollected")
        back = self._close("refuse", batch, reason="Packet unsealed").data["batch"]
        self.assertEqual(self._send(back).status_code, 200)
        with tenant_context(self.school):
            self.assertEqual(ScriptDiscrepancy.objects.filter(category="short_at_send", status="open").count(), 1)

    def test_a_refusal_keeps_its_reason_and_the_batch_can_be_corrected_and_sent_again(self):
        batch = self._sent_batch()
        self.assertEqual(self._close("refuse", batch).data["code"], "reason_required")
        refused = self._close("refuse", batch, reason="Packet unsealed")
        self.assertEqual(refused.status_code, 200, refused.data)
        back = refused.data["batch"]
        self.assertEqual((back["state"], back["holder"]["kind"], back["holder"]["name"]),
                         ("refused", "invigilator", self.inv.login_user.get_username()))
        self.assertIsNone(back["open_transfer"])
        corrected = self._prepare(lines=self._lines(ordinary=2, damaged=1), version=back["version"])
        self.assertEqual(corrected.data["batch"]["state"], "prepared")
        again = self._send(corrected.data["batch"])
        self.assertEqual(again.status_code, 200, again.data)
        with tenant_context(self.school):
            first, second = ScriptTransfer.objects.order_by("sent_at")
        self.assertEqual((first.state, first.refusal_reason, first.closed_by_name), ("refused", "Packet unsealed", self.cell.get_username()))
        self.assertEqual((second.state, second.previous_id), ("sent", first.pk))
        self.assertEqual(self._events(), ["prepared", "sent", "refused", "updated", "sent"])

    def test_only_the_sender_or_a_manager_cancels_and_never_after_receipt(self):
        batch = self._sent_batch()
        for user in (self.inv2.login_user, self.cell):
            self.assertEqual(self._close("cancel", batch, user=user, reason="x").status_code, 403, user)
        self.assertEqual(self._close("cancel", batch, user=self.inv.login_user).data["code"], "reason_required")
        cancelled = self._close("cancel", batch, user=self.inv.login_user, reason="Wrong packet")
        self.assertEqual((cancelled.status_code, cancelled.data["batch"]["state"]), (200, "prepared"))
        sent = self._send(cancelled.data["batch"], user=self.inv.login_user).data["batch"]
        received = self._close("receive", sent, lines=self._lines()).data["batch"]
        late = self._close("cancel", received, user=self.manager, reason="Undo")
        self.assertEqual((late.status_code, late.data["code"]), (409, "invalid_state"))
        with tenant_context(self.school):
            self.assertEqual(sorted(ScriptTransfer.objects.values_list("state", flat=True)), ["cancelled", "received"])

    def test_a_stale_version_is_409_and_a_retried_send_is_answered_once(self):
        batch = self._prepare().data["batch"]
        stale = self._send(batch, version=7)
        self.assertEqual((stale.status_code, stale.data["code"]), (409, "stale_version"))
        k = key()
        first = self._send(batch, request_key=k)
        retry = self._send(batch, request_key=k)
        self.assertEqual((first.status_code, retry.status_code, retry.data["replayed"]), (200, 200, True))
        again = self._send(first.data["batch"])
        self.assertEqual((again.status_code, again.data["code"]), (409, "invalid_state"))
        with tenant_context(self.school):
            self.assertEqual(ScriptTransfer.objects.count(), 1)
        self.assertEqual(self._events(), ["prepared", "sent"])
        self.assertEqual(len(self._audits("exam_script_batch_sent")), 1)

    def test_rooms_arrive_in_any_order(self):
        with tenant_context(self.school):
            allocation.allocate_rooms(self.sitting1, room_ids=[self.room_small.id, self.room_small2.id])
            ExamInvigilation.objects.create(sitting=self.sitting1, room=self.room_small, staff=self.inv)
            ExamInvigilation.objects.create(sitting=self.sitting1, room=self.room_small2, staff=self.inv2)
        batches = {}
        for room, user in ((self.room_small2, self.inv2), (self.room_small, self.inv)):
            draft = self._room(user=user.login_user, sitting=self.sitting1, room=room).data["draft"]
            lines = [{"schedule": d["schedule"], "ordinary": d["expected"], "damaged": 0, "malpractice": 0} for d in draft]
            prepared = self._prepare(user=user.login_user, lines=lines, sitting=self.sitting1, room=room)
            self.assertEqual(prepared.status_code, 200, prepared.data)
            batches[room.pk] = self._send(prepared.data["batch"], user=user.login_user).data["batch"]
        for room in (self.room_small2, self.room_small):  # the later room is received first
            batch = batches[room.pk]
            lines = [{"schedule": l["schedule"], **l["declared"]} for l in batch["lines"]]
            self.assertEqual(self._close("receive", batch, lines=lines).status_code, 200)
        self.assertEqual(self._summary_counts()["received"], 2)

    def _summary_counts(self):
        with tenant_context(self.school):
            return handover.summary()


# --- protection of the records the scripts depend on -----------------------------------------------------------


class ProtectionTests(HandoverBase):
    def test_a_prepared_batch_blocks_clear_seating_reallocation_and_sitting_removal(self):
        self._prepare()
        before = self._full_state(), self._custody()
        cleared = self._clear_view()
        self.assertEqual(cleared.status_code, 400)
        self.assertIn("1 answer-script handover batch(es)", str(cleared.data))
        moved = self._allocate_view()
        self.assertEqual(moved.status_code, 400)
        self.assertIn("answer-script handover", str(moved.data))
        self.assertEqual((self._full_state(), self._custody()), before)
        with tenant_context(self.school):
            with self.assertRaises(ProtectedError), transaction.atomic():
                ExamSitting.objects.filter(pk=self.sitting2.pk).delete()

    def test_a_paper_in_a_batch_cannot_be_deleted(self):
        self._prepare()
        before = self._state()
        r = self._delete(self.paper_b2)
        self.assertEqual(r.status_code, 400)
        self.assertIn("handover batch", str(r.data))
        self.assertEqual(self._state(), before)

    def test_a_draft_examination_with_custody_records_cannot_be_deleted(self):
        self._prepare()
        r = self._req(ExaminationViewSet, {"delete": "destroy"}, "delete", self.owner, pk=self.exam.pk)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Answer scripts of this examination have been handed over", str(r.data))
        self.assertNotIn("Marks have been entered", str(r.data))
        with tenant_context(self.school):
            self.assertTrue(Examination.objects.filter(pk=self.exam.pk).exists())
            self.assertEqual(ScriptBatch.objects.count(), 1)

    def test_the_room_report_is_editable_until_the_batch_is_sent_and_frozen_after(self):
        sitting = lambda: ExamSitting.objects.get(pk=self.sitting2.pk)  # noqa: E731
        with tenant_context(self.school):
            hall.submit_room_report(sitting(), self.room_small, scripts_collected=3, incidents="", user=self.owner)
        prepared = self._prepare().data["batch"]
        with tenant_context(self.school):
            hall.submit_room_report(sitting(), self.room_small, scripts_collected=2, incidents="Torn", user=self.owner)
            self.assertIsNone(hall.room_report(sitting(), self.room_small)["frozen_by_handover"])
        sent = self._send(prepared).data["batch"]
        with tenant_context(self.school):
            with self.assertRaises(hall.HallError) as caught:
                hall.submit_room_report(sitting(), self.room_small, scripts_collected=3, incidents="", user=self.owner)
            self.assertIn("room report is frozen", str(caught.exception))
            report = ExamRoomReport.objects.get()
            self.assertEqual((report.scripts_collected, report.incidents), (2, "Torn"))
            self.assertEqual(hall.room_report(sitting(), self.room_small)["frozen_by_handover"], "sent")
        self._close("cancel", sent, user=self.inv.login_user, reason="Recount")
        with tenant_context(self.school):  # back with the invigilator, prepared: the report can be corrected again
            hall.submit_room_report(sitting(), self.room_small, scripts_collected=3, incidents="", user=self.owner)

    def test_marks_entry_is_independent_and_publication_warns_but_goes_ahead(self):
        self._sent_batch()
        with tenant_context(self.school):
            record_marks(self.paper_b2, [{"student": str(self.students_b[0].pk), "attendance": "present", "is_absent": False,
                                          "marks_obtained": "50"}], entered_by=None, user_id=None, reason="")
            self.assertTrue(ExamMark.objects.filter(exam_schedule=self.paper_b2, student=self.students_b[0]).exists())
        r = self._req(ExaminationViewSet, {"post": "publish"}, "post", self.owner, {"incomplete_reason": "Test publish"}, pk=self.exam.pk)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["is_published"])
        self.assertEqual((r.data["script_handover"]["in_transit"], r.data["script_handover"]["has_warnings"]), (1, True))
        received = self._close("receive", self._batch_after(), lines=self._lines())  # handover goes on after publishing
        self.assertEqual(received.status_code, 200, received.data)

    def _batch_after(self):
        with tenant_context(self.school):
            return handover.load_batch(self._batch().pk)

    def test_switching_off_is_audited_refused_while_in_transit_and_keeps_history(self):
        def patch(value):
            with tenant_context(self.school):
                request = self.factory.patch("/x/", {"script_handover_enabled": value}, format="json")
                request.tenant = self.school
                force_authenticate(request, user=self.owner)
                return ExaminationSettingsView.as_view()(request)

        batch = self._sent_batch()
        refused = patch(False)
        self.assertEqual(refused.status_code, 400)
        self.assertIn("on their way to the Exam Cell", str(refused.data))
        self.assertEqual(self._audits("exam_script_handover_setting_changed"), [])
        self._close("receive", batch, lines=self._lines())
        off = patch(False)
        self.assertEqual((off.status_code, off.data["script_handover_enabled"]), (200, False))
        [audit] = self._audits("exam_script_handover_setting_changed")
        self.assertEqual(audit.changes, {"enabled": [True, False]})
        self.assertEqual(self._prepare(sitting=self.sitting2).data["code"], "feature_disabled")
        listed = self._req(ScriptBatchViewSet, {"get": "list"}, "get", self.viewer)
        self.assertEqual([b["state"] for b in listed.data], ["received"])
        with tenant_context(self.school):
            request = self.factory.get("/x/")
            request.tenant = self.school
            force_authenticate(request, user=self.viewer)
            status = HandoverStatusView.as_view()(request)
        self.assertEqual((status.data["enabled"], status.data["has_history"]), (False, True))


# --- a failed audit record rolls everything back ---------------------------------------------------------------


class AuditFailureTests(HandoverBase):
    def test_every_transition_rolls_back_when_its_audit_record_fails(self):
        with self._broken():
            r = self._prepare()
        self.assertEqual((r.status_code, r.data["code"]), (503, "audit_unavailable"))
        self.assertEqual(self._custody(), ([], [], [], 0, 0))

        batch = self._prepare(lines=self._lines(ordinary=2), note="One missing").data["batch"]
        before = self._custody()
        with self._broken():
            self.assertEqual(self._send(batch).status_code, 503)
        self.assertEqual(self._custody(), before)  # still prepared, no transfer, no discrepancy, no event

        sent = self._send(batch).data["batch"]
        before = self._custody()
        for verb, extra in (("receive", {"lines": self._lines(ordinary=1), "note": "short"}), ("refuse", {"reason": "x"})):
            with self._broken():
                self.assertEqual(self._close(verb, sent, **extra).status_code, 503, verb)
            self.assertEqual(self._custody(), before, verb)
        with self._broken():
            self.assertEqual(self._close("cancel", sent, user=self.inv.login_user, reason="x").status_code, 503)
        self.assertEqual(self._custody(), before)


# --- races: two connections, the first holding its locks ------------------------------------------------------


class RaceTests(HandoverBase):
    def _service_actor(self, user, **flags):
        return Actor(user, **flags)

    def _prepare_now(self, k=None):
        with tenant_context(self.school):
            return handover.prepare(self.sitting2.pk, self.room_small.pk,
                                    {"lines": self._lines(), "request_key": k or key()},
                                    actor=self._service_actor(self.inv.login_user))

    def _assert_waited(self, took):
        self.assertGreater(took, HOLD / 2, "the second operation did not wait for the first one's locks")

    def test_two_invigilators_sending_at_once_make_one_transfer(self):
        batch, _ = self._prepare_now()
        send = lambda user: handover.send(batch.pk, {"version": 1, "request_key": key()}, actor=self._service_actor(user))  # noqa: E731
        first, second, took = self._first_then_second(lambda: send(self.inv.login_user), lambda: send(self.inv2.login_user),
                                                      handover, "_audit")
        self.assertEqual(first[0].state, "sent")
        self._assert_waited(took)
        self.assertIsInstance(second, HandoverError)
        self.assertEqual(second.status, 409)
        with tenant_context(self.school):
            self.assertEqual(ScriptTransfer.objects.count(), 1)
        self.assertEqual(self._events(), ["prepared", "sent"])

    def test_two_receivers_at_once_receive_once(self):
        sent = self._sent_batch()
        transfer = sent["open_transfer"]["id"]
        get = lambda user: handover.receive(transfer, {"version": sent["version"], "request_key": key(), "lines": self._lines()},  # noqa: E731
                                            actor=self._service_actor(user, receiver=True))
        first, second, took = self._first_then_second(lambda: get(self.cell), lambda: get(self.cell2), handover, "_audit")
        self.assertEqual(first[0].state, "received")
        self._assert_waited(took)
        self.assertIsInstance(second, HandoverError)
        self.assertEqual(second.status, 409)
        with tenant_context(self.school):
            self.assertEqual(ScriptTransfer.objects.get().received_by_user_id, self.cell.id)
        self.assertEqual(self._events(), ["prepared", "sent", "received"])

    def test_preparing_first_then_clear_waits_and_refuses(self):
        clear = lambda: allocation.clear_seating(ExamSitting.objects.get(pk=self.sitting2.pk))  # noqa: E731
        first, cleared, took = self._first_then_second(self._prepare_now, clear, handover, "_audit")
        self._assert_waited(took)
        self.assertIsInstance(cleared, AllocationError)
        self.assertIn("answer-script handover", str(cleared))
        self.assertEqual(self._counts()[0], 3)

    def test_clear_first_then_preparing_waits_and_finds_no_seats(self):
        from . import booking

        clear = lambda: allocation.clear_seating(ExamSitting.objects.get(pk=self.sitting2.pk))  # noqa: E731
        cleared, prepared, took = self._first_then_second(clear, self._prepare_now, booking, "audit_required")
        self.assertEqual(cleared["seats_removed"], 3)
        self._assert_waited(took)
        self.assertIsInstance(prepared, HandoverError)
        self.assertEqual(prepared.code, "no_seats")
        self.assertEqual(self._custody()[0], [])

    def test_send_and_a_room_report_never_interleave(self):
        batch, _ = self._prepare_now()
        report = lambda n: hall.submit_room_report(ExamSitting.objects.get(pk=self.sitting2.pk), self.room_small,  # noqa: E731
                                                   scripts_collected=n, incidents="", user=self.owner)
        send = lambda version: handover.send(batch.pk, {"version": version, "request_key": key()},  # noqa: E731
                                             actor=self._service_actor(self.inv.login_user))
        # The report first: the send waits, then goes ahead; the report stands as written.
        reported, sent, took = self._first_then_second(lambda: report(2), lambda: send(1), hall, "log_action")
        self._assert_waited(took)
        self.assertEqual(reported["scripts_collected"], 2)
        self.assertEqual(sent[0].state, "sent")
        with tenant_context(self.school):
            handover.cancel(ScriptTransfer.objects.get().pk, {"version": 2, "request_key": key(), "reason": "again"},
                            actor=self._service_actor(self.inv.login_user))
        # The send first: the report waits, then finds the room frozen and changes nothing.
        sent, refused, took = self._first_then_second(lambda: send(3), lambda: report(3), handover, "_audit")
        self._assert_waited(took)
        self.assertIsInstance(refused, hall.HallError)
        with tenant_context(self.school):
            self.assertEqual(ExamRoomReport.objects.get().scripts_collected, 2)

    def test_receive_first_then_cancel_waits_and_finds_it_received(self):
        sent = self._sent_batch()
        transfer = sent["open_transfer"]["id"]
        got = lambda: handover.receive(transfer, {"version": sent["version"], "request_key": key(), "lines": self._lines()},  # noqa: E731
                                       actor=self._service_actor(self.cell, receiver=True))
        undo = lambda: handover.cancel(transfer, {"version": sent["version"], "request_key": key(), "reason": "x"},  # noqa: E731
                                       actor=self._service_actor(self.inv.login_user))
        received, cancelled, took = self._first_then_second(got, undo, handover, "_audit")
        self._assert_waited(took)
        self.assertEqual(received[0].state, "received")
        self.assertIsInstance(cancelled, HandoverError)
        self.assertEqual(cancelled.status, 409)
        with tenant_context(self.school):
            self.assertEqual(ScriptTransfer.objects.get().state, "received")

    def test_preparing_first_then_the_paper_delete_waits_and_is_refused(self):
        def delete():
            return self._call(ExamScheduleViewSet, {"delete": "destroy"}, "delete", self.owner, pk=self.paper_b2.pk)

        first, deleted, took = self._first_then_second(self._prepare_now, delete, handover, "_audit")
        self._assert_waited(took)
        self.assertEqual(deleted.status_code, 400)
        self.assertIn("handover batch", str(deleted.data))
        with tenant_context(self.school):
            self.assertTrue(ExamSchedule.objects.filter(pk=self.paper_b2.pk).exists())

    def test_examination_delete_and_preparing_wait_for_each_other(self):
        def delete():
            return self._call(ExaminationViewSet, {"delete": "destroy"}, "delete", self.owner, pk=self.exam.pk)

        # Preparing first: the delete waits for the examination lock, then sees the batch and refuses.
        first, deleted, took = self._first_then_second(self._prepare_now, delete, handover, "_audit")
        self._assert_waited(took)
        self.assertEqual(deleted.status_code, 400)
        self.assertIn("Answer scripts of this examination", str(deleted.data))

    def test_examination_delete_first_then_preparing_finds_it_gone(self):
        from . import approval

        def delete():
            return self._call(ExaminationViewSet, {"delete": "destroy"}, "delete", self.owner, pk=self.exam.pk)

        deleted, prepared, took = self._first_then_second(delete, self._prepare_now, approval, "release_empty_drafts")
        self.assertEqual(deleted.status_code, 204, getattr(deleted, "data", None))
        self._assert_waited(took)
        self.assertIsInstance(prepared, HandoverError)
        self.assertEqual(prepared.status, 404)
        self.assertEqual(self._custody(), ([], [], [], 0, 0))

    def test_publication_and_preparing_neither_block_nor_deadlock(self):
        from .services import publish_examination

        ready, box_pub, box_prep = threading.Event(), {}, {}
        with tenant_context(self.school):  # publishing needs at least one mark; the rest is published with a reason
            record_marks(self.paper_b2, [{"student": str(self.students_b[0].pk), "attendance": "present", "is_absent": False,
                                          "marks_obtained": "50"}], entered_by=None, user_id=None, reason="")

        def hold(exam, count):  # inside the publish transaction, holding the examination row FOR UPDATE
            ready.set()
            time.sleep(HOLD)

        publish = lambda: publish_examination(Examination.objects.get(pk=self.exam.pk), incomplete_reason="test",  # noqa: E731
                                              on_incomplete=lambda *a: None, on_published=hold)
        t1 = _run_named(self.school, publish, box_pub, "publisher")
        self.assertTrue(ready.wait(30), f"publishing never reached its hold point: {box_pub.get('out')!r}")
        started = time.monotonic()
        t2 = _run_named(self.school, self._prepare_now, box_prep, "preparer")
        t2.join(60)
        took = time.monotonic() - started
        t1.join(60)
        self.assertFalse(isinstance(box_pub.get("out"), Exception), box_pub.get("out"))
        self._assert_waited(took)
        self.assertEqual(box_prep["out"][0].state, "prepared")  # handover goes on after publication
        with tenant_context(self.school):
            self.assertTrue(Examination.objects.get(pk=self.exam.pk).is_published)
