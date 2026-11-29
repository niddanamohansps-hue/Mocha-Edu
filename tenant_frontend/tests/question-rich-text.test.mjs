import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");

const rich = read("src/components/dashboard/question-bank/RichText.tsx");
const editor = read("src/components/dashboard/question-bank/QuestionEditor.tsx");
const print = read("src/app/dashboard/question-bank/papers/[id]/print/page.tsx");
const pkg = JSON.parse(read("package.json"));

describe("Question text: formulas", () => {
    it("KaTeX is pinned and can never run code or follow links", () => {
        assert.equal(pkg.dependencies.katex, "0.16.11");
        assert.match(rich, /trust: false/);
        assert.match(rich, /import "katex\/contrib\/mhchem";/);
        assert.doesNotMatch(rich, /trust: true/);
    });

    it("a formula that cannot be read is shown as text, not an error page", () => {
        assert.match(rich, /throwOnError: true/);
        assert.match(rich, /This formula could not be read/);
    });

    it("the printed paper and answer key draw formulas and pictures", () => {
        assert.match(print, /<RichText className="flex-1" text=\{q\.body\} \/>/);
        assert.match(print, /<RichText text=\{option\} \/>/);
        assert.match(print, /<b>Answer:<\/b> <RichText text=\{answer\} \/>/);
    });
});

describe("Question text: pictures", () => {
    it("pictures are fetched with the viewer's login, never linked from public media", () => {
        assert.match(rich, /axiosInstance\s*\.get\(`\/question-bank\/images\/\$\{id\}\/`, \{ responseType: "blob" \}\)/);
        assert.match(rich, /URL\.revokeObjectURL\(url\)/);
        assert.doesNotMatch(rich, /\/media\//);
    });

    it("the editor uploads to the question and inserts its marker where the cursor was", () => {
        assert.match(editor, /`\/question-bank\/questions\/\$\{owner\.id\}\/images\/`/);
        assert.match(editor, /insert\(`\\n\$\{res\.data\.token\}\\n`\)/);
        assert.match(editor, /accept="image\/png,image\/jpeg"/);
    });

    it("a new question is saved as a draft before its first picture, and later saves update that draft", () => {
        assert.match(editor, /const owner = question \?\? \(await saveDraft\(\)\);/);
        assert.match(editor, /save\.mutateAsync\(\{ id: question\?\.id, input \}\)/);
        assert.match(editor, /setQuestion\(saved\);/);
    });
});

describe("Question bank: full-page editor and list", () => {
    const list = read("src/components/dashboard/question-bank/QuestionList.tsx");
    const hooks = read("src/hooks/useQuestionBank.ts");

    it("new and edit open full pages with the print preview beside the form", () => {
        assert.match(read("src/app/dashboard/question-bank/new/page.tsx"), /<QuestionEditorPage question=\{null\}/);
        assert.match(read("src/app/dashboard/question-bank/[id]/edit/page.tsx"), /Only a draft, or a question sent back for changes, can be edited\./);
        assert.match(editor, /lg:grid-cols-\[minmax\(0,1fr\)_minmax\(0,0\.8fr\)\]/);
    });

    it("status tabs show counts and the list can be compact", () => {
        assert.match(hooks, /export const useQuestionCounts = /);
        assert.match(list, /counts\[key \|\| "all"\]/);
        assert.match(list, /window\.localStorage\.setItem\("qb-list-compact"/);
    });
});
