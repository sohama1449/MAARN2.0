import { forwardRef, useEffect, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { AlertTriangle, CheckCircle2, Info, Loader2, RefreshCw, X } from "lucide-react";
import { label as fmtLabel } from "../lib/format";

const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(" ");

type Variant = "primary" | "secondary" | "ghost" | "danger" | "earth";
const variants: Record<Variant, string> = {
  primary: "bg-forest-700 text-white hover:bg-forest-800 focus-visible:ring-forest-400",
  secondary: "bg-white text-forest-800 border border-forest-200 hover:bg-forest-50 focus-visible:ring-forest-200",
  ghost: "text-forest-800 hover:bg-forest-50",
  danger: "bg-red-700 text-white hover:bg-red-800 focus-visible:ring-red-300",
  earth: "bg-earth-600 text-white hover:bg-earth-700 focus-visible:ring-earth-400",
};

export function Button({
  variant = "primary",
  loading,
  className,
  children,
  disabled,
  size = "md",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; loading?: boolean; size?: "sm" | "md" }) {
  return (
    <button
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition focus:outline-none focus-visible:ring-2 disabled:opacity-60 disabled:cursor-not-allowed",
        size === "sm" ? "px-3 py-1.5 text-sm" : "px-4 py-2 text-sm",
        variants[variant],
        className,
      )}
      disabled={disabled || loading}
      {...rest}
    >
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function Card({ title, actions, children, className }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx("rounded-2xl border border-cream-200 bg-white p-5 shadow-sm", className)}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="text-base font-semibold text-forest-900">{title}</h2>}
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: ReactNode; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold text-forest-900">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-earth-600">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Field({ label, error, hint, children, required }: { label: string; error?: string; hint?: string; children: ReactNode; required?: boolean }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium text-forest-900">
        {label}
        {required && <span className="text-red-700"> *</span>}
      </span>
      {children}
      {hint && !error && <span className="mt-1 block text-xs text-earth-600">{hint}</span>}
      {error && (
        <span role="alert" className="mt-1 block text-xs text-red-700">
          {error}
        </span>
      )}
    </label>
  );
}

const inputCls =
  "w-full rounded-lg border border-cream-200 bg-white px-3 py-2 text-sm text-forest-900 placeholder:text-earth-400 focus:border-forest-400 focus:outline-none focus:ring-2 focus:ring-forest-100 disabled:bg-cream-100";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...p }, ref) {
  return <input ref={ref} className={cx(inputCls, className)} {...p} />;
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement> & { options: { value: string | number; label: string }[]; placeholder?: string }>(
  function Select({ className, options, placeholder, ...p }, ref) {
    return (
      <select ref={ref} className={cx(inputCls, className)} {...p}>
        {placeholder !== undefined && <option value="">{placeholder}</option>}
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    );
  },
);

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...p }, ref) {
  return <textarea ref={ref} className={cx(inputCls, "min-h-[80px]", className)} {...p} />;
});

const badgeTone: Record<string, string> = {
  green: "bg-forest-50 text-forest-700 border-forest-200",
  amber: "bg-amber-50 text-amber-800 border-amber-200",
  red: "bg-red-50 text-red-800 border-red-200",
  gray: "bg-cream-100 text-earth-700 border-cream-200",
  blue: "bg-sky-50 text-sky-800 border-sky-200",
};

export function Badge({ tone = "gray", children }: { tone?: keyof typeof badgeTone; children: ReactNode }) {
  return <span className={cx("inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium", badgeTone[tone])}>{children}</span>;
}

const STATUS_TONE: Record<string, keyof typeof badgeTone> = {
  active: "green", approved: "green", completed: "green", success: "green", ok: "green", current: "green", done: "green", ready: "green", accepted: "green", ordered: "green", confirmed: "green", delivered: "green",
  planned: "blue", pending: "amber", pending_confirmation: "amber", under_review: "blue", preparing: "blue", dispatched: "blue", negotiating: "blue", responded: "blue", open: "blue", partial: "amber", processing: "blue", harvested: "blue", draft: "gray",
  more_information_required: "amber", not_submitted: "gray", historical: "amber", completed_with_gaps: "amber", moderate: "amber", medium: "amber", paused: "gray", sold_out: "gray", skipped: "gray", closed: "gray", withdrawn: "gray", countered: "gray",
  rejected: "red", cancelled: "red", failed: "red", disputed: "red", unavailable: "red", high: "red", severe: "red", not_configured: "amber", deactivated: "gray", removed_by_moderator: "red", suspended: "red", low: "green",
};

