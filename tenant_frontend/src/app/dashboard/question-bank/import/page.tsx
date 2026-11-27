"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, CheckCircle2, Download, FileSpreadsheet, LoaderCircle, Upload } from "lucide-react";
import axiosInstance from "@/lib/axios";
import { Button } from "@/components/ui/button";
import { ErrorState } from "@/components/feedback/ErrorState";
import { usePermissions } from "@/providers/PermissionProvider";
import { inventoryErrorMessage } from "@/hooks/useInventory";

type Result = {
    ready: number;
    skipped: { row: number; reason: string }[];
    errors: { row: number; column: string; message: string }[];
    error_count: number;
    preview: { row: number; subject: string; chapter: string; type: string; difficulty: string; marks: string; question: string }[];
    saved: number;
};

function Step({ n, title, done, children }: { n: number; title: string; done?: boolean; children: React.ReactNode }) {
    return (
        <section className="space-y-3 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            <h2 className="flex items-center gap-2.5 font-semibold text-slate-900 dark:text-white">
                {done ? (
                    <CheckCircle2 className="h-6 w-6 text-emerald-600" />
                ) : (
                    <span className="flex h-6 w-6 items-center justify-center rounded-full bg-sky-600 text-xs font-bold text-white">{n}</span>
                )}
                {title}
            </h2>
            {children}
        </section>
    );
}

