import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");
const students = read("src/app/dashboard/students/page.tsx");
const roleForm = read("src/components/dashboard/institution/RoleForm.tsx");

describe("remediation review fixes", () => {
    it("the student directory keeps ?page= unless a filter really changed", () => {
        assert.match(students, /const filterChanged = \["search", "status", "level", "section"\]\.some\(/);
        assert.match(students, /if \(!filterChanged\) return;\s*params\.delete\("page"\);/);
    });

    it("Portal Access Activation is shown only to those who may activate portals", () => {
        assert.match(students, /\(isOwner \|\| can\("activate_student_portal"\)\) && \(\s*<DropdownMenuItem\s*onClick=\{\(\) => router\.push\("\/dashboard\/portal-access\/students"\)\}/);
    });

    it("system roles are read-only in the role form (ROL-001)", () => {
        assert.doesNotMatch(roleForm, /you can modify their permissions/);
        assert.match(roleForm, /System roles are built in and cannot be changed\./);
        assert.equal((roleForm.match(/disabled=\{isSubmitting \|\| !!initialData\?\.is_system_role\}/g) ?? []).length, 2);
    });
});
