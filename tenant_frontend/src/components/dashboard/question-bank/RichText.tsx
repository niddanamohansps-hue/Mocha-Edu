"use client";

import { useEffect, useMemo, useState } from "react";
import katex from "katex";
import "katex/contrib/mhchem";
import "katex/dist/katex.min.css";
import { ImageOff } from "lucide-react";
import axiosInstance from "@/lib/axios";

/**
 * Question text with formulas and pictures.
 *
 * - `$...$` is an inline formula and `$$...$$` a formula on its own line (KaTeX, with `\ce{...}` for chemistry).
 *   Write `\$` for a dollar sign. KaTeX only draws: `trust` is off, so a formula can never run code or link anywhere.
 * - `[[img:<id>]]` is a picture uploaded to the question. It is fetched with the viewer's login; the server decides
 *   who may see it.
 */

const TOKEN = /(\[\[img:[0-9a-fA-F-]{36}\]\]|\$\$[\s\S]+?\$\$|(?<!\\)\$(?:\\\$|[^$\n])+?(?<!\\)\$)/g;

type Segment = { kind: "text"; value: string } | { kind: "math"; value: string; display: boolean } | { kind: "image"; id: string };

export function splitRichText(text: string): Segment[] {
    const out: Segment[] = [];
    let last = 0;
    for (const match of text.matchAll(TOKEN)) {
        const at = match.index ?? 0;
        if (at > last) out.push({ kind: "text", value: text.slice(last, at) });
        const token = match[0];
        if (token.startsWith("[[img:")) out.push({ kind: "image", id: token.slice(6, -2) });
        else if (token.startsWith("$$")) out.push({ kind: "math", value: token.slice(2, -2), display: true });
        else out.push({ kind: "math", value: token.slice(1, -1), display: false });
        last = at + token.length;
    }
    if (last < text.length) out.push({ kind: "text", value: text.slice(last) });
    return out;
}

function Formula({ tex, display }: { tex: string; display: boolean }) {
    const html = useMemo(() => {
        try {
            return katex.renderToString(tex, { displayMode: display, throwOnError: true, trust: false, strict: "ignore", maxExpand: 500 });
        } catch {
            return null;
        }
    }, [tex, display]);
    if (html === null) {
        return (
            <code className="rounded bg-rose-50 px-1 text-rose-700" title="This formula could not be read">
                {display ? `$$${tex}$$` : `$${tex}$`}
            </code>
        );
    }
    // KaTeX output with trust off: only its own markup, never the author's HTML.
    return display ? <span className="my-1 block overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} /> : <span dangerouslySetInnerHTML={{ __html: html }} />;
}

export function QuestionPicture({ id }: { id: string }) {
    const [state, setState] = useState<{ url: string | null; failed: boolean }>({ url: null, failed: false });
    useEffect(() => {
        let url: string | null = null;
        let cancelled = false;
        axiosInstance
            .get(`/question-bank/images/${id}/`, { responseType: "blob" })
            .then((res) => {
                url = URL.createObjectURL(res.data as Blob);
                if (!cancelled) setState({ url, failed: false });
            })
            .catch(() => !cancelled && setState({ url: null, failed: true }));
        return () => {
            cancelled = true;
            if (url) URL.revokeObjectURL(url);
        };
    }, [id]);
    if (state.failed) {
        return (
            <span className="my-1 inline-flex items-center gap-1 rounded border border-dashed border-slate-300 px-2 py-1 text-xs text-slate-500">
                <ImageOff className="h-3.5 w-3.5" /> Picture not available
            </span>
        );
    }
    if (!state.url) return <span className="my-1 inline-block h-24 w-40 animate-pulse rounded bg-slate-100" aria-label="Loading picture" />;
    // eslint-disable-next-line @next/next/no-img-element -- a private blob, not a static asset
    return <img src={state.url} alt="Picture for the question" className="my-1.5 block max-h-80 max-w-full rounded border border-slate-200 object-contain print:max-h-[9cm]" />;
}

/** Plain text keeps its line breaks; formulas and pictures are drawn in place. */
export function RichText({ text, className = "" }: { text: string; className?: string }) {
    const parts = useMemo(() => splitRichText(text ?? ""), [text]);
    return (
        <span className={`whitespace-pre-wrap ${className}`}>
            {parts.map((p, i) =>
                p.kind === "text" ? (
                    <span key={i}>{p.value.replace(/\\\$/g, "$")}</span>
                ) : p.kind === "math" ? (
                    <Formula key={i} tex={p.value} display={p.display} />
                ) : (
                    <QuestionPicture key={i} id={p.id} />
                )
            )}
        </span>
    );
}
