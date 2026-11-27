import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");

const types = read("src/types/Evaluation.ts");
const hook = read("src/hooks/useEvaluation.ts");
const cell = read("src/app/dashboard/examinations/evaluators/page.tsx");
const mine = read("src/app/dashboard/examinations/my-evaluation/page.tsx");
const marks = read("src/app/dashboard/examinations/marks/page.tsx");
const menu = read("src/components/dashboard/Sidebar/MenuItems.tsx");
const sidebar = read("src/components/dashboard/Sidebar/Sidebar.tsx");
const issues = read("src/components/examinations/EvaluationIssues.tsx");

function load(name, params) {
    const start = types.indexOf(`export function ${name}(`);
    const open = types.indexOf("): string | null {", start) + "): string | null {".length;
    const body = types.slice(open, types.indexOf("\n}\n", open));
    return new Function(...params, body);
}
const acknowledgedProblem = load("acknowledgedProblem", ["got", "issued"]);
const c = (ordinary, damaged = 0, malpractice = 0) => ({ ordinary, damaged, malpractice });

describe("Evaluation: count rules on screen", () => {
    it("each class may be at most what was issued; fewer is allowed", () => {
        assert.equal(acknowledgedProblem(c(3), c(3)), null);
        assert.equal(acknowledgedProblem(c(2), c(3)), null);
        assert.match(acknowledgedProblem(c(4), c(3)), /More ordinary scripts than were issued \(3\)/);
        assert.match(acknowledgedProblem(c(0, 1), c(3)), /More damaged/);
        assert.match(acknowledgedProblem(c(-1), c(3)), /whole numbers/);
        assert.match(acknowledgedProblem(c(Number.NaN), c(3)), /whole numbers/);
        assert.match(acknowledgedProblem(c(1.5), c(3)), /whole numbers/);
    });
});

describe("Evaluation: API use", () => {
    it("every write sends a request key and the version, and 409 reloads", () => {
        for (const url of ["exam-evaluations/assign/", "/issue/", "/cancel-issue/", "/acknowledge/"]) assert.ok(hook.includes(url), url);
        for (const page of [cell, mine]) assert.match(page, /request_key: key\.current/);
        assert.match(hook, /status === 409\) queryClient\.invalidateQueries/);
        assert.match(hook, /code === "confirm_warnings"/);
    });

    it("issuing confirms warnings only when there are some", () => {
        assert.match(cell, /confirm_warnings: warnings\.length > 0/);
        assert.match(cell, /Issue anyway/);
    });

    it("a shortfall needs a note before acknowledging", () => {
        assert.match(mine, /missing > 0 && !note\.trim\(\) \? "Explain what is missing\."/);
    });
});

describe("Evaluation: screens and navigation", () => {
    it("the Exam Cell can change the evaluator only before issuing and cancel only an unacknowledged issue", () => {
        assert.match(cell, /\(!ev \|\| ev\.state === "assigned"\) &&/);
        assert.match(cell, /ev\?\.state === "issued" &&[\s\S]*Cancel issue/);
        assert.match(cell, /Suggested: \{row\.suggested\.name\} \(subject teacher\)/);
    });

    it("supplementary issues: outstanding scripts, one open issue, and each issue acted on by id", () => {
        assert.match(cell, /Not yet issued to the evaluator: \{counts\(row\.outstanding\)\}/);
        assert.match(cell, /ev && ev\.state !== "issued" && pending > 0 &&/);
        assert.match(cell, /Issue \$\{pending\} more/);
        assert.match(cell, /Supplementary issue/);
        assert.match(cell, /issue: open\.id/);
        assert.match(mine, /issue: issue\.id/);
        assert.match(mine, /Count and acknowledge issue \{open\.number\}/);
        assert.match(mine, /not yet issued to you/);
        assert.match(types, /export function openIssue/);
    });

    it("issue history, cancellations, warning times and publication are shown", () => {
        assert.match(issues, /Cancelled by \{i\.cancelled_by\}/);
        assert.match(issues, /checked \$\{at\} on/);
        assert.match(cell, /<WarningLines warnings=\{ev\.assignment_warnings\} at="when assigned" \/>/);
        assert.match(cell, /Results published/);
        assert.match(cell, /evaluator_login_changed/);
        assert.match(mine, /<IssueList issues=\{ev\.issues\} mine \/>/);
    });

    it("the marks page shows the evaluator for information only", () => {
        assert.match(marks, /Answer scripts evaluated by/);
    });

    it("the menu shows Evaluators and My Evaluation from the status endpoint", () => {
        assert.match(menu, /label: "Evaluators", href: "\/dashboard\/examinations\/evaluators"/);
        assert.match(menu, /label: "My Evaluation", href: "\/dashboard\/examinations\/my-evaluation"/);
        assert.match(sidebar, /useEvaluationStatus\(evaluationAsked\)/);
        assert.match(sidebar, /assigned_to_me > 0/);
    });
});
