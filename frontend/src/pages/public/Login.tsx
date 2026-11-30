import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { Eye, EyeOff } from "lucide-react";
import { api, errorCode, errorMessage } from "../../lib/api";
import { homeFor, useAuth } from "../../auth/AuthContext";
import { Alert, Button, Field, Input } from "../../components/ui";
import AuthShell from "./AuthShell";

const schema = z.object({
  identifier: z.string().trim().min(3, "Enter your email or verified mobile number"),
  password: z.string().min(1, "Enter your password"),
  remember_me: z.boolean().optional(),
});
type Values = z.infer<typeof schema>;

export default function Login() {
  const { user, setUser } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string } };
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unverifiedEmail, setUnverifiedEmail] = useState<string | null>(null);
  const [resent, setResent] = useState<string | null>(null);
  const { register, handleSubmit, formState } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { remember_me: false } });

  if (user) return <Navigate to={homeFor(user.role)} replace />;

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    setUnverifiedEmail(null);
    try {
      const { data } = await api.post("/auth/login", v);
      setUser(data.user);
      const from = loc.state?.from;
      nav(from && from.startsWith(homeFor(data.user.role)) ? from : homeFor(data.user.role), { replace: true });
    } catch (e) {
      if (errorCode(e) === "email_not_verified" && v.identifier.includes("@")) setUnverifiedEmail(v.identifier.trim().toLowerCase());
      setError(errorMessage(e));
    }
  });

  const resend = async () => {
    if (!unverifiedEmail) return;
    const { data } = await api.post("/auth/resend-verification", { email: unverifiedEmail });
    setResent(data.message);
  };

  return (
    <AuthShell title="Log in to AgriMind AI" subtitle="Farmers, buyers and administrators sign in here.">
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        {error && (
          <Alert tone="error">
            {error}
            {unverifiedEmail && (
              <button type="button" onClick={resend} className="ml-1 font-medium underline">
                Resend verification email
              </button>
            )}
          </Alert>
        )}
        {resent && <Alert tone="success">{resent}</Alert>}
        <Field label="Email or verified mobile" error={formState.errors.identifier?.message}>
          <Input autoComplete="username" {...register("identifier")} />
        </Field>
        <Field label="Password" error={formState.errors.password?.message}>
          <div className="relative">
            <Input type={show ? "text" : "password"} autoComplete="current-password" className="pr-10" {...register("password")} />
            <button type="button" onClick={() => setShow((s) => !s)} className="absolute right-2 top-2 text-earth-600" aria-label={show ? "Hide password" : "Show password"}>
              {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </Field>
        <div className="flex items-center justify-between text-sm">
          <label className="flex items-center gap-2 text-forest-900">
            <input type="checkbox" className="h-4 w-4 rounded" {...register("remember_me")} /> Keep me signed in on this device
          </label>
          <Link to="/forgot-password" className="text-forest-700 hover:underline">Forgot password?</Link>
        </div>
        <Button type="submit" className="w-full" loading={formState.isSubmitting}>Log in</Button>
        <p className="text-center text-sm text-earth-700">
          New here? <Link to="/register/farmer" className="font-medium text-forest-700 hover:underline">Register as farmer</Link> or{" "}
          <Link to="/register/buyer" className="font-medium text-forest-700 hover:underline">as buyer</Link>
        </p>
      </form>
    </AuthShell>
  );
}
