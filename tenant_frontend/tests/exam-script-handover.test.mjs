import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");

const types = read("src/types/ScriptHandover.ts");
const hook = read("src/hooks/useScriptHandover.ts");
const handoverPage = read("src/app/dashboard/examinations/script-handover/page.tsx");
const inbox = read("src/app/dashboard/examinations/script-inbox/page.tsx");
const duties = read("src/app/dashboard/examinations/duties/page.tsx");
const roomReport = read("src/app/dashboard/examinations/room-report/page.tsx");
const settingsPage = read("src/app/dashboard/examinations/page.tsx");
const examHooks = read("src/hooks/useExaminations.ts");
const menu = read("src/components/dashboard/Sidebar/MenuItems.tsx");
const sidebar = read("src/components/dashboard/Sidebar/Sidebar.tsx");

// The count checks exactly as the screens use them (their bodies are plain JavaScript).
function load(name, params) {
    const start = types.indexOf(`export function ${name}(`);
    const open = types.indexOf("): string | null {", start) + "): string | null {".length;
    const body = types.slice(open, types.indexOf("\n}\n", open));
    return new Function(...params, body);
}
const declaredProblem = load("declaredProblem", ["c", "expected"]);
const receivedProblem = load("receivedProblem", ["r", "d"]);
const c = (ordinary, damaged = 0, malpractice = 0) => ({ ordinary, damaged, malpractice });

describe("Script handover: count rules on screen", () => {
    it("declared classes together may not exceed the expected scripts", () => {
        assert.equal(declaredProblem(c(3), 3), null);
        assert.equal(declaredProblem(c(1, 1, 1), 3), null);
        assert.equal(declaredProblem(c(2), 3), null); // fewer is allowed, with an explanation
        assert.match(declaredProblem(c(2, 1, 1), 3), /4 scripts for 3 expected.*not extra ones/);
        assert.match(declaredProblem(c(-1), 3), /whole numbers/);
        assert.match(declaredProblem(c(Number.NaN), 3), /whole numbers/);
        assert.match(declaredProblem(c(1.5), 3), /whole numbers/);
    });

    it("received never exceeds what was sent, class by class", () => {
        assert.equal(receivedProblem(c(1, 1, 1), c(1, 1, 1)), null);
        assert.equal(receivedProblem(c(0, 1, 0), c(1, 1, 1)), null); // partial receipt is allowed
        assert.match(receivedProblem(c(2, 0, 1), c(1, 1, 1)), /More ordinary scripts than were sent \(1\)/);
        assert.match(receivedProblem(c(1, 0, 2), c(1, 1, 1)), /More malpractice-seized scripts/);
        assert.match(receivedProblem(c(-1, 0, 0), c(1, 1, 1)), /whole numbers/);
    });
});

