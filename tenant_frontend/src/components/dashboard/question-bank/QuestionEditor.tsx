"use client";

import { useRef, useState } from "react";
import axiosInstance from "@/lib/axios";
import { Check, ImagePlus, Plus, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Field,
  FormDialog,
  SELECT_CLASS,
} from "@/components/dashboard/question-bank/shared";
import { RichText } from "@/components/dashboard/question-bank/RichText";
import { inventoryErrorMessage } from "@/hooks/useInventory";
import {
  useChapters,
  useMyScope,
  useSaveQuestion,
} from "@/hooks/useQuestionBank";
import {
  CHOICE_TYPES,
  DIFFICULTY_LABELS,
  Difficulty,
  Question,
  QuestionOption,
  QuestionPart,
  QuestionType,
  TYPE_LABELS,
} from "@/types/QuestionBank";

const TEXTAREA_CLASS =
  "w-full rounded-xl border border-slate-200 dark:border-slate-800 bg-transparent px-3 py-2 text-sm min-h-[88px]";
const LETTERS = "abcdefgh";
const ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii"];

/** The symbol bar: [label, what it inserts, tooltip]. Plain symbols go in as text; templates are KaTeX formulas. */
const SYMBOLS: [string, string, string][] = [
  ["x²", "²", "Squared"],
  ["x³", "³", "Cubed"],
  ["x₂", "₂", "Subscript 2"],
  ["√", "√", "Square root sign"],
  ["π", "π", "Pi"],
  ["±", "±", "Plus or minus"],
  ["×", "×", "Times"],
  ["÷", "÷", "Divide"],
  ["≤", "≤", "Less than or equal to"],
  ["≥", "≥", "Greater than or equal to"],
  ["≠", "≠", "Not equal to"],
  ["°", "°", "Degrees"],
  ["Δ", "Δ", "Delta"],
  ["θ", "θ", "Theta"],
  ["→", "→", "Arrow"],
  ["a⁄b", "$\\frac{a}{b}$", "Fraction (edit a and b)"],
  ["xⁿ", "$x^{n}$", "Power (edit x and n)"],
  ["√x", "$\\sqrt{x}$", "Square root of an expression"],
  ["H₂O", "$\\ce{H2O}$", "Chemical formula or equation (edit inside)"],
];

/** Short names for the type tiles. */
const TYPE_SHORT: Record<QuestionType, string> = {
  mcq: "MCQ (one answer)",
  multi_select: "MCQ (several answers)",
  true_false: "True or false",
  short: "Short answer",
  long: "Long answer",
  case_based: "Case-based",
};

/** `question` undefined = closed, null = a new one, otherwise editing it. */
export function QuestionEditor({
  question,
  onClose,
}: {
  question: Question | null | undefined;
  onClose: () => void;
}) {
  return question === undefined ? null : (
    <EditorForm
      key={question?.id ?? "new"}
      question={question}
      onClose={onClose}
    />
  );
}

/** The same editor as a full page: the form on the left, how it prints on the right. */
export function QuestionEditorPage({
  question,
  onDone,
}: {
  question: Question | null;
  onDone: (saved: Question) => void;
}) {
  return (
    <EditorForm
      key={question?.id ?? "new"}
      question={question}
      onClose={() => undefined}
      onSaved={onDone}
      page
    />
  );
}

function defaultOptions(type: QuestionType): QuestionOption[] {
  if (type === "true_false")
    return [
      { text: "True", is_correct: true },
      { text: "False", is_correct: false },
    ];
  if (type === "mcq" || type === "multi_select")
    return [
      { text: "", is_correct: true },
      { text: "", is_correct: false },
      { text: "", is_correct: false },
      { text: "", is_correct: false },
    ];
  return [];
}

