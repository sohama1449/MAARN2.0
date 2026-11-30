export const NA = "Not available";

export function money(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return NA;
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 }).format(v);
}

export function num(v: number | null | undefined, digits = 2): string {
  if (v === null || v === undefined || Number.isNaN(v)) return NA;
  return new Intl.NumberFormat("en-IN", { maximumFractionDigits: digits }).format(v);
}

export function qty(v: number | null | undefined, unit?: string | null): string {
  if (v === null || v === undefined) return NA;
  return `${num(v, 3)}${unit ? " " + unit : ""}`;
}

export function date(v: string | null | undefined): string {
  if (!v) return NA;
  const d = new Date(v.length === 10 ? v + "T00:00:00" : v);
  if (Number.isNaN(d.getTime())) return v;
  return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export function dateTime(v: string | null | undefined): string {
  if (!v) return NA;
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return v;
  return d.toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function label(v: string | null | undefined): string {
  if (!v) return NA;
  return v.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

export function todayISO(): string {
  const d = new Date();
  const off = d.getTimezoneOffset();
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 10);
}

/** Remove empty-string values so optional fields are sent as absent rather than "". */
export function clean<T extends Record<string, any>>(obj: T): Partial<T> {
  const out: Record<string, any> = {};
  for (const [k, v] of Object.entries(obj)) {
    if (v === "" || v === undefined || (typeof v === "number" && Number.isNaN(v))) continue;
    out[k] = v;
  }
  return out as Partial<T>;
}
