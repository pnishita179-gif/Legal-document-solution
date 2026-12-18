/** Design system primitives: Button, Input, Textarea, Select, Label, Card, Badge, Skeleton, Spinner, Checkbox, Field. */
import { cloneElement, forwardRef, isValidElement, useId, type ButtonHTMLAttributes, type ReactElement, type HTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "@/utils/format";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg text-sm font-semibold transition-all duration-150 active:translate-y-px disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "bg-primary text-white shadow-btn hover:bg-primary-hover",
        secondary: "border border-slate-200 bg-white text-slate-700 shadow-xs hover:border-slate-300 hover:bg-slate-50 hover:text-slate-900",
        ghost: "text-slate-600 hover:bg-slate-100 hover:text-slate-900",
        danger: "bg-risk-high text-white shadow-btn hover:bg-red-700",
        outlineDanger: "border border-red-200 bg-white text-red-700 shadow-xs hover:bg-red-50",
        success: "bg-risk-low text-white shadow-btn hover:bg-emerald-700",
        link: "text-primary underline-offset-4 hover:underline px-0",
      },
      size: { sm: "h-9 px-3.5 text-[0.8125rem]", md: "h-10 px-4", lg: "h-12 px-6 text-[0.9375rem]", icon: "h-10 w-10", iconSm: "h-9 w-9" },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
}
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild, loading, children, disabled, ...props }, ref) => {
  const Comp = asChild ? Slot : "button";
  return (
    <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} disabled={disabled || loading} {...props}>
      {asChild ? children : <>{loading && <Loader2 className="animate-spin" />}{children}</>}
    </Comp>
  );
});
Button.displayName = "Button";

const field = "w-full rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-900 shadow-xs transition-colors placeholder:text-slate-400 hover:border-slate-300 focus:border-primary focus:outline-none focus:ring-4 focus:ring-primary/10 disabled:bg-slate-50 disabled:text-slate-500";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => (
  <input ref={ref} className={cn(field, "h-10", className)} {...p} />
));
Input.displayName = "Input";

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(({ className, ...p }, ref) => (
  <textarea ref={ref} className={cn(field, "min-h-[80px] py-2", className)} {...p} />
));
Textarea.displayName = "Textarea";

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(({ className, children, ...p }, ref) => (
  <select ref={ref} className={cn(field, "h-10 pr-8", className)} {...p}>{children}</select>
));
Select.displayName = "Select";

export function Label({ className, ...p }: HTMLAttributes<HTMLLabelElement> & { htmlFor?: string }) {
  return <label className={cn("mb-1.5 block text-sm font-medium text-slate-700", className)} {...p} />;
}

export function Field({ label, error, hint, children, htmlFor, required }: { label: string; error?: string; hint?: string; children: ReactNode; htmlFor?: string; required?: boolean }) {
  const auto = useId();
  const child = isValidElement(children) ? (children as ReactElement<{ id?: string }>) : null;
  const id = htmlFor ?? child?.props.id ?? auto;
  return (
    <div>
      <Label htmlFor={id}>{label}{required && <span className="text-risk-high"> *</span>}</Label>
      {child && !child.props.id ? cloneElement(child, { id }) : children}
      {error ? <p className="mt-1 text-xs text-risk-high">{error}</p> : hint ? <p className="mt-1 text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}

export function Checkbox({ label, className, ...p }: InputHTMLAttributes<HTMLInputElement> & { label?: ReactNode }) {
  return (
    <label className={cn("inline-flex cursor-pointer items-center gap-2 text-sm text-slate-700", className)}>
      <input type="checkbox" className="h-4 w-4 rounded border-slate-300 text-primary focus:ring-primary/30" {...p} />
      {label}
    </label>
  );
}

export function Card({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-2xl border border-slate-200/80 bg-white shadow-card", className)} {...p} />;
}
export function CardHeader({ title, description, actions, className }: { title: ReactNode; description?: ReactNode; actions?: ReactNode; className?: string }) {
  return (
    <div className={cn("flex items-start justify-between gap-4 border-b border-slate-100 px-6 py-5", className)}>
      <div className="min-w-0">
        <h3 className="font-display text-[1.0625rem] font-bold tracking-[-0.01em] text-slate-900">{title}</h3>
        {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex shrink-0 items-center gap-2">{actions}</div>}
    </div>
  );
}
export function CardBody({ className, ...p }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("p-6", className)} {...p} />;
}

/**
 * Badges use soft, desaturated tints with deep text and a matching dot: clearly highlighted,
 * but calm enough for dense legal screens. Avoid bright Tailwind -50/-700 pairs here.
 */
const badgeVariants = cva("inline-flex items-center gap-1.5 whitespace-nowrap rounded-md border px-2 py-0.5 text-xs font-semibold tracking-[0.01em]", {
  variants: {
    tone: {
      neutral: "border-[#DDE2E9] bg-[#F4F6F9] text-[#475467]",
      blue: "border-[#C9D6E6] bg-[#EDF2F8] text-[#244A75]",
      green: "border-[#C3DECF] bg-[#EBF5EF] text-[#2B6A4B]",
      amber: "border-[#EAD7B0] bg-[#FBF4E6] text-[#7A5512]",
      red: "border-[#EBCAC5] bg-[#FBEFED] text-[#8E2F25]",
      purple: "border-[#D8D2E6] bg-[#F2F0F7] text-[#4F4275]",
      dark: "border-slate-700 bg-slate-800 text-white",
    },
  },
  defaultVariants: { tone: "neutral" },
});
const DOT: Record<string, string> = {
  blue: "bg-[#3B6596]", green: "bg-risk-low", amber: "bg-risk-medium", red: "bg-risk-high", purple: "bg-[#6B5A8E]",
};
export function Badge({ tone, dot = true, className, children, ...p }: HTMLAttributes<HTMLSpanElement> & VariantProps<typeof badgeVariants> & { dot?: boolean }) {
  const d = dot && tone ? DOT[tone] : undefined;
  return (
    <span className={cn(badgeVariants({ tone }), className)} {...p}>
      {d && <span aria-hidden className={cn("h-1.5 w-1.5 shrink-0 rounded-full", d)} />}
      {children}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-md bg-slate-200/70", className)} />;
}

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={cn("h-5 w-5 animate-spin text-primary", className)} />;
}

export function Progress({ value, className, tone = "bg-primary" }: { value: number; className?: string; tone?: string }) {
  return (
    <div className={cn("h-2 w-full overflow-hidden rounded-full bg-slate-100", className)} role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100}>
      <div className={cn("h-full rounded-full transition-all", tone)} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} />
    </div>
  );
}