function EditorForm({
  question: initial,
  onClose,
  onSaved,
  page = false,
}: {
  question: Question | null;
  onClose: () => void;
  onSaved?: (saved: Question) => void;
  page?: boolean;
}) {
  const save = useSaveQuestion();
  // Starts as the question being edited; becomes the new draft once it is first saved (for example to add a picture).
  const [question, setQuestion] = useState<Question | null>(initial);
  const scope = useMyScope();
  const [subject, setSubject] = useState(initial?.subject ?? "");
  const [chapter, setChapter] = useState(initial?.chapter ?? "");
  const [topic, setTopic] = useState(initial?.topic ?? "");
  const [type, setType] = useState<QuestionType>(
    initial?.question_type ?? "mcq",
  );
  const [difficulty, setDifficulty] = useState<Difficulty>(
    initial?.difficulty ?? "medium",
  );
  const [marks, setMarks] = useState(
    initial ? String(Number(initial.marks)) : "1",
  );
  const [body, setBody] = useState(initial?.body ?? "");
  const [options, setOptions] = useState<QuestionOption[]>(
    initial?.options.length
      ? initial.options
      : defaultOptions(initial?.question_type ?? "mcq"),
  );
  const [answer, setAnswer] = useState(initial?.answer ?? "");
  const [explanation, setExplanation] = useState(initial?.explanation ?? "");
  const [scheme, setScheme] = useState(initial?.marking_scheme ?? "");
  const [outcome, setOutcome] = useState(initial?.learning_outcome ?? "");
  const [parts, setParts] = useState<QuestionPart[]>(initial?.parts ?? []);
  const [partsAttempt, setPartsAttempt] = useState(
    initial?.parts_to_attempt ? String(initial.parts_to_attempt) : "",
  );
  const [error, setError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const bodyRef = useRef<HTMLTextAreaElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  // The text field the symbol bar and "Insert picture" write into: the last one the teacher clicked (else the question).
  const target = useRef<{
    el: HTMLTextAreaElement | HTMLInputElement;
    apply: (value: string) => void;
  } | null>(null);
  const track =
    (apply: (value: string) => void) =>
    (e: React.FocusEvent<HTMLTextAreaElement | HTMLInputElement>) => {
      target.current = { el: e.currentTarget, apply };
    };
  const insert = (snippet: string) => {
    const t = target.current?.el.isConnected
      ? target.current
      : bodyRef.current
        ? { el: bodyRef.current, apply: setBody }
        : null;
    if (!t) return;
    const { el } = t;
    const start = el.selectionStart ?? el.value.length;
    const end = el.selectionEnd ?? start;
    t.apply(el.value.slice(0, start) + snippet + el.value.slice(end));
    requestAnimationFrame(() => {
      el.focus();
      el.setSelectionRange(start + snippet.length, start + snippet.length);
    });
  };
  const uploadPicture = async (file: File) => {
    setUploading(true);
    setError(null);
    try {
      // A picture belongs to a saved question: save the draft first if it is new.
      const owner = question ?? (await saveDraft());
      if (!owner) return;
      const form = new FormData();
      form.append("file", file);
      const res = await axiosInstance.post(
        `/question-bank/questions/${owner.id}/images/`,
        form,
        { headers: { "Content-Type": "multipart/form-data" } },
      );
      insert(`\n${res.data.token}\n`);
    } catch (e) {
      setError(inventoryErrorMessage(e, "Could not add the picture"));
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };
  const chapters = useChapters(subject);
  const topics =
    (chapters.data ?? []).find((c) => c.id === chapter)?.topics ?? [];
  const isChoice = CHOICE_TYPES.includes(type);
  const usesParts = type === "case_based" && parts.length > 0;
  const attempt = usesParts && partsAttempt ? Number(partsAttempt) : null;
  // A question with parts is worth what a student can score on them (the server works it out the same way).
  const partsTotal = attempt
    ? Number(parts[0]?.marks || 0) * attempt
    : parts.reduce((sum, p) => sum + (Number(p.marks) || 0), 0);
  const hasMore = !!(explanation || outcome || (isChoice && answer));
  const setPart = (index: number, patch: Partial<QuestionPart>) =>
    setParts((all) =>
      all.map((p, i) => (i === index ? { ...p, ...patch } : p)),
    );
  const newPart = (): QuestionPart => ({
    body: "",
    marks: "1",
    options: [],
    answer: "",
    marking_scheme: "",
  });

  const changeType = (next: QuestionType) => {
    setType(next);
    setOptions(defaultOptions(next));
    if (next !== "case_based") {
      setParts([]);
      setPartsAttempt("");
    }
  };
  const setOption = (index: number, patch: Partial<QuestionOption>) =>
    setOptions((current) =>
      current.map((o, i) => {
        if (i === index) return { ...o, ...patch };
        // A single-answer question has one correct option: marking one unmarks the rest.
        if (patch.is_correct && (type === "mcq" || type === "true_false"))
          return { ...o, is_correct: false };
        return o;
      }),
    );

  /** The content to save, or null (with the reason shown) when something is missing. */
  const fail = (message: string) => {
    setError(message);
    return null;
  };
  const buildInput = () => {
    if (!subject) return fail("Choose the subject.");
    if (!body.trim()) return fail("Write the question.");
    if (usesParts) {
      if (parts.length < 2)
        return fail("Give at least two parts, or remove the parts.");
      for (const [i, p] of parts.entries()) {
        const label = ROMAN[i];
        if (!p.body.trim()) return fail(`Part (${label}): write the question.`);
        if (!/^\d+(\.5|\.0)?$/.test(p.marks.trim()) || Number(p.marks) <= 0)
          return fail(
            `Part (${label}): marks must be more than 0, in steps of 0.5.`,
          );
        if (p.options.length && p.options.some((o) => !o.text.trim()))
          return fail(`Part (${label}): fill in every option.`);
        if (!p.options.length && !p.answer.trim())
          return fail(`Part (${label}): give the expected answer.`);
      }
      if (attempt !== null) {
        if (!(attempt >= 1 && attempt < parts.length))
          return fail(
            `Students answer between 1 and ${parts.length - 1} parts, or all of them.`,
          );
        if (new Set(parts.map((p) => Number(p.marks))).size > 1)
          return fail(
            "When students answer only some parts, every part must carry the same marks.",
          );
      }
    } else {
      if (!/^\d+(\.5|\.0)?$/.test(marks.trim()) || Number(marks) <= 0)
        return fail("Marks must be more than 0, in steps of 0.5.");
      if (isChoice && options.some((o) => !o.text.trim()))
        return fail("Fill in every option, or remove the empty ones.");
      if (isChoice && !options.some((o) => o.is_correct))
        return fail("Mark the correct option.");
      if (!isChoice && !answer.trim()) return fail("Give the expected answer.");
    }
    setError(null);
    return {
      ...(question ? {} : { subject }),
      chapter: chapter || null,
      topic: topic || null,
      question_type: type,
      difficulty,
      marks: usesParts ? String(partsTotal) : marks.trim(),
      body: body.trim(),
      parts: usesParts
        ? parts.map((p) => ({
            ...p,
            body: p.body.trim(),
            marks: p.marks.trim(),
            answer: p.answer.trim(),
            marking_scheme: p.marking_scheme.trim(),
            options: p.options.map((o) => ({ ...o, text: o.text.trim() })),
          }))
        : [],
      parts_to_attempt: usesParts ? attempt : null,
      options: isChoice
        ? options.map((o) => ({ ...o, text: o.text.trim() }))
        : [],
      answer: answer.trim(),
      explanation: explanation.trim(),
      marking_scheme: scheme.trim(),
      learning_outcome: outcome.trim(),
    };
  };
  /** Save as a draft (create it the first time). Returns the saved question, or null. */
  const saveDraft = async (): Promise<Question | null> => {
    const input = buildInput();
    if (!input) return null;
    try {
      const saved = await save.mutateAsync({ id: question?.id, input });
      setQuestion(saved);
      return saved;
    } catch (e) {
      setError(inventoryErrorMessage(e, "Could not save the question"));
      return null;
    }
  };
  const submit = async () => {
    const saved = await saveDraft();
    if (!saved) return;
    if (onSaved) onSaved(saved);
    else onClose();
  };

  const fields = (
    <>
      {/* Where it belongs */}
      <div className="grid gap-3 sm:grid-cols-3">
        <Field
          label="Subject"
          htmlFor="q-subject"
          hint={question ? "A question stays in its subject." : undefined}
        >
          <select
            id="q-subject"
            className={SELECT_CLASS}
            value={subject}
            disabled={!!question}
            onChange={(e) => {
              setSubject(e.target.value);
              setChapter("");
              setTopic("");
            }}
          >
            <option value="">Choose a subject</option>
            {question && (
              <option value={question.subject}>
                {question.subject_name} ({question.level_name})
              </option>
            )}
            {!question &&
              (scope.data?.can_write ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.level_name})
                </option>
              ))}
          </select>
        </Field>
        <Field label="Chapter (optional)" htmlFor="q-chapter">
          <select
            id="q-chapter"
            className={SELECT_CLASS}
            value={chapter}
            disabled={!subject}
            onChange={(e) => {
              setChapter(e.target.value);
              setTopic("");
            }}
          >
            <option value="">
              {subject ? "No chapter" : "Choose the subject first"}
            </option>
            {(chapters.data ?? []).map((c) => (
              <option key={c.id} value={c.id}>
                {c.order}. {c.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Topic (optional)" htmlFor="q-topic">
          <select
            id="q-topic"
            className={SELECT_CLASS}
            value={topic}
            disabled={!chapter}
            onChange={(e) => setTopic(e.target.value)}
          >
            <option value="">
              {chapter ? "No topic" : "Choose the chapter first"}
            </option>
            {topics.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
        </Field>
      </div>

      {/* Type */}
      <fieldset className="space-y-1.5">
        <legend className="text-sm font-medium">Type of question</legend>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {(Object.keys(TYPE_LABELS) as QuestionType[]).map((t) => (
            <button
              key={t}
              type="button"
              aria-pressed={type === t}
              title={TYPE_LABELS[t]}
              onClick={() => changeType(t)}
              className={`rounded-lg border-2 px-3 py-2 text-left text-sm font-semibold transition cursor-pointer ${
                type === t
                  ? "border-sky-500 bg-sky-50 text-sky-800 dark:bg-sky-950/50 dark:text-sky-200"
                  : "border-slate-200 text-slate-700 hover:border-slate-300 dark:border-slate-700 dark:text-slate-300"
              }`}
            >
              {TYPE_SHORT[t]}
            </button>
          ))}
        </div>
      </fieldset>

      {/* Difficulty and marks */}
      <div className="flex flex-wrap items-end gap-4">
        <div className="space-y-1.5">
          <span className="text-sm font-medium">Difficulty</span>
          <div
            className="inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-slate-700 dark:bg-slate-950"
            role="radiogroup"
            aria-label="Difficulty"
          >
            {(Object.keys(DIFFICULTY_LABELS) as Difficulty[]).map((d) => (
              <button
                key={d}
                type="button"
                role="radio"
                aria-checked={difficulty === d}
                onClick={() => setDifficulty(d)}
                className={`rounded-md px-3 py-1.5 text-sm font-semibold cursor-pointer ${
                  difficulty === d
                    ? "bg-white text-sky-700 shadow-sm dark:bg-slate-800 dark:text-sky-300"
                    : "text-slate-600 dark:text-slate-400"
                }`}
              >
                {DIFFICULTY_LABELS[d]}
              </button>
            ))}
          </div>
        </div>
        <Field
          label="Marks"
          htmlFor="q-marks"
          hint={usesParts ? "Worked out from the parts." : undefined}
        >
          <Input
            id="q-marks"
            inputMode="decimal"
            value={usesParts ? String(partsTotal) : marks}
            disabled={usesParts}
            onChange={(e) => setMarks(e.target.value)}
            className="w-24 text-center font-semibold"
          />
        </Field>
      </div>

      {/* Symbols, formulas and pictures, inserted where the cursor was */}
      <div className="space-y-1.5 rounded-xl border border-slate-200 bg-slate-50 p-2 dark:border-slate-800 dark:bg-slate-950">
        <div
          className="flex flex-wrap gap-1"
          role="toolbar"
          aria-label="Insert a symbol or formula"
        >
          {SYMBOLS.map(([label, snippet, title]) => (
            <button
              key={label}
              type="button"
              title={title}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => insert(snippet)}
              className="min-w-8 rounded-md border border-slate-200 bg-white px-2 py-1 text-sm font-medium text-slate-700 hover:border-sky-300 cursor-pointer dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
            >
              {label}
            </button>
          ))}
          <span
            className="mx-1 w-px self-stretch bg-slate-200 dark:bg-slate-700"
            aria-hidden
          />
          <input
            ref={fileRef}
            type="file"
            accept="image/png,image/jpeg"
            className="hidden"
            onChange={(e) =>
              e.target.files?.[0] && uploadPicture(e.target.files[0])
            }
          />
          <button
            type="button"
            disabled={uploading}
            title={
              question
                ? "PNG or JPEG, up to 2 MB"
                : "Saves the draft, then adds a PNG or JPEG picture (up to 2 MB)"
            }
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => fileRef.current?.click()}
            className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-sm font-medium text-slate-700 hover:border-sky-300 cursor-pointer disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
          >
            <ImagePlus className="h-4 w-4" />{" "}
            {uploading ? "Adding…" : "Insert picture"}
          </button>
        </div>
        <p className="text-[11px] text-slate-500">
          Inserts where you last clicked. Write formulas between dollar signs,
          for example <code>{"$\\frac{3}{4}$"}</code> or{" "}
          <code>{"$\\ce{H2SO4}$"}</code>; write <code>{"\\$"}</code> for a
          dollar sign.
          {!question && " Adding a picture saves the draft first."}
        </p>
      </div>

      <Field label="Question" htmlFor="q-body">
        <textarea
          id="q-body"
          className={`${TEXTAREA_CLASS} text-base`}
          maxLength={5000}
          value={body}
          placeholder={
            type === "true_false"
              ? "Write a statement that is either true or false."
              : "Write the question as students will read it."
          }
          ref={bodyRef}
          onFocus={track(setBody)}
          onChange={(e) => setBody(e.target.value)}
        />
      </Field>

      {isChoice && (
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">
            Options{" "}
            <span className="font-normal text-slate-500">
              (tap the tick next to the correct{" "}
              {type === "multi_select" ? "ones" : "one"})
            </span>
          </legend>
          {options.map((option, index) => (
            <div
              key={index}
              className={`flex items-center gap-2 rounded-lg border p-1.5 ${
                option.is_correct
                  ? "border-emerald-400 bg-emerald-50/60 dark:border-emerald-700 dark:bg-emerald-950/20"
                  : "border-slate-200 dark:border-slate-800"
              }`}
            >
              <span className="w-7 text-center text-sm font-bold text-slate-500">
                ({LETTERS[index]})
              </span>
              <Input
                aria-label={`Option ${LETTERS[index]}`}
                value={option.text}
                maxLength={500}
                disabled={type === "true_false"}
                placeholder={`Option ${LETTERS[index]}`}
                onFocus={track((v) => setOption(index, { text: v }))}
                onChange={(e) => setOption(index, { text: e.target.value })}
                className="border-0 bg-transparent shadow-none focus-visible:ring-1"
              />
              <button
                type="button"
                role={type === "multi_select" ? "checkbox" : "radio"}
                aria-checked={option.is_correct}
                aria-label={`Option ${LETTERS[index]} is correct`}
                onClick={() =>
                  setOption(index, {
                    is_correct:
                      type === "multi_select" ? !option.is_correct : true,
                  })
                }
                className={`flex h-8 shrink-0 items-center gap-1 rounded-md px-2 text-xs font-semibold cursor-pointer ${
                  option.is_correct
                    ? "bg-emerald-600 text-white"
                    : "border border-slate-200 text-slate-500 hover:border-emerald-400 dark:border-slate-700"
                }`}
              >
                <Check className="h-3.5 w-3.5" />
                {option.is_correct ? "Correct" : "Mark correct"}
              </button>
              {type !== "true_false" && options.length > 2 && (
                <button
                  type="button"
                  aria-label={`Remove option ${LETTERS[index]}`}
                  onClick={() =>
                    setOptions(options.filter((_, i) => i !== index))
                  }
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-slate-400 hover:text-red-600 cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
          ))}
          {type !== "true_false" && options.length < 8 && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="gap-1"
              onClick={() =>
                setOptions([...options, { text: "", is_correct: false }])
              }
            >
              <Plus className="h-3.5 w-3.5" /> Add option
            </Button>
          )}
        </fieldset>
      )}

      {type === "case_based" && (
        <fieldset className="space-y-3 rounded-xl border border-teal-200 bg-teal-50/40 p-3 dark:border-teal-900 dark:bg-teal-950/10">
          <legend className="px-1 text-sm font-medium">Parts (i), (ii)…</legend>
          {parts.length === 0 ? (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Split the question into parts, each with its own marks and
                answer. Leave it as one question if it has no parts.
              </p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="gap-1"
                onClick={() => setParts([newPart(), newPart()])}
              >
                <Plus className="h-3.5 w-3.5" /> Add parts
              </Button>
            </div>
          ) : (
            <>
              {parts.map((p, i) => (
                <div
                  key={i}
                  className="space-y-2 rounded-lg border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-950"
                >
                  <div className="flex items-start gap-2">
                    <span className="w-8 shrink-0 pt-2 text-sm font-bold text-slate-500">
                      ({ROMAN[i]})
                    </span>
                    <textarea
                      aria-label={`Part ${ROMAN[i]}`}
                      className={`${TEXTAREA_CLASS} min-h-15`}
                      maxLength={2000}
                      placeholder="The question for this part"
                      value={p.body}
                      onFocus={track((v) => setPart(i, { body: v }))}
                      onChange={(e) => setPart(i, { body: e.target.value })}
                    />
                    <div className="w-20 shrink-0 space-y-1">
                      <Input
                        aria-label={`Marks for part ${ROMAN[i]}`}
                        inputMode="decimal"
                        value={p.marks}
                        onChange={(e) => setPart(i, { marks: e.target.value })}
                        className="text-center font-semibold"
                      />
                      <p className="text-center text-[10px] text-slate-500">
                        marks
                      </p>
                    </div>
                    {parts.length > 2 && (
                      <button
                        type="button"
                        aria-label={`Remove part ${ROMAN[i]}`}
                        onClick={() =>
                          setParts(parts.filter((_, j) => j !== i))
                        }
                        className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-slate-400 hover:text-red-600 cursor-pointer"
                      >
                        <X className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                  <div className="pl-10">
                    <div
                      className="mb-2 inline-flex rounded-md border border-slate-200 p-0.5 text-xs dark:border-slate-700"
                      role="radiogroup"
                      aria-label={`Answer type of part ${ROMAN[i]}`}
                    >
                      {(
                        [
                          ["written", "Written answer"],
                          ["choice", "Multiple choice"],
                        ] as const
                      ).map(([key, label]) => {
                        const on =
                          key === "choice"
                            ? p.options.length > 0
                            : p.options.length === 0;
                        return (
                          <button
                            key={key}
                            type="button"
                            role="radio"
                            aria-checked={on}
                            onClick={() =>
                              setPart(i, {
                                options:
                                  key === "choice"
                                    ? p.options.length
                                      ? p.options
                                      : defaultOptions("mcq")
                                    : [],
                              })
                            }
                            className={`rounded px-2 py-1 font-semibold cursor-pointer ${on ? "bg-sky-600 text-white" : "text-slate-600 dark:text-slate-400"}`}
                          >
                            {label}
                          </button>
                        );
                      })}
                    </div>
                    {p.options.length > 0 ? (
                      <div className="space-y-1.5">
                        {p.options.map((o, j) => (
                          <div key={j} className="flex items-center gap-2">
                            <span className="w-6 text-xs font-bold text-slate-500">
                              ({LETTERS[j]})
                            </span>
                            <Input
                              aria-label={`Part ${ROMAN[i]} option ${LETTERS[j]}`}
                              value={o.text}
                              maxLength={500}
                              className="h-8"
                              onFocus={track((v) =>
                                setPart(i, {
                                  options: p.options.map((x, k) =>
                                    k === j ? { ...x, text: v } : x,
                                  ),
                                }),
                              )}
                              onChange={(e) =>
                                setPart(i, {
                                  options: p.options.map((x, k) =>
                                    k === j
                                      ? { ...x, text: e.target.value }
                                      : x,
                                  ),
                                })
                              }
                            />
                            <button
                              type="button"
                              role="radio"
                              aria-checked={o.is_correct}
                              aria-label={`Part ${ROMAN[i]} option ${LETTERS[j]} is correct`}
                              onClick={() =>
                                setPart(i, {
                                  options: p.options.map((x, k) => ({
                                    ...x,
                                    is_correct: k === j,
                                  })),
                                })
                              }
                              className={`flex h-8 shrink-0 items-center gap-1 rounded-md px-2 text-xs font-semibold cursor-pointer ${
                                o.is_correct
                                  ? "bg-emerald-600 text-white"
                                  : "border border-slate-200 text-slate-500 dark:border-slate-700"
                              }`}
                            >
                              <Check className="h-3.5 w-3.5" />
                              {o.is_correct ? "Correct" : "Mark"}
                            </button>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <div className="grid gap-2 sm:grid-cols-2">
                        <textarea
                          aria-label={`Expected answer for part ${ROMAN[i]}`}
                          className={`${TEXTAREA_CLASS} min-h-14`}
                          maxLength={2000}
                          placeholder="Expected answer"
                          value={p.answer}
                          onFocus={track((v) => setPart(i, { answer: v }))}
                          onChange={(e) =>
                            setPart(i, { answer: e.target.value })
                          }
                        />
                        <textarea
                          aria-label={`How to mark part ${ROMAN[i]}`}
                          className={`${TEXTAREA_CLASS} min-h-14`}
                          maxLength={2000}
                          placeholder="How to mark (optional)"
                          value={p.marking_scheme}
                          onFocus={track((v) =>
                            setPart(i, { marking_scheme: v }),
                          )}
                          onChange={(e) =>
                            setPart(i, { marking_scheme: e.target.value })
                          }
                        />
                      </div>
                    )}
                  </div>
                </div>
              ))}
              <div className="flex flex-wrap items-center justify-between gap-3">
                {parts.length < 8 && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="gap-1"
                    onClick={() => setParts([...parts, newPart()])}
                  >
                    <Plus className="h-3.5 w-3.5" /> Add part (
                    {ROMAN[parts.length]})
                  </Button>
                )}
                <label className="flex flex-wrap items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
                  Students answer
                  <select
                    aria-label="How many parts students answer"
                    className={`${SELECT_CLASS} w-auto`}
                    value={partsAttempt}
                    onChange={(e) => setPartsAttempt(e.target.value)}
                  >
                    <option value="">all parts</option>
                    {parts.slice(1).map((_, k) => (
                      <option key={k + 1} value={String(k + 1)}>
                        any {k + 1} of {parts.length}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setParts([]);
                    setPartsAttempt("");
                  }}
                  className="text-xs font-semibold text-slate-500 hover:text-red-600 cursor-pointer"
                >
                  Remove all parts
                </button>
              </div>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                The question is worth <b>{partsTotal}</b> marks
                {attempt ? ` (any ${attempt} parts)` : ""}.
              </p>
            </>
          )}
        </fieldset>
      )}

      {!isChoice && !usesParts && (
        <>
          <Field
            label="Expected answer"
            htmlFor="q-answer"
            hint="Shown only in the answer key."
          >
            <textarea
              id="q-answer"
              className={TEXTAREA_CLASS}
              maxLength={5000}
              value={answer}
              onFocus={track(setAnswer)}
              onChange={(e) => setAnswer(e.target.value)}
            />
          </Field>
          <Field
            label="How to mark (optional)"
            htmlFor="q-scheme"
            hint="For example: 1 mark for the formula, 1 for the working, 1 for the answer."
          >
            <textarea
              id="q-scheme"
              className={TEXTAREA_CLASS}
              maxLength={5000}
              value={scheme}
              onFocus={track(setScheme)}
              onChange={(e) => setScheme(e.target.value)}
            />
          </Field>
        </>
      )}

      <details
        className="rounded-xl border border-slate-200 p-3 dark:border-slate-800"
        open={hasMore}
      >
        <summary className="cursor-pointer text-sm font-semibold text-slate-700 dark:text-slate-300">
          More details (optional)
        </summary>
        <div className="mt-3 space-y-3">
          {isChoice && (
            <Field label="Answer note" htmlFor="q-answer">
              <textarea
                id="q-answer"
                className={TEXTAREA_CLASS}
                maxLength={5000}
                value={answer}
                onFocus={track(setAnswer)}
                onChange={(e) => setAnswer(e.target.value)}
              />
            </Field>
          )}
          <Field
            label="Explanation"
            htmlFor="q-expl"
            hint="Why the answer is right, for revision."
          >
            <textarea
              id="q-expl"
              className={TEXTAREA_CLASS}
              maxLength={5000}
              value={explanation}
              onFocus={track(setExplanation)}
              onChange={(e) => setExplanation(e.target.value)}
            />
          </Field>
          <Field label="Learning outcome" htmlFor="q-outcome">
            <Input
              id="q-outcome"
              maxLength={255}
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
              placeholder="e.g. Adds two-digit numbers"
            />
          </Field>
        </div>
      </details>
    </>
  );

  const preview = (
    <div className="space-y-1 rounded-xl border border-dashed border-slate-300 bg-white p-4 font-serif text-[15px] text-black dark:border-slate-700">
      <p className="mb-1 font-sans text-[11px] font-semibold uppercase tracking-wide text-slate-400">
        How it will print
      </p>
      <div className="flex gap-3">
        <span className="font-bold">1.</span>
        <RichText className="flex-1" text={body} />
        <span className="font-semibold">
          [{usesParts ? partsTotal : Number(marks) || "?"}]
        </span>
      </div>
      {isChoice && (
        <ol className="grid grid-cols-2 gap-x-6 gap-y-0.5 pl-7">
          {options.map((o, i) => (
            <li key={i}>
              ({LETTERS[i]}){" "}
              {o.text ? (
                <RichText text={o.text} />
              ) : (
                <span className="text-slate-300">…</span>
              )}
            </li>
          ))}
        </ol>
      )}
      {usesParts && (
        <div className="space-y-1 pl-7">
          {attempt && (
            <p className="text-sm italic">
              Answer any {attempt} of the following.
            </p>
          )}
          {parts.map((p, i) => (
            <div key={i}>
              <div className="flex gap-2">
                <span>({ROMAN[i]})</span>
                <span className="flex-1">
                  {p.body ? (
                    <RichText text={p.body} />
                  ) : (
                    <span className="text-slate-300">…</span>
                  )}
                </span>
                <span>[{Number(p.marks) || "?"}]</span>
              </div>
              {p.options.length > 0 && (
                <p className="pl-7 text-sm">
                  {p.options
                    .map((o, j) => `(${LETTERS[j]}) ${o.text || "…"}`)
                    .join("   ")}
                </p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );

  const title = question
    ? `Edit question (version ${question.version})`
    : "New question";

  if (page) {
    return (
      <div className="mx-auto max-w-7xl space-y-4 pb-24">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
            {title}
          </h1>
          <p className="text-sm text-slate-500">
            Saved as a draft. Submit it for review when it is ready; a reviewer
            for the subject approves it.
          </p>
        </div>
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.8fr)]">
          <div className="space-y-5 rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
            {fields}
          </div>
          <aside className="space-y-3 lg:sticky lg:top-4 lg:self-start">
            {body.trim() ? (
              preview
            ) : (
              <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-500 dark:border-slate-700">
                Start typing the question to see how it will print.
              </div>
            )}
          </aside>
        </div>
        <div className="sticky bottom-0 z-20 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white/95 px-4 py-3 shadow-lg backdrop-blur dark:border-slate-800 dark:bg-slate-950/95">
          <p
            role="alert"
            className={`text-sm ${error ? "text-rose-600" : "text-slate-500"}`}
          >
            {error ??
              (question
                ? `Draft saved · version ${question.version}`
                : "Not saved yet")}
          </p>
          <Button
            onClick={() => void submit()}
            disabled={save.isPending || uploading}
            className="min-w-36"
          >
            {save.isPending
              ? "Saving…"
              : question
                ? "Save changes"
                : "Save draft"}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <FormDialog
      open
      wide
      onOpenChange={(open) => !open && onClose()}
      title={title}
      description="Saved as a draft. Submit it for review when it is ready; a reviewer for the subject approves it."
      submitLabel={question ? "Save changes" : "Save draft"}
      pending={save.isPending}
      error={error}
      onSubmit={() => void submit()}
    >
      {fields}
      {body.trim() && preview}
    </FormDialog>
  );
}
