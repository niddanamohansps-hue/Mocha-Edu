import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
    REASON_MAX,
    actionBody,
    availableActions,
    cleanText,
    needsComment,
    progressSummary,
    readApprovalError,
    textIsValid,
} from "../src/lib/marksApproval.ts";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const reply = (status, data) => ({ response: { status, data } });
const paper = (over = {}) => ({
    state: "draft", needs_acknowledgment: false, submitted_by_user_id: null, hod_decided_by_user_id: null, ...over,
});

describe("Marks approval: which actions are offered", () => {
    it("a teacher can submit a draft or a returned paper, and nothing else", () => {
        const ctx = { role: "teacher", userId: "t1", isPublished: false };
        assert.deepEqual(availableActions(paper(), ctx), ["submit"]);
        assert.deepEqual(availableActions(paper({ state: "returned" }), ctx), ["submit"]);
        for (const state of ["submitted", "hod_approved", "controller_approved"]) {
            assert.deepEqual(availableActions(paper({ state }), ctx), [], state);
        }
    });
    it("a HOD approves or returns submitted marks, but never their own submission", () => {
        const ctx = { role: "hod", userId: "h1", isPublished: false };
        assert.deepEqual(availableActions(paper({ state: "submitted", submitted_by_user_id: "t1" }), ctx), ["hod-approve", "return"]);
        assert.deepEqual(availableActions(paper({ state: "submitted", submitted_by_user_id: "h1" }), ctx), []);
        assert.deepEqual(availableActions(paper({ state: "hod_approved", submitted_by_user_id: "t1" }), ctx), []);
    });
    it("the controller approves HOD-approved marks, except the person who approved them as HOD", () => {
        const ctx = { role: "controller", userId: "c1", isPublished: false };
        const p = paper({ state: "hod_approved", submitted_by_user_id: "t1", hod_decided_by_user_id: "h1" });
        assert.deepEqual(availableActions(p, ctx), ["controller-approve", "return"]);
        assert.deepEqual(availableActions({ ...p, hod_decided_by_user_id: "c1" }, ctx), ["return"]);
        assert.deepEqual(availableActions(paper({ state: "controller_approved", submitted_by_user_id: "t1" }), ctx), ["reopen"]);
    });
    it("after publication only the controller's acknowledgment is offered, and only when something was adjusted", () => {
        const pub = { role: "controller", userId: "c1", isPublished: true };
        assert.deepEqual(availableActions(paper({ state: "controller_approved", needs_acknowledgment: true }), pub), ["acknowledge"]);
        assert.deepEqual(availableActions(paper({ state: "controller_approved" }), pub), []);
        assert.deepEqual(availableActions(paper({ state: "controller_approved", needs_acknowledgment: true }),
                                         { ...pub, role: "hod" }), []);
        assert.deepEqual(availableActions(paper({ state: "returned" }), { ...pub, role: "teacher" }), []);
    });
});

describe("Marks approval: what is sent", () => {
    it("always sends the version the person saw", () => {
        assert.deepEqual(actionBody("hod-approve", 3), { expected_version: 3 });
    });
    it("a gap reason goes with submit, a comment with every other step, both trimmed", () => {
        assert.deepEqual(actionBody("submit", 1, "  Script lost  "), { expected_version: 1, gap_reason: "Script lost" });
        assert.deepEqual(actionBody("return", 2, "  Check Q4 "), { expected_version: 2, comment: "Check Q4" });
        assert.deepEqual(actionBody("return", 2, "   "), { expected_version: 2 });
    });
    it("returns and reopening need a comment; spaces alone are not one; long text is capped", () => {
        assert.equal(needsComment("return"), true);
        assert.equal(needsComment("reopen"), true);
        assert.equal(needsComment("hod-approve"), false);
        assert.equal(textIsValid(" \n\t "), false);
        assert.equal(textIsValid("ok"), true);
        assert.equal(cleanText("x".repeat(900)).length, REASON_MAX);
    });
});