export function StatusBadge({ status }: { status: string | null | undefined }) {
  if (!status) return <Badge>Not available</Badge>;
  return <Badge tone={STATUS_TONE[status] ?? "gray"}>{fmtLabel(status)}</Badge>;
}

export function Alert({ tone = "info", title, children, onRetry }: { tone?: "info" | "error" | "success" | "warning"; title?: ReactNode; children?: ReactNode; onRetry?: () => void }) {
  const styles = {
    info: ["bg-sky-50 border-sky-200 text-sky-900", Info],
    error: ["bg-red-50 border-red-200 text-red-900", AlertTriangle],
    success: ["bg-forest-50 border-forest-200 text-forest-900", CheckCircle2],
    warning: ["bg-amber-50 border-amber-200 text-amber-900", AlertTriangle],
  } as const;
  const [cls, Icon] = styles[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={cx("flex items-start gap-3 rounded-xl border p-3 text-sm", cls)}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <div className="flex-1">
        {title && <p className="font-medium">{title}</p>}
        {children && <div className={title ? "mt-0.5" : ""}>{children}</div>}
      </div>
      {onRetry && (
        <button onClick={onRetry} className="inline-flex items-center gap-1 text-xs font-medium underline">
          <RefreshCw className="h-3 w-3" /> Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-cream-200 bg-cream-50 px-6 py-10 text-center">
      {icon && <div className="mb-3 text-forest-600">{icon}</div>}
      <p className="font-medium text-forest-900">{title}</p>
      {children && <div className="mt-1 max-w-md text-sm text-earth-600">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx("animate-pulse rounded-lg bg-cream-200/70", className)} aria-hidden />;
}

export function SkeletonList({ rows = 3 }: { rows?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" aria-label="Loading">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton key={i} className="h-14 w-full" />
      ))}
    </div>
  );
}

export function FullPageSpinner() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-cream-50" aria-busy="true">
      <Loader2 className="h-8 w-8 animate-spin text-forest-700" aria-label="Loading" />
    </div>
  );
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-forest-900/40 p-4 pt-16" role="dialog" aria-modal="true" aria-label={title}>
      <div className={cx("w-full rounded-2xl bg-white p-6 shadow-xl", wide ? "max-w-3xl" : "max-w-lg")}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-forest-900">{title}</h2>
          <button onClick={onClose} className="rounded-lg p-1 text-earth-600 hover:bg-cream-100" aria-label="Close">
            <X className="h-5 w-5" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-xl border border-cream-200 bg-cream-50 p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-earth-600">{label}</p>
      <p className="mt-1 text-xl font-semibold text-forest-900">{value}</p>
      {hint && <p className="mt-0.5 text-xs text-earth-500">{hint}</p>}
    </div>
  );
}

export function Table({ head, children }: { head: string[]; children: ReactNode }) {
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-left text-sm">
        <thead>
          <tr className="border-b border-cream-200 text-xs uppercase tracking-wide text-earth-600">
            {head.map((h) => (
              <th key={h} className="whitespace-nowrap px-3 py-2 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-cream-100">{children}</tbody>
      </table>
    </div>
  );
}

export function Td({ children, className }: { children?: ReactNode; className?: string }) {
  return <td className={cx("whitespace-nowrap px-3 py-2 text-forest-900", className)}>{children}</td>;
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { value: T; label: string }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="mb-4 flex flex-wrap gap-1 rounded-xl bg-cream-100 p-1" role="tablist">
      {tabs.map((t) => (
        <button
          key={t.value}
          role="tab"
          aria-selected={value === t.value}
          onClick={() => onChange(t.value)}
          className={cx("rounded-lg px-3 py-1.5 text-sm font-medium transition", value === t.value ? "bg-white text-forest-800 shadow-sm" : "text-earth-700 hover:text-forest-800")}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function QueryState({ isLoading, error, onRetry, children }: { isLoading: boolean; error: unknown; onRetry?: () => void; children: ReactNode }) {
  if (isLoading) return <SkeletonList />;
  if (error) {
    const msg = (error as any)?.response?.data?.detail;
    return (
      <Alert tone="error" title="Could not load this section" onRetry={onRetry}>
        {typeof msg === "string" ? msg : "Please check your connection and retry."}
      </Alert>
    );
  }
  return <>{children}</>;
}

export { cx };
