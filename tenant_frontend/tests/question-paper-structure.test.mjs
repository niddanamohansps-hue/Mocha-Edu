import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");

const types = read("src/types/QuestionBank.ts");
const hooks = read("src/hooks/useQuestionBank.ts");
const builder = read("src/app/dashboard/question-bank/papers/[id]/page.tsx");
const print = read("src/app/dashboard/question-bank/papers/[id]/print/page.tsx");
const editor = read("src/components/dashboard/question-bank/QuestionEditor.tsx");

describe("Paper structure: OR questions", () => {
    it("a paper item knows its pair, and the picker asks for the same marks", () => {
        assert.match(types, /alternative_of: string \| null;/);
        assert.match(hooks, /marks\?: string \}\) =>/);
        assert.match(builder, /marks: alt \? String\(Number\(alt\.marks\)\) : ""/);
        assert.match(builder, /alternative_of: alt\.id/);
    });

    it("an OR choice is offered only once, and not in an any-N section; it counts once in the section marks", () => {
        assert.match(builder, /!isAlt && !alternatives\.has\(item\.id\) && !section\.attempt_count/);
        assert.match(builder, /const mains = section\.items\.filter\(\(i\) => !i\.alternative_of\);/);
    });

    it("the printed paper puts OR between the pair and explains the choice", () => {
        assert.match(print, /\{q\.alternative && \(/);
        assert.match(print, />OR<\/p>/);
        assert.match(print, /answer only one of the two/);
    });
});

describe("Paper structure: any N sections", () => {
    it("a section can say how many questions students answer", () => {
        assert.match(types, /attempt_count: number \| null;/);
        assert.match(hooks, /attempt_count\?: number \| null/);
        assert.match(builder, /input: \{ attempt_count: value \}/);
    });

    it("the printed section heading counts N questions' marks", () => {
        assert.match(print, /Answer any \$\{attempt\} of \$\{marks\.length\}/);
    });
});

describe("Paper structure: case-based parts", () => {
    it("parts are edited only on case-based questions and the marks come from the parts", () => {
        assert.match(editor, /const usesParts = type === "case_based" && parts\.length > 0;/);
        assert.match(editor, /marks: usesParts \? String\(partsTotal\) : marks\.trim\(\)/);
        assert.match(editor, /every part must carry the same marks/);
    });

    it("old frozen papers without parts still print", () => {
        assert.match(types, /parts\?: PrintedPart\[\];/);
        assert.match(print, /const parts = q\.parts \?\? \[\];/);
    });
});
