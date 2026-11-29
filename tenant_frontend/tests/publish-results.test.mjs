import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

import {
    cleanReason,
    groupByPaper,
    publishBody,
    readPublishError,
    reasonIsValid,
    summarise,
} from "../src/lib/publishResults.ts";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const dialog = read("src/components/dashboard/examinations/IncompleteMarksDialog.tsx");
const page = read("src/app/dashboard/examinations/page.tsx");
const hook = read("src/hooks/useExaminations.ts");

// The exact body the server sends (examinations.services.IncompleteMarks through DRF): "missing" arrives as a string.
const incompleteReply = {
    response: {
        status: 400,
        data: {
            non_field_errors: ["3 mark(s) are still missing. Enter them, or mark the student absent, medical or exempt, before publishing."],
            code: "incomplete_marks",
            missing: "3",
            gaps: [
                { schedule: "s1", subject: "Science", section: "A", student: "u1", student_name: "Diya Nair", reason: "no mark entered" },
                { schedule: "s1", subject: "Science", section: "A", student: "u2", student_name: "Kabir Das", reason: "no mark entered" },
                { schedule: "s2", subject: "Maths", section: "A", student: "u1", student_name: "Diya Nair", reason: "marks not filled in" },
            ],
        },
    },
};
const reply = (status, data) => ({ response: { status, data } });

describe("Publishing results: 1. normal publishing", () => {
    it("sends no body at all when there is no exception reason", () => {
        assert.deepEqual(publishBody(), {});
        assert.deepEqual(publishBody(undefined), {});
    });
    it("the Publish Results button still goes through the same publish call, with the existing visibility rule", () => {
        // The button asks first (PublishConfirmDialog); confirming publishes the same examination.
        assert.match(page, /onClick=\{\(\) => setConfirmPublish\(\{ id: selectedExam\.id, name: selectedExam\.name \}\)\}/);
        assert.match(page, /publishResults\(confirmPublish\);/);
        assert.match(page, /canPublish && !selectedExam\.is_published && \(!twoPerson \|\| \(selectedExam\.publication_requested_by_user_id && selectedExam\.publication_requested_by_user_id !== me\?\.id\)\)/);
    });
});