describe("Marks approval: reading the server's answer", () => {
    it("stale versions and changed marks ask for a reload", () => {
        const stale = readApprovalError(reply(409, { code: "stale_version", error: "Reload", current_version: 4 }));
        assert.deepEqual([stale.kind, stale.currentVersion], ["stale", 4]);
        assert.equal(readApprovalError(reply(409, { code: "marks_changed", error: "x" })).kind, "stale");
    });
    it("missing marks without a reason come back with the gap list", () => {
        const f = readApprovalError(reply(400, { code: "gap_reason_required", error: "2 missing", missing: 2,
                                                gaps: [{ student: "a" }, { student: "b" }] }));
        assert.deepEqual([f.kind, f.missing, f.gaps.length], ["gaps", 2, 2]);
    });
    it("identity and scope refusals keep their stable codes", () => {
        for (const code of ["self_approval", "same_approver", "out_of_scope", "no_hod_assigned", "invalid_transition",
                            "exam_published", "approval_not_enabled", "comment_required"]) {
            const f = readApprovalError(reply(code === "no_hod_assigned" ? 409 : 403, { code, error: "msg" }));
            assert.deepEqual([f.kind, f.code], ["refused", code], code);
        }
    });
    it("network failures and server errors never show raw details", () => {
        assert.equal(readApprovalError({ message: "Network Error" }).kind, "network");
        const crash = readApprovalError(reply(500, "<html>Traceback</html>"));
        assert.equal(crash.kind, "other");
        assert.doesNotMatch(crash.message, /Traceback/);
    });
});

describe("Marks approval: progress and screens", () => {
    it("progress counts are listed in workflow order with zeros filled in", () => {
        const s = progressSummary({ submitted: 2, controller_approved: 1 });
        assert.deepEqual(s.map((x) => x.state), ["draft", "submitted", "hod_approved", "controller_approved", "returned"]);
        assert.deepEqual(s.map((x) => x.count), [0, 2, 0, 1, 0]);
    });
    it("the acknowledgment says plainly that the result is already visible", () => {
        const dialog = read("src/components/dashboard/examinations/PaperApprovalDialog.tsx");
        assert.match(dialog, /already\s+visible to students and parents/);
        assert.match(dialog, /does not approve, hold back or hide anything/);
    });
    it("tabs follow permissions, and the server stays the authority", () => {
        const page = read("src/app/dashboard/examinations/approvals/page.tsx");
        assert.match(page, /can\("review_marks"\) \|\| isOwner/);
        assert.match(page, /can\("approve_marks"\) \|\| isOwner/);
        assert.match(page, /the server checks permission and assignment on every request and action/);
    });
    it("from Progress a controller can reach Reopen on an approved paper", () => {
        const page = read("src/app/dashboard/examinations/approvals/page.tsx");
        assert.match(page, /const progressRole: QueueRole = can\("approve_marks"\) \|\| isOwner \? "controller" : can\("review_marks"\) \? "hod" : "teacher";/);
        assert.match(page, /onOpen=\{\(id\) => setOpen\(\{ id, role: progressRole \}\)\}/);
        // ...and that role is what offers Reopen on controller-approved marks.
        assert.deepEqual(availableActions({ state: "controller_approved", needs_acknowledgment: false, submitted_by_user_id: "t1",
                                            hod_decided_by_user_id: "h1" }, { role: "controller", userId: "c1", isPublished: false }), ["reopen"]);
    });
    it("turning approval off is offered to the owner only and always sends a reason", () => {
        const exams = read("src/app/dashboard/examinations/page.tsx");
        assert.match(exams, /disabled=\{updateSettings\.isPending \|\| \(!!examSettings\.data\.require_marks_approval && !isOwner\)\}/);
        assert.match(exams, /e\.target\.checked\s*\?\s*updateSettings\.mutate\(\{ require_marks_approval: true \}\)\s*:\s*setDisableReason\(""\)/);
        assert.match(exams, /disabled=\{!disableReason\.trim\(\) \|\| updateSettings\.isPending\}/);
        assert.match(exams, /\{ require_marks_approval: false, reason: disableReason\.trim\(\) \}/);
        assert.match(exams, /Only the school owner can turn marks approval off\./);
    });
    it("the setting and assignments live in Governance & Policies", () => {
        const exams = read("src/app/dashboard/examinations/page.tsx");
        assert.match(exams, /updateSettings\.mutate\(\{ require_marks_approval: true \}\)/);
        assert.match(exams, /examSettings\.data\.require_marks_approval && <ResponsibilitiesManager \/>/);
    });
});
