import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const page = read("src/app/dashboard/question-bank/import/page.tsx");
const bank = read("src/app/dashboard/question-bank/page.tsx");

describe("Question import from Excel", () => {
    it("checking sends no confirm, and import is offered only when no row has a problem", () => {
        assert.match(page, /if \(confirm\) form\.append\("confirm", "true"\);/);
        assert.match(page, /const canImport = !!result && result\.error_count === 0 && result\.ready > 0 && !imported;/);
        assert.match(page, /Nothing is imported while any row has a problem\./);
    });

    it("problem rows and skipped duplicates are listed by row", () => {
        assert.match(page, /Row \{e\.row\}/);
        assert.match(page, /duplicates will be skipped/);
    });

    it("the template downloads with the viewer's login, and the bank links to the import", () => {
        assert.match(page, /axiosInstance\.get\("\/question-bank\/import\/template\/", \{ responseType: "blob" \}\)/);
        assert.match(bank, /href="\/dashboard\/question-bank\/import"/);
    });
});
