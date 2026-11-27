import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");

const types = read("src/types/Examinations.ts");
const hook = read("src/hooks/useExaminations.ts");
const page = read("src/app/dashboard/examinations/page.tsx");
const setting = page.slice(page.indexOf("function PaperGapSetting"));

describe("Examinations: minimum gap between papers of one section", () => {
    it("the settings type carries the switch, the minutes and the warnings", () => {
        assert.match(types, /min_paper_gap_enabled: boolean;/);
        assert.match(types, /min_paper_gap_minutes: number;/);
        assert.match(types, /paper_gap_warnings\?: PaperGapWarnings;/);
        assert.match(types, /export interface PaperGapWarnings \{/);
    });

    it("the settings mutation may send both gap fields", () => {
        assert.match(hook, /"min_paper_gap_enabled" \| "min_paper_gap_minutes"/);
    });

    it("the settings card offers the rule, sending only the field that changed", () => {
        assert.match(page, /<PaperGapSetting\s/);
        assert.match(setting, /onSave\(\{ min_paper_gap_enabled: e\.target\.checked \}/);
        assert.match(setting, /onSave\(\{ min_paper_gap_minutes: parsed \}/);
    });

    it("the minutes are limited to whole numbers from 5 to 240 before saving", () => {
        assert.match(setting, /Number\.isInteger\(parsed\) && parsed >= 5 && parsed <= 240/);
        assert.match(setting, /disabled=\{pending \|\| !valid \|\| parsed === minutes\}/);
        assert.match(setting, /min=\{5\}/);
        assert.match(setting, /max=\{240\}/);
    });

    it("existing papers that are too close are shown as warnings after saving", () => {
        assert.match(page, /onSuccess: \(saved\) => onWarnings\(saved\.paper_gap_warnings \?\? null\)/);
        assert.match(setting, /warnings && warnings\.count > 0/);
        assert.match(setting, /They are not changed/);
    });

    it("a refused paper shows the server's message, which the gap error uses under section", () => {
        // errorMessage() returns the first field message, so {"section": ["...at least 30 minutes apart."]} is shown.
        assert.match(hook, /if \(Array\.isArray\(value\) && value\.length\) return String\(value\[0\]\);/);
        const create = hook.slice(hook.indexOf("export const useCreateExamSchedule"), hook.indexOf("export const useDeleteExamSchedule"));
        assert.match(create, /toast\.error\(errorMessage\(error, "Failed to create schedule"\)\)/);
        assert.match(create, /toast\.error\(errorMessage\(error, "Failed to update schedule"\)\)/);
    });
});
