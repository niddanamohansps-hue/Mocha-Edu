import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(import.meta.dirname, "..");
const read = (p) => fs.readFileSync(path.join(root, p), "utf8");

const types = read("src/types/ExamAllocation.ts");
const hook = read("src/hooks/useExamAllocation.ts");
const page = read("src/app/dashboard/examinations/hall-attendance/page.tsx");
const report = read("src/app/dashboard/examinations/room-report/page.tsx");
const overview = read("src/app/dashboard/examinations/room-reports/page.tsx");

// The page's own arrival check, run as written (its body has no TypeScript in it).
const start = page.indexOf("function arrivalProblem(");
const bodyStart = page.indexOf("{", page.indexOf(")", page.indexOf("end: string", start)));
const body = page.slice(bodyStart + 1, page.indexOf("\n}\n", bodyStart));
const time = (t) => t.slice(0, 5);
const arrivalProblem = new Function("choice", "start", "end", "time", body);
const check = (status, arrival) => arrivalProblem({ status, arrival }, "09:00:00", "12:00:00", time);

describe("Exam hall: late attendance", () => {
    it("the types carry late, the arrival time and the late counts", () => {
        assert.match(types, /export type HallStatus = "" \| "present" \| "absent" \| "late";/);
        assert.match(types, /arrival_time: string \| null;/);
        assert.match(types, /arrival_time\?: string;/);
        assert.equal((types.match(/^    late: number;$/gm) || []).length, 3); // save result, room report, overview row
    });

    it("the save sends the arrival time, and only for late", () => {
        assert.match(hook, /records: HallRecord\[\]/);
        assert.match(page, /c\.status === "late" \? \{ student, status: "late", arrival_time: c\.arrival \} : \{ student, status: c\.status \}/);
        assert.match(hook, /\$\{result\.late\} late/);
    });

    it("late needs an arrival time within the sitting, both ends included", () => {
        assert.equal(check("present", ""), null);
        assert.equal(check("absent", ""), null);
        assert.match(check("late", ""), /Enter the time this student arrived/);
        assert.equal(check("late", "09:00"), null);
        assert.equal(check("late", "12:00"), null);
        assert.equal(check("late", "10:15"), null);
        assert.match(check("late", "08:59"), /between 09:00 and 12:00/);
        assert.match(check("late", "12:01"), /between 09:00 and 12:00/);
    });

    it("a student with a problem blocks saving and shows why", () => {
        assert.match(page, /disabled=\{save\.isPending \|\| Object\.keys\(choices\)\.length === 0 \|\| problems > 0\}/);
        assert.match(page, /\{problem && <p /);
    });

    it("offers a Late button and an arrival time input only while late", () => {
        assert.match(page, /onClick=\{\(\) => set\(row, "late"\)\}>Late<\/Button>/);
        assert.match(page, /\{status === "late" && \(\s*<Input\s+type="time"/);
        assert.match(page, /min=\{time\(data\.sitting\.start_time\)\}/);
        assert.match(page, /max=\{time\(data\.sitting\.end_time\)\}/);
    });

    it("moving away from late clears the arrival time", () => {
        assert.match(page, /arrival: status === "late" \? arrivalOf\(row\) : ""/);
    });

    it("the counts show late students", () => {
        assert.match(page, /\{absent\} absent, \{late\} late/);
        assert.match(report, /data\.late \? ` \(\$\{data\.late\} arrived late and are counted as present\)` : ""/);
        assert.match(overview, /\{r\.seated\} seated, \{r\.absent\} absent, \{r\.late\} late/);
    });
});
