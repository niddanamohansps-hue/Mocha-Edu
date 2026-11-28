import { FormEvent, ReactNode } from "react";
import { cn } from "@/lib/utils";

/**
 * Standard enterprise Page Header:
 * - Module title & icon
 * - Subtitle / contextual description
 * - Badges & tags
 * - Responsive action buttons (stacks cleanly on mobile)
 */
export function PageHeader({
    title,
    description,
    subtitle,
    badge,
    icon,
    actions,
    action,
    className,
}: {
    title: ReactNode;
    description?: ReactNode;
    subtitle?: ReactNode;
    badge?: ReactNode;
    icon?: ReactNode;
    actions?: ReactNode;
    action?: ReactNode;
    className?: string;
}) {
    const finalDescription = description ?? subtitle;
    const finalActions = actions ?? action;

    return (
        <div
            className={cn(
                "flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 sm:gap-4 pb-3 mb-6 border-b border-slate-200/80 dark:border-slate-800",
                className
            )}
        >
            <div className="min-w-0">
                <div className="flex items-center gap-2.5 flex-wrap">
                    {icon && (
                        <div className="p-1.5 rounded-lg bg-sky-50 dark:bg-sky-950/60 text-sky-600 dark:text-sky-400 shrink-0">
                            {icon}
                        </div>
                    )}
                    <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
                        {title}
                    </h1>
                    {badge}
                </div>
                {finalDescription && (
                    <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-1 max-w-2xl leading-relaxed">
                        {finalDescription}
                    </p>
                )}
            </div>
            {finalActions && (
                <div className="flex flex-wrap items-center gap-2 shrink-0">{finalActions}</div>
            )}
        </div>
    );
}

/**
 * A search / filter row. On a phone each control takes the full width, one under the other; from
 * the `sm` breakpoint they sit side by side and wrap. Put inputs, selects and a submit button inside.
 */
export function FilterBar({
    onSubmit,
    children,
    className,
}: {
    onSubmit?: (event: FormEvent<HTMLFormElement>) => void;
    children: ReactNode;
    className?: string;
}) {
    return (
        <form
            role="search"
            onSubmit={(event) => {
                event.preventDefault();
                onSubmit?.(event);
            }}
            className={cn(
                "grid grid-cols-1 gap-3 sm:flex sm:flex-wrap sm:items-center [&_select]:w-full sm:[&_select]:w-auto [&_input[type=text]]:w-full sm:[&_input[type=text]]:w-64",
                className
            )}
        >
            {children}
        </form>
    );
}

/** What to show when a list is empty: say what the page is for and what to do next. */
export function EmptyHint({ title, hint, action }: { title: string; hint?: string; action?: ReactNode }) {
    return (
        <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 bg-white/50 dark:bg-slate-900/50 px-6 py-12 text-center space-y-3">
            <p className="font-semibold text-slate-800 dark:text-slate-200 text-sm sm:text-base">{title}</p>
            {hint && <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 max-w-md mx-auto leading-relaxed">{hint}</p>}
            {action && <div className="pt-2 flex justify-center">{action}</div>}
        </div>
    );
}