export default function ImportQuestionsPage() {
    const { can } = usePermissions();
    const router = useRouter();
    const queryClient = useQueryClient();
    const fileRef = useRef<HTMLInputElement>(null);
    const [file, setFile] = useState<File | null>(null);
    const [result, setResult] = useState<Result | null>(null);
    const [busy, setBusy] = useState<"template" | "check" | "import" | null>(null);
    const [error, setError] = useState<string | null>(null);

    if (!can("create_questions") && !can("manage_question_bank")) {
        return <ErrorState message="Only people who write questions can import them." />;
    }

    const downloadTemplate = async () => {
        setBusy("template");
        try {
            const res = await axiosInstance.get("/question-bank/import/template/", { responseType: "blob" });
            const url = URL.createObjectURL(res.data as Blob);
            const a = document.createElement("a");
            a.href = url;
            a.download = "edusekai-questions-template.xlsx";
            a.click();
            URL.revokeObjectURL(url);
        } catch (e) {
            setError(inventoryErrorMessage(e, "Could not download the template"));
        } finally {
            setBusy(null);
        }
    };

    const send = async (confirm: boolean) => {
        if (!file) return;
        setBusy(confirm ? "import" : "check");
        setError(null);
        try {
            const form = new FormData();
            form.append("file", file);
            if (confirm) form.append("confirm", "true");
            const res = await axiosInstance.post("/question-bank/import/", form, {
                headers: { "Content-Type": "multipart/form-data" },
                validateStatus: (s) => s < 500,
            });
            if (res.data?.file) {
                setResult(null);
                setError(Array.isArray(res.data.file) ? res.data.file[0] : String(res.data.file));
            } else {
                setResult(res.data as Result);
                if (confirm && res.status === 201) queryClient.invalidateQueries({ queryKey: ["question-bank"] });
            }
        } catch (e) {
            setError(inventoryErrorMessage(e, "Could not read the file"));
        } finally {
            setBusy(null);
        }
    };

    const imported = !!result && result.saved > 0;
    const canImport = !!result && result.error_count === 0 && result.ready > 0 && !imported;

    return (
        <div className="mx-auto max-w-4xl space-y-4 pb-12">
            <Link href="/dashboard/question-bank" className="inline-flex items-center gap-1 text-sm font-medium text-slate-500 hover:text-sky-700">
                <ArrowLeft className="h-4 w-4" /> Question bank
            </Link>
            <div>
                <h1 className="text-2xl font-bold text-slate-900 dark:text-white">Import questions from Excel</h1>
                <p className="text-sm text-slate-500">
                    Add many questions at once. They become your drafts; submit them for review when ready. Pictures, case-based parts and OR choices are
                    added in the app afterwards.
                </p>
            </div>

            <Step n={1} title="Download the template">
                <p className="text-sm text-slate-600 dark:text-slate-400">
                    One row per question. The second sheet, “How to fill”, explains every column. At most 500 questions per file.
                </p>
                <Button variant="outline" onClick={downloadTemplate} disabled={busy === "template"} className="gap-2">
                    <Download className="h-4 w-4" /> Download the template (.xlsx)
                </Button>
            </Step>

            <Step n={2} title="Upload the filled file and check it" done={!!result && result.error_count === 0}>
                <input
                    ref={fileRef}
                    type="file"
                    accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                    className="hidden"
                    onChange={(e) => {
                        setFile(e.target.files?.[0] ?? null);
                        setResult(null);
                        setError(null);
                    }}
                />
                <div className="flex flex-wrap items-center gap-3">
                    <Button variant="outline" onClick={() => fileRef.current?.click()} className="gap-2">
                        <FileSpreadsheet className="h-4 w-4" /> {file ? "Choose another file" : "Choose the file"}
                    </Button>
                    {file && <span className="text-sm text-slate-700 dark:text-slate-300">{file.name}</span>}
                    <Button onClick={() => send(false)} disabled={!file || busy !== null} className="gap-2">
                        {busy === "check" ? <LoaderCircle className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />} Check the file
                    </Button>
                </div>
                <p className="text-xs text-slate-500">Checking saves nothing.</p>
                {error && <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-300">{error}</p>}

                {result && (
                    <div className="space-y-3">
                        <div className="grid grid-cols-3 gap-2 text-center">
                            <div className="rounded-xl bg-emerald-50 p-3 dark:bg-emerald-950/30">
                                <p className="text-2xl font-bold text-emerald-700 dark:text-emerald-400">{result.ready}</p>
                                <p className="text-xs text-slate-600 dark:text-slate-400">ready</p>
                            </div>
                            <div className="rounded-xl bg-rose-50 p-3 dark:bg-rose-950/30">
                                <p className="text-2xl font-bold text-rose-700 dark:text-rose-400">{result.error_count}</p>
                                <p className="text-xs text-slate-600 dark:text-slate-400">rows with problems</p>
                            </div>
                            <div className="rounded-xl bg-amber-50 p-3 dark:bg-amber-950/30">
                                <p className="text-2xl font-bold text-amber-700 dark:text-amber-400">{result.skipped.length}</p>
                                <p className="text-xs text-slate-600 dark:text-slate-400">duplicates skipped</p>
                            </div>
                        </div>

                        {result.error_count > 0 && (
                            <div className="space-y-2 rounded-xl border border-rose-200 p-3 dark:border-rose-900">
                                <p className="flex items-center gap-1.5 text-sm font-semibold text-rose-700 dark:text-rose-300">
                                    <AlertTriangle className="h-4 w-4" /> Fix these rows in the file, then check it again. Nothing is imported while any row has a problem.
                                </p>
                                <ul className="max-h-72 space-y-1 overflow-y-auto text-sm">
                                    {result.errors.map((e, i) => (
                                        <li key={i} className="flex gap-2">
                                            <span className="w-16 shrink-0 font-semibold text-slate-700 dark:text-slate-300">Row {e.row}</span>
                                            <span className="text-slate-600 dark:text-slate-400">
                                                {e.column && <b className="mr-1">{e.column}:</b>}
                                                {e.message}
                                            </span>
                                        </li>
                                    ))}
                                </ul>
                            </div>
                        )}

                        {result.skipped.length > 0 && (
                            <details className="rounded-xl border border-amber-200 p-3 text-sm dark:border-amber-900">
                                <summary className="cursor-pointer font-semibold text-amber-800 dark:text-amber-300">
                                    {result.skipped.length} duplicates will be skipped
                                </summary>
                                <ul className="mt-2 space-y-1">
                                    {result.skipped.map((s) => (
                                        <li key={s.row}>
                                            <b>Row {s.row}:</b> {s.reason}
                                        </li>
                                    ))}
                                </ul>
                            </details>
                        )}

                        {result.preview.length > 0 && result.error_count === 0 && (
                            <div className="overflow-x-auto rounded-xl border border-slate-200 dark:border-slate-800">
                                <table className="w-full text-sm">
                                    <thead className="bg-slate-50 text-left text-xs text-slate-500 dark:bg-slate-950">
                                        <tr>
                                            <th className="px-3 py-2">Row</th>
                                            <th className="px-3 py-2">Question</th>
                                            <th className="px-3 py-2">Subject</th>
                                            <th className="px-3 py-2">Type</th>
                                            <th className="px-3 py-2 text-right">Marks</th>
                                        </tr>
                                    </thead>
                                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                                        {result.preview.map((p) => (
                                            <tr key={p.row}>
                                                <td className="px-3 py-2 text-slate-500">{p.row}</td>
                                                <td className="px-3 py-2 text-slate-900 dark:text-white">{p.question}</td>
                                                <td className="px-3 py-2 whitespace-nowrap text-slate-600 dark:text-slate-400">
                                                    {p.subject}
                                                    {p.chapter ? ` · ${p.chapter}` : ""}
                                                </td>
                                                <td className="px-3 py-2 whitespace-nowrap text-slate-600 dark:text-slate-400">{p.type}</td>
                                                <td className="px-3 py-2 text-right font-semibold">{p.marks}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                                {result.ready > result.preview.length && (
                                    <p className="px-3 py-2 text-xs text-slate-500">Showing the first {result.preview.length} of {result.ready}.</p>
                                )}
                            </div>
                        )}
                    </div>
                )}
            </Step>

            <Step n={3} title="Import" done={imported}>
                {imported ? (
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <p className="text-sm text-emerald-700 dark:text-emerald-400">
                            {result?.saved} questions imported as your drafts.
                        </p>
                        <Button onClick={() => router.push("/dashboard/question-bank")}>See them in the bank</Button>
                    </div>
                ) : (
                    <>
                        <p className="text-sm text-slate-600 dark:text-slate-400">
                            {canImport
                                ? `${result?.ready} questions will be added as your drafts, all together.`
                                : "Check the file first. Import is possible once no row has a problem."}
                        </p>
                        <Button onClick={() => send(true)} disabled={!canImport || busy !== null} className="gap-2">
                            {busy === "import" && <LoaderCircle className="h-4 w-4 animate-spin" />}
                            {canImport ? `Import ${result?.ready} questions` : "Import"}
                        </Button>
                    </>
                )}
            </Step>
        </div>
    );
}
