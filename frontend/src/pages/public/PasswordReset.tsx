import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { api, errorMessage } from "../../lib/api";
import { Alert, Button, Field, Input } from "../../components/ui";
import AuthShell, { PASSWORD_RULES, passwordIssues } from "./AuthShell";

export function ForgotPassword() {
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<{ email: string }>({
    resolver: zodResolver(z.object({ email: z.string().trim().email("Enter a valid email") })),
  });
  return (
    <AuthShell title="Forgot password" subtitle="We will email a single-use reset link if an account exists.">
      <form
        className="space-y-4"
        noValidate
        onSubmit={handleSubmit(async (v) => {
          setErr(null);
          try {
            setMsg((await api.post("/auth/forgot-password", v)).data.message);
          } catch (e) {
            setErr(errorMessage(e));
          }
        })}
      >
        {msg && <Alert tone="success">{msg}</Alert>}
        {err && <Alert tone="error">{err}</Alert>}
        <Field label="Email address" error={formState.errors.email?.message}><Input type="email" {...register("email")} /></Field>
        <Button type="submit" className="w-full" loading={formState.isSubmitting}>Send reset link</Button>
        <Link to="/login" className="block text-center text-sm text-forest-700 hover:underline">Back to login</Link>
      </form>
    </AuthShell>
  );
}

const resetSchema = z
  .object({
    password: z.string().superRefine((v, ctx) => {
      const i = passwordIssues(v);
      if (i) ctx.addIssue({ code: z.ZodIssueCode.custom, message: i });
    }),
    confirm_password: z.string(),
  })
  .refine((d) => d.password === d.confirm_password, { path: ["confirm_password"], message: "Passwords do not match" });

export function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [done, setDone] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema) });
  return (
    <AuthShell title="Set a new password">
      {done ? (
        <>
          <Alert tone="success">{done}</Alert>
          <Link to="/login" className="mt-4 inline-block font-medium text-forest-700 hover:underline">Log in</Link>
        </>
      ) : (
        <form
          className="space-y-4"
          noValidate
          onSubmit={handleSubmit(async (v) => {
            setErr(null);
            try {
              setDone((await api.post("/auth/reset-password", { ...v, token })).data.message);
            } catch (e) {
              setErr(errorMessage(e));
            }
          })}
        >
          {!token && <Alert tone="error">This reset link is incomplete. Request a new one.</Alert>}
          {err && <Alert tone="error">{err}</Alert>}
          <Field label="New password" hint={PASSWORD_RULES} error={formState.errors.password?.message}><Input type="password" autoComplete="new-password" {...register("password")} /></Field>
          <Field label="Confirm new password" error={formState.errors.confirm_password?.message}><Input type="password" autoComplete="new-password" {...register("confirm_password")} /></Field>
          <Button type="submit" className="w-full" disabled={!token} loading={formState.isSubmitting}>Update password</Button>
        </form>
      )}
    </AuthShell>
  );
}
