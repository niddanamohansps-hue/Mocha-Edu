import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const hook = read("src/hooks/useEvaluation.ts");
const mine = read("src/app/dashboard/examinations/my-evaluation/page.tsx");
const cell = read("src/app/dashboard/examinations/evaluators/page.tsx");
const shortfalls = read("src/app/dashboard/examinations/shortfalls/page.tsx");
const marks = read("src/app/dashboard/examinations/marks/page.tsx");
const menu = read("src/components/dashboard/Sidebar/MenuItems.tsx");

describe("C3: returning scripts", () => {
    it("return, cancel and receive post to the evaluation with a request key and the version", () => {
        for (const url of ["/return/", "/cancel-return/", "/receive-return/"]) assert.ok(hook.includes(url), url);
        assert.match(mine, /request_key: key\.current, counts: got, note: note\.trim\(\)/);
        assert.match(cell, /return: ret\.id, version: ev\.version, request_key: key\.current/);
    });

    it("the evaluator returns only when nothing waits for acknowledgment, and fewer than held needs a note", () => {
        assert.match(mine, /\{!open && !ret && holds > 0 && !ev\.evaluator_login_changed && \(/);
        assert.match(mine, /fewer > 0 && !note\.trim\(\) \? "Explain the difference\."/);
    });

    it("the Exam Cell receives, never the evaluator, and a difference needs a note", () => {
        assert.match(cell, /openReturn\(ev\) && !ev\.you_are_evaluator/);
        assert.match(cell, /missing > 0 && !note\.trim\(\) \? "Explain the difference\."/);
    });
});

describe("C3: marks and shortfalls", () => {
    it("marks entry uses the paper's own student list and opens on a paper from My Evaluation", () => {
        assert.match(marks, /axiosInstance\.get\(`\/examinations\/schedules\/\$\{schedule\?\.id\}\/marks\/`\)/);
        assert.doesNotMatch(marks, /\/attendance\/sections\//);
        assert.match(marks, /useState\(params\.get\("schedule"\) \?\? ""\)/);
        assert.match(mine, /marks\?examination=\$\{m\.paper\.examination\}&schedule=\$\{m\.paper\.id\}/);
        assert.match(marks, /The answer scripts are still with the evaluator/);
    });

    it("shortfalls are listed by stage and resolved with an outcome and a note, only by those who may", () => {
        assert.match(hook, /\/script-shortfalls\/\$\{id\}\/resolve\//);
        assert.match(shortfalls, /disabled=\{resolve\.isPending \|\| !resolution \|\| !note\.trim\(\)\}/);
        assert.match(shortfalls, /canResolve && \(/);
        assert.match(menu, /label: "Script Shortfalls", href: "\/dashboard\/examinations\/shortfalls"/);
    });
});
