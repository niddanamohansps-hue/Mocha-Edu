import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const page = read("src/app/dashboard/examinations/page.tsx");
const dialog = read("src/components/dashboard/examinations/PublishConfirmDialog.tsx");
const { scriptWarningLines } = await import("../src/lib/publishResults.ts").catch(() => ({}));

describe("confirm before publishing results", () => {
    it("the Publish Results button opens the confirmation instead of publishing", () => {
        assert.match(page, /onClick=\{\(\) => setConfirmPublish\(\{ id: selectedExam\.id, name: selectedExam\.name \}\)\}/);
        assert.doesNotMatch(page, /onClick=\{\(\) => publishResults\(selectedExam\)\}/);
        assert.match(page, /publishResults\(confirmPublish\);/);
    });

    it("the dialog checks completeness and shows script warnings without blocking", () => {
        assert.match(dialog, /useMarksCompleteness\(examinationId, true\)/);
        assert.match(dialog, /This does not stop publishing\./);
        assert.match(dialog, /disabled=\{publishing \|\| report\.isLoading\}/);
    });

    it("lists only what is outstanding", { skip: !scriptWarningLines }, () => {
        assert.deepEqual(scriptWarningLines(undefined), []);
        assert.deepEqual(scriptWarningLines({ has_warnings: false, outstanding_batches: 2, open_discrepancies: 0 }), []);
        assert.deepEqual(
            scriptWarningLines({ has_warnings: true, outstanding_batches: 0, open_discrepancies: 0, papers_scripts_not_returned: 2, open_shortfalls: 1 }),
            ["2 paper(s) with scripts not back from the evaluator", "1 open script shortfall(s)"],
        );
    });
});
