import * as React from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"
import { Loader2 } from "lucide-react"

import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-medium transition-colors disabled:pointer-events-none disabled:opacity-50 [&_svg]:pointer-events-none [&_svg:not([class*='size-'])]:size-4 shrink-0 [&_svg]:shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-offset-2 focus-visible:ring-sky-700 focus-visible:ring-offset-white dark:focus-visible:ring-sky-400 dark:focus-visible:ring-offset-slate-900 aria-invalid:ring-destructive/20 dark:aria-invalid:ring-destructive/40 aria-invalid:border-destructive cursor-pointer touch-manipulation select-none active:scale-[0.98]",
  {
    variants: {
      variant: {
        default:
          "bg-sky-700 hover:bg-sky-800 active:bg-sky-900 dark:bg-sky-700 dark:hover:bg-sky-800 text-white font-semibold shadow-2xs transition-colors duration-150",
        primary:
          "bg-sky-700 hover:bg-sky-800 active:bg-sky-900 dark:bg-sky-700 dark:hover:bg-sky-800 text-white font-semibold shadow-2xs transition-colors duration-150",
        success:
          "bg-emerald-700 hover:bg-emerald-800 active:bg-emerald-900 dark:bg-emerald-700 dark:hover:bg-emerald-800 text-white font-semibold shadow-2xs transition-colors duration-150",
        destructive:
          "bg-destructive text-white hover:bg-destructive/90 font-semibold shadow-2xs transition-colors duration-150 focus-visible:ring-red-600 dark:focus-visible:ring-red-400 dark:bg-destructive/90",
        outline:
          "border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-white font-medium shadow-2xs transition-colors duration-150",
        secondary:
          "bg-slate-100 text-slate-800 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700 font-medium shadow-2xs transition-colors duration-150",
        ghost:
          "text-slate-600 dark:text-slate-400 hover:bg-slate-100 hover:text-slate-900 dark:hover:bg-slate-800 dark:hover:text-slate-100 font-medium transition-colors duration-150",
        link: "text-sky-600 dark:text-sky-400 underline-offset-4 hover:underline font-medium p-0 h-auto focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-700 dark:focus-visible:ring-sky-400 rounded",
      },
      size: {
        default: "h-9 px-4 py-2 has-[>svg]:px-3 text-xs sm:text-sm",
        sm: "h-8 rounded-lg gap-1.5 px-3 has-[>svg]:px-2.5 text-xs",
        lg: "h-10 rounded-lg px-6 has-[>svg]:px-4 text-sm font-semibold",
        xl: "h-12 rounded-lg px-8 has-[>svg]:px-4 text-base font-semibold",
        xxl: "h-14 rounded-lg px-10 has-[>svg]:px-4 text-base font-semibold",
        icon: "size-9 rounded-lg",
        "icon-sm": "size-8 rounded-lg",
        "icon-lg": "size-10 rounded-lg",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

function Button({
  className,
  variant = "default",
  size = "default",
  asChild = false,
  loading = false,
  disabled,
  children,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof buttonVariants> & {
    asChild?: boolean
    loading?: boolean
  }) {
  const Comp = asChild ? Slot : "button"

  return (
    <Comp
      data-slot="button"
      data-variant={variant}
      data-size={size}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={cn(buttonVariants({ variant, size, className }))}
      {...props}
    >
      {loading ? (
        <>
          <Loader2 className="animate-spin size-4 shrink-0" aria-hidden="true" />
          {children}
        </>
      ) : (
        children
      )}
    </Comp>
  )
}

export { Button, buttonVariants }