describe("Publishing results: 2. missing marks open the dialog", () => {
    it("reads the server's incomplete-marks reply, including the string count", () => {
        const f = readPublishError(incompleteReply);
        assert.equal(f.kind, "incomplete");
        assert.equal(f.missing, 3);
        assert.equal(f.gaps.length, 3);
    });
    it("counts affected students and papers, and groups names by paper", () => {
        const { gaps } = readPublishError(incompleteReply);
        assert.deepEqual(summarise(gaps), { students: 2, papers: 2 });
        const groups = groupByPaper(gaps);
        assert.equal(groups[0].label, "Science · Section A");
        assert.deepEqual(groups[0].names, ["Diya Nair", "Kabir Das"]);
    });
    it("keeps long lists short: five names per paper, then a count", () => {
        const many = Array.from({ length: 8 }, (_, i) => ({ schedule: "s", subject: "Art", section: "", student: `u${i}`, student_name: `S${i}`, reason: "" }));
        const [g] = groupByPaper(many);
        assert.equal(g.names.length, 5);
        assert.equal(g.more, 3);
    });
    it("the page opens the dialog on that reply and the hook does not also toast it", () => {
        assert.match(page, /failure\.kind === "incomplete"[\s\S]{0,80}setIncomplete\(/);
        assert.match(hook, /if \(failure\.kind !== "incomplete"\) toast\.error/);
    });
    it("the dialog loads the full list from the read-only completeness endpoint", () => {
        assert.match(hook, /marks-completeness\//);
        assert.match(dialog, /useMarksCompleteness\(examinationId, true\)/);
    });
});

describe("Publishing results: 3. only users who may publish see the exception", () => {
    it("the reason field and the override buttons render only when canOverride", () => {
        assert.match(dialog, /\{canOverride \? \(/);
        assert.match(dialog, /\{canOverride && !confirming && \(/);
        assert.match(dialog, /\{canOverride && confirming && \(/);
        assert.match(dialog, /Only someone allowed to publish results can publish with marks missing\./);
    });
    it("canOverride is the same rule as the Publish button (owner or publish_results)", () => {
        assert.match(page, /const canPublish = isOwner \|\| can\("publish_results"\);/);
        assert.match(page, /canOverride=\{canPublish\}/);
    });
});

describe("Publishing results: 4–6. the reason", () => {
    it("4. rejects an empty reason and never sends it", () => {
        assert.equal(reasonIsValid(""), false);
        assert.deepEqual(publishBody(""), {});
    });
    it("5. rejects a reason of only spaces, tabs or new lines", () => {
        assert.equal(reasonIsValid("   \t\n  "), false);
        assert.deepEqual(publishBody("   "), {});
    });
    it("6. sends a valid reason trimmed, in the field the server reads", () => {
        assert.equal(reasonIsValid("  Answer script lost  "), true);
        assert.deepEqual(publishBody("  Answer script lost  "), { incomplete_reason: "Answer script lost" });
        assert.equal(cleanReason("x".repeat(900)).length, 500);
    });
    it("both confirm buttons are disabled until the reason is valid", () => {
        assert.match(dialog, /disabled=\{!valid \|\| publishing\} onClick=\{\(\) => setConfirming\(true\)\}/);
        assert.match(dialog, /disabled=\{!valid \|\| publishing\}\s+aria-busy/);
        assert.match(dialog, /if \(!valid \|\| publishing\) return;/);
    });
    it("asks for explicit confirmation before sending, and editing the reason cancels it", () => {
        assert.match(dialog, /Yes, publish with this reason/);
        assert.match(dialog, /setReason\(e\.target\.value\);\s+setConfirming\(false\);/);
        assert.match(dialog, /recorded in the\s+audit log/);
    });
    it("the hook posts the reason only through publishBody", () => {
        assert.match(hook, /publish\/`, publishBody\(incompleteReason\)\)/);
    });
});

describe("Publishing results: 7–8. server refusals", () => {
    it("7. a permission refusal is shown, not treated as missing marks", () => {
        const f = readPublishError(reply(403, { detail: "You do not have permission to perform this action." }));
        assert.equal(f.kind, "forbidden");
    });
    it("an expired session asks to sign in again", () => {
        assert.equal(readPublishError(reply(401, { detail: "x" })).kind, "signed_out");
    });
    it("8. the two-person rule is read as its own refusal", () => {
        assert.equal(readPublishError(reply(400, { error: "You asked for these results to be published, so someone else must publish them." })).kind, "two_person");
        assert.equal(readPublishError(reply(400, { error: "Ask for publication first; a different person then publishes the results." })).kind, "two_person");
    });
    it("8. the exception goes through the same publish call, so the server applies the two-person rule to it too", () => {
        assert.match(page, /onPublishAnyway=\{\(reason\) => publishResults\(\{ id: incomplete\.examId, name: incomplete\.examName \}, reason\)\}/);
    });
    it("a second publisher, a network failure and a server error each get a plain message", () => {
        assert.equal(readPublishError(reply(400, { non_field_errors: ["These results were just published by someone else."] })).kind, "already_published");
        assert.equal(readPublishError({ message: "Network Error" }).kind, "network");
        const crash = readPublishError(reply(500, "<html>Traceback… duplicate key value violates unique constraint</html>"));
        assert.equal(crash.kind, "other");
        assert.doesNotMatch(crash.message, /duplicate key|Traceback/);
    });
    it("never retries with an override on its own: a failed override closes the dialog", () => {
        assert.match(page, /else if \(incompleteReason\) \{[\s\S]{0,160}setIncomplete\(null\);/);
        assert.doesNotMatch(page, /incompleteReason: ["'`]/);
    });
});

describe("Publishing results: 9. no double submission", () => {
    it("ignores a click while a publish is running", () => {
        assert.match(page, /const publishResults = [\s\S]{0,120}if \(isPublishing\) return;/);
        assert.match(dialog, /disabled=\{!valid \|\| publishing\}/);
    });
    it("the dialog cannot be closed while publishing", () => {
        assert.match(dialog, /onOpenChange=\{\(open\) => !open && !publishing && onClose\(\)\}/);
        assert.match(dialog, /onClick=\{onClose\} disabled=\{publishing\}/);
    });
});

describe("Publishing results: 10. keyboard and cancelling", () => {
    it("uses the shared Radix dialog (focus trap, Esc to close, focus returned)", () => {
        assert.match(dialog, /from "@\/components\/ui\/dialog"/);
        assert.match(dialog, /<Dialog open onOpenChange=/);
    });
    it("has a heading, a labelled required reason with help text, and a Cancel button", () => {
        assert.match(dialog, /title="Marks are missing"/);
        assert.match(dialog, /<Label htmlFor=\{reasonId\}>/);
        assert.match(dialog, /id=\{reasonId\}\s+aria-describedby=\{helpId\}\s+aria-required="true"/);
        assert.match(dialog, />\s+Cancel\s+<\/Button>/);
    });
    it("the final question is announced to screen readers", () => {
        assert.match(dialog, /role="alert"/);
    });
});
