import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Leaf } from "lucide-react";

export default function AuthShell({ title, subtitle, children, wide }: { title: string; subtitle?: ReactNode; children: ReactNode; wide?: boolean }) {
  return (
    <div className="min-h-screen bg-gradient-to-br from-forest-900 via-forest-800 to-earth-700 px-4 py-10">
      <div className={`mx-auto ${wide ? "max-w-3xl" : "max-w-md"}`}>
        <Link to="/" className="mb-6 flex items-center justify-center gap-2 text-xl font-semibold text-white">
          <Leaf className="h-6 w-6 text-leaf-400" /> AgriMind AI
        </Link>
        <div className="rounded-2xl bg-white p-6 shadow-xl sm:p-8">
          <h1 className="text-xl font-semibold text-forest-900">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-earth-600">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </div>
      </div>
    </div>
  );
}

export const PASSWORD_RULES = "At least 10 characters with upper and lower case letters, a number and a symbol.";

export function passwordIssues(pw: string): string | null {
  if (pw.length < 10) return "Use at least 10 characters.";
  if (!/[a-z]/.test(pw) || !/[A-Z]/.test(pw)) return "Include upper and lower case letters.";
  if (!/[0-9]/.test(pw)) return "Include a number.";
  if (!/[^A-Za-z0-9]/.test(pw)) return "Include a symbol.";
  return null;
}
