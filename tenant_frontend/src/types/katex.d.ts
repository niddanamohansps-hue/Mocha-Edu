// KaTeX 0.16.11 ships no TypeScript types. Only what the app uses is declared here.
declare module "katex" {
    export interface KatexOptions {
        displayMode?: boolean;
        throwOnError?: boolean;
        trust?: boolean;
        strict?: boolean | "ignore" | "warn" | "error";
        maxExpand?: number;
    }
    const katex: { renderToString(tex: string, options?: KatexOptions): string };
    export default katex;
}

declare module "katex/contrib/mhchem";
