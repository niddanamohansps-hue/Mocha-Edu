import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");

const hook = read("src/hooks/useExamAllocation.ts");
const page = read("src/app/dashboard/examinations/allocation/page.tsx");

describe("Exam allocation: clear seating", () => {
    it("the hook posts to the sitting's clear-seating endpoint and reports what was removed", () => {
        assert.match(hook, /export const useClearSeating = \(\) =>/);
        assert.match(hook, /exam-sittings\/\$\{sitting\}\/clear-seating\//);
        assert.match(hook, /seats_removed/);
        assert.match(hook, /duties_removed/);
        assert.match(hook, /There was no seating to clear/);
    });

    it("success refreshes the allocation data through the shared mutation helper", () => {
        const body = hook.slice(hook.indexOf("export const useClearSeating"), hook.indexOf("export const useMoveSeat"));
        assert.match(body, /useAllocationMutation\(/);
        const helper = hook.slice(hook.indexOf("function useAllocationMutation"), hook.indexOf("export const useSittings"));
        assert.match(helper, /invalidateQueries\(\{ queryKey: \[KEY\] \}\)/);
    });

    it("the button is only offered to managers, and only when the sitting has seating", () => {
        const managerBlock = page.indexOf("{canManage && (", page.indexOf("function SittingDetail"));
        const button = page.indexOf(">\n                                Clear Seating");
        assert.ok(managerBlock > 0 && button > managerBlock, "Clear Seating sits inside the canManage block");
        assert.match(page, /\{plan\.rooms\.length > 0 && \(\s*<Button[\s\S]*?onClick=\{\(\) => setConfirmClear\(true\)\}/);
    });

    it("the button asks for confirmation; only confirming calls the endpoint", () => {
        assert.doesNotMatch(page, /onClick=\{\(\) => clearSeating\.mutate/);
        const dialog = page.slice(page.indexOf("<ConfirmationDialog"), page.indexOf("/>", page.indexOf("<ConfirmationDialog")));
        assert.match(dialog, /open=\{confirmClear\}/);
        assert.match(dialog, /variant="destructive"/);
        assert.match(dialog, /onConfirm=\{\(\) =>\s*clearSeating\.mutate\(sittingId/);
        assert.match(dialog, /isLoading=\{clearSeating\.isPending\}/);
    });
});
