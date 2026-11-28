import { describe, it } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const GLOBALS_CSS_PATH = path.resolve(process.cwd(), "src/app/globals.css");
const DASHBOARD_LAYOUT_PATH = path.resolve(process.cwd(), "src/app/dashboard/layout.tsx");
const BUTTON_PATH = path.resolve(process.cwd(), "src/components/ui/button.tsx");
const INPUT_PATH = path.resolve(process.cwd(), "src/components/ui/input.tsx");
const SELECT_PATH = path.resolve(process.cwd(), "src/components/ui/select.tsx");
const TEXTAREA_PATH = path.resolve(process.cwd(), "src/components/ui/textarea.tsx");
const CHECKBOX_PATH = path.resolve(process.cwd(), "src/components/ui/checkbox.tsx");
const RADIO_GROUP_PATH = path.resolve(process.cwd(), "src/components/ui/radio-group.tsx");
const SWITCH_PATH = path.resolve(process.cwd(), "src/components/ui/switch.tsx");
const SIDEBAR_ITEM_PATH = path.resolve(process.cwd(), "src/components/dashboard/Sidebar/SidebarItem.tsx");

// Mathematical WCAG Relative Luminance & Contrast Formula
function sRGBtoLin(c255) {
    const c = c255 / 255;
    return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4);
}
function getLuminance(hex) {
    const r = parseInt(hex.slice(1, 3), 16);
    const g = parseInt(hex.slice(3, 5), 16);
    const b = parseInt(hex.slice(5, 7), 16);
    return 0.2126 * sRGBtoLin(r) + 0.7152 * sRGBtoLin(g) + 0.0722 * sRGBtoLin(b);
}
function getContrastRatio(hex1, hex2) {
    const l1 = getLuminance(hex1);
    const l2 = getLuminance(hex2);
    return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

describe("WCAG 2.1 Critical Accessibility Remediation Tests", () => {

    describe("ISSUE 01: Focus Indicator Contrast (WCAG 2.1 SC 1.4.11 >= 3:1)", () => {
        const buttonContent = fs.readFileSync(BUTTON_PATH, "utf8");
        const inputContent = fs.readFileSync(INPUT_PATH, "utf8");
        const selectContent = fs.readFileSync(SELECT_PATH, "utf8");
        const textareaContent = fs.readFileSync(TEXTAREA_PATH, "utf8");
        const checkboxContent = fs.readFileSync(CHECKBOX_PATH, "utf8");
        const radioContent = fs.readFileSync(RADIO_GROUP_PATH, "utf8");
        const switchContent = fs.readFileSync(SWITCH_PATH, "utf8");
        const sidebarContent = fs.readFileSync(SIDEBAR_ITEM_PATH, "utf8");
        const globalsContent = fs.readFileSync(GLOBALS_CSS_PATH, "utf8");

        it("button.tsx: enforces opaque high-contrast focus rings and eliminates translucent rings", () => {
            assert.match(buttonContent, /focus-visible:ring-sky-700/, "Buttons must use opaque sky-700 in light mode");
            assert.match(buttonContent, /dark:focus-visible:ring-sky-400/, "Buttons must use sky-400 in dark mode");
            assert.match(buttonContent, /focus-visible:ring-offset-2/, "Buttons must have ring-offset for clear boundary separation");
            assert.doesNotMatch(buttonContent, /focus-visible:ring-sky-500\/30/, "Must not contain translucent ring-sky-500/30");
            assert.doesNotMatch(buttonContent, /focus-visible:ring-ring\/50/, "Must not contain translucent ring-ring/50");
        });

        it("input.tsx & textarea.tsx: enforce opaque high-contrast focus border and ring", () => {
            assert.match(inputContent, /focus-visible:border-sky-700/, "Inputs must use border-sky-700 in light mode");
            assert.match(inputContent, /dark:focus-visible:border-sky-400/, "Inputs must use border-sky-400 in dark mode");
            assert.doesNotMatch(inputContent, /focus-visible:ring-sky-500\/20/, "Must not contain translucent ring-sky-500/20");

            assert.match(textareaContent, /focus-visible:border-sky-700/, "Textarea must use border-sky-700 in light mode");
            assert.match(textareaContent, /dark:focus-visible:border-sky-400/, "Textarea must use border-sky-400 in dark mode");
            assert.doesNotMatch(textareaContent, /focus-visible:ring-sky-500\/20/, "Must not contain translucent ring-sky-500/20");
        });

        it("select.tsx: enforces opaque high-contrast focus border and ring", () => {
            assert.match(selectContent, /focus-visible:border-sky-700/, "SelectTrigger must use border-sky-700 in light mode");
            assert.match(selectContent, /dark:focus-visible:border-sky-400/, "SelectTrigger must use border-sky-400 in dark mode");
            assert.doesNotMatch(selectContent, /focus-visible:ring-sky-500\/20/, "Must not contain translucent ring-sky-500/20");
        });

        it("checkbox, radio, switch: enforce opaque 2px ring with offset", () => {
            assert.match(checkboxContent, /focus-visible:ring-sky-700/, "Checkbox must use opaque sky-700 ring");
            assert.match(checkboxContent, /focus-visible:ring-offset-2/, "Checkbox must have ring-offset");
            assert.doesNotMatch(checkboxContent, /focus-visible:ring-ring\/50/, "Checkbox must not use translucent ring");

            assert.match(radioContent, /focus-visible:ring-sky-700/, "RadioGroup must use opaque sky-700 ring");
            assert.match(radioContent, /focus-visible:ring-offset-2/, "RadioGroup must have ring-offset");
            assert.doesNotMatch(radioContent, /focus-visible:ring-ring\/50/, "RadioGroup must not use translucent ring");

            assert.match(switchContent, /focus-visible:ring-sky-700/, "Switch must use opaque sky-700 ring");
            assert.match(switchContent, /focus-visible:ring-offset-2/, "Switch must have ring-offset");
            assert.doesNotMatch(switchContent, /focus-visible:ring-ring\/50/, "Switch must not use translucent ring");
        });

        it("SidebarItem.tsx: enforces high-contrast focus indicator in light and dark modes", () => {
            assert.match(sidebarContent, /focus-visible:ring-sky-700/, "SidebarItem must use sky-700 in light mode");
            assert.match(sidebarContent, /dark:focus-visible:ring-sky-400/, "SidebarItem must use sky-400 in dark mode");
            assert.match(sidebarContent, /focus-visible:ring-offset-1/, "SidebarItem must have ring-offset");
        });

        it("globals.css: provides accessible :focus-visible fallback for native elements", () => {
            assert.match(globalsContent, /:focus-visible\s*\{\s*outline:\s*2px solid #0369a1/, "Light mode fallback outline must be #0369a1");
            assert.match(globalsContent, /\.dark\s*:focus-visible\s*\{\s*outline:\s*2px solid #38bdf8/, "Dark mode fallback outline must be #38bdf8");
        });

        it("mathematical proof: all focus indicator colors exceed WCAG 2.1 SC 1.4.11 3:1 non-text threshold", () => {
            const lightRatio = getContrastRatio("#0369a1", "#ffffff");
            const lightCanvasRatio = getContrastRatio("#0369a1", "#f8fafc");
            const darkRatio = getContrastRatio("#38bdf8", "#0f172a");
            const darkSurfaceRatio = getContrastRatio("#38bdf8", "#1e293b");

            assert.ok(lightRatio >= 3.0, `Light mode ring ratio ${lightRatio.toFixed(2)}:1 must be >= 3:1`);
            assert.ok(lightCanvasRatio >= 3.0, `Light canvas ring ratio ${lightCanvasRatio.toFixed(2)}:1 must be >= 3:1`);
            assert.ok(darkRatio >= 3.0, `Dark mode ring ratio ${darkRatio.toFixed(2)}:1 must be >= 3:1`);
            assert.ok(darkSurfaceRatio >= 3.0, `Dark surface ring ratio ${darkSurfaceRatio.toFixed(2)}:1 must be >= 3:1`);
        });
    });

    describe("ISSUE 02: Skip Navigation Mechanism (WCAG 2.1 SC 2.4.1 Bypass Blocks)", () => {
        const layoutContent = fs.readFileSync(DASHBOARD_LAYOUT_PATH, "utf8");

        it("dashboard layout embeds a keyboard-accessible Skip to Main Content link", () => {
            assert.match(layoutContent, /href="#main-content"/, "Skip link must target #main-content");
            assert.match(layoutContent, /Skip to main content/, "Skip link must provide descriptive accessible text");
        });

        it("skip link is visually hidden until focused (sr-only focus:not-sr-only)", () => {
            assert.match(layoutContent, /sr-only\s+focus:not-sr-only/, "Must be hidden visually and appear on focus");
            assert.match(layoutContent, /focus:fixed\s+focus:top-4\s+focus:left-4\s+focus:z-50/, "Must be anchored above other UI elements on focus");
        });

        it("skip link adheres to high-contrast design tokens", () => {
            assert.match(layoutContent, /focus:bg-sky-700\s+focus:text-white/, "Must use high-contrast white on sky-700");
            const contrast = getContrastRatio("#ffffff", "#0369a1");
            assert.ok(contrast >= 4.5, `Skip link text contrast ${contrast.toFixed(2)}:1 must satisfy WCAG AA 4.5:1`);
        });

        it("dashboard main container has matching ID and tabIndex={-1} for focus movement", () => {
            assert.match(layoutContent, /id="main-content"/, "Main container must have id='main-content'");
            assert.match(layoutContent, /tabIndex=\{-1\}/, "Main container must have tabIndex={-1} to receive programmatic focus");
        });
    });

    describe("ISSUE 03: Scoped Global Scroll Lock & Public Page Scrolling", () => {
        const globalsContent = fs.readFileSync(GLOBALS_CSS_PATH, "utf8");
        const dashboardLayoutContent = fs.readFileSync(DASHBOARD_LAYOUT_PATH, "utf8");

        it("globals.css: removes unconditional global overflow: hidden on html, body", () => {
            // An unconditional "html, body { ... overflow: hidden; }" must NOT exist
            assert.doesNotMatch(
                globalsContent,
                /html,\s*body\s*\{[^}]*overflow:\s*hidden;[^}]*\}/s,
                "html, body must not be globally locked with overflow: hidden"
            );
        });

        it("globals.css: scopes overflow: hidden strictly to .dashboard-shell via :has()", () => {
            assert.match(globalsContent, /html:has\(\.dashboard-shell\)/, "Must scope html lock to .dashboard-shell");
            assert.match(globalsContent, /body:has\(\.dashboard-shell\)/, "Must scope body lock to .dashboard-shell");
        });

        it("dashboard layout marks its container with .dashboard-shell class", () => {
            assert.match(dashboardLayoutContent, /dashboard-shell/, "Dashboard root must include dashboard-shell class");
        });

        it("public and authentication pages are verified free of .dashboard-shell (unlocked document scroll)", () => {
            const publicPages = [
                "src/app/login/page.tsx",
                "src/app/forgot-password/page.tsx",
                "src/app/reset-password/page.tsx",
                "src/app/page.tsx",
                "src/app/verify/certificate/[id]/page.tsx",
                "src/app/verify/id/[token]/page.tsx"
            ];

            publicPages.forEach(p => {
                const fullPath = path.resolve(process.cwd(), p);
                if (fs.existsSync(fullPath)) {
                    const content = fs.readFileSync(fullPath, "utf8");
                    assert.doesNotMatch(content, /dashboard-shell/, `${p} must not contain .dashboard-shell`);
                }
            });
        });
    });
});