describe("Script handover: requests", () => {
    it("every write carries a version and a request key, reused while one action is retried", () => {
        assert.match(hook, /export const newRequestKey/);
        for (const call of ["exam-script-batches/room/", "exam-script-batches/${id}/send/", "exam-script-transfers/${transfer}/receive/",
            "exam-script-transfers/${transfer}/refuse/", "exam-script-transfers/${transfer}/cancel/"]) {
            assert.ok(hook.includes(call), call);
        }
        assert.match(hook, /version: number; request_key: string/);
        assert.match(handoverPage, /request_key: keys\.current\.send/);
        assert.match(handoverPage, /onSuccess: \(\) => \{ keys\.current\.send = newRequestKey\(\);/);
        assert.match(inbox, /request_key: key\.current/);
    });

    it("a conflict (409) reloads the batch before the error is shown", () => {
        assert.match(hook, /if \(status === 409\) queryClient\.invalidateQueries\(\{ queryKey: \[KEY\] \}\);/);
    });
});

describe("Script handover: invigilator screen", () => {
    it("shows expected counts and asks for ordinary, damaged and seized scripts separately", () => {
        assert.match(handoverPage, /\{l\.expected\} expected/);
        assert.match(handoverPage, /\(\["ordinary", "damaged", "malpractice"\] as const\)/);
        assert.match(handoverPage, /Seized for malpractice/);
    });

    it("needs a reason for a shortfall and explains why sending is not possible yet", () => {
        assert.match(handoverPage, /Say why fewer scripts are handed over than expected\./);
        assert.match(handoverPage, /Save the counts first\./);
        assert.match(handoverPage, /Save your changes before sending\./);
        assert.match(handoverPage, /disabled=\{send\.isPending \|\| !!sendWhy\}/);
    });

    it("confirms before sending, shows who sent it and when, and lets only the sender or a manager cancel", () => {
        assert.match(handoverPage, /<ConfirmationDialog[\s\S]*title="Send these scripts to the Exam Cell\?"/);
        assert.match(handoverPage, /Sent by \{batch\.open_transfer\.sent_by\} at/);
        assert.match(handoverPage, /\(batch\.you_sent_it \|\| status\?\.can_manage\)/);
        assert.match(handoverPage, /disabled=\{cancel\.isPending \|\| !reason\.trim\(\)/);
    });

    it("names every state", () => {
        for (const state of ["prepared", "sent", "refused", "received", "partially_received"]) {
            assert.match(types, new RegExp(`${state}: "`), state);
        }
    });
});

describe("Script handover: Exam Cell inbox", () => {
    it("lists what is waiting, never lets the sender receive, and needs a reason to refuse", () => {
        assert.match(inbox, /useScriptBatches\(\{ state: "sent" \}/);
        assert.match(inbox, /disabled=\{!!b\.you_sent_it\} onClick=\{\(\) => setReceiving\(b\)\}/);
        assert.match(inbox, /You sent this batch, so someone else must receive it\./);
        assert.match(inbox, /disabled=\{refuse\.isPending \|\| !reason\.trim\(\)/);
    });

    it("shows differences and requires an explanation for a partial receipt", () => {
        assert.match(inbox, /script\(s\) fewer than sent\. They will be recorded as missing\./);
        assert.match(inbox, /missing > 0 && !note\.trim\(\) \? "Explain what is missing\."/);
        assert.match(inbox, /"Receive in part"/);
    });

    it("summarises the C1 states", () => {
        for (const label of ["Prepared", "In transit", "Received", "Partially received", "Open discrepancies"]) {
            assert.ok(inbox.includes(`["${label}",`), label);
        }
    });
});

describe("Script handover: the rest of the examination screens", () => {
    it("the duty table offers handover only while the feature is on", () => {
        assert.match(duties, /const handover = useHandoverStatus\(attendance\)\.data\?\.enabled \?\? false;/);
        assert.match(duties, /\{handover && \(/);
        assert.match(duties, /script-handover\?sitting=\$\{row\.sitting\}&room=\$\{row\.room_id\}/);
    });

    it("a room report is frozen once its scripts are sent, and says why", () => {
        assert.match(roomReport, /const frozen = !!data\.frozen_by_handover;/);
        assert.match(roomReport, /this report is frozen and can no longer be changed/);
        assert.match(roomReport, /disabled=\{frozen \|\| submit\.isPending/);
    });

    it("the setting is a school switch, and publishing warns but is not blocked", () => {
        assert.match(settingsPage, /updateSettings\.mutate\(\{ script_handover_enabled: e\.target\.checked \}\)/);
        assert.match(examHooks, /"script_handover_enabled">/);
        assert.match(examHooks, /if \(scripts\?\.has_warnings\) \{\s*toast\.warning\(/);
    });

    it("the inbox is in the menu only for handover staff while the feature is on or has history", () => {
        assert.match(menu, /if \(options\.scriptHandover && \(can\("receive_exam_scripts"\)/);
        assert.match(sidebar, /handover\.enabled \|\| handover\.has_history/);
        assert.match(inbox, /!status\.data\.enabled && !status\.data\.has_history/);
    });
});
