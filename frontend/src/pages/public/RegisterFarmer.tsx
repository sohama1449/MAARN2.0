import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { api, errorMessage, fieldErrors } from "../../lib/api";
import { clean } from "../../lib/format";
import { LANG_OPTIONS } from "../../lib/i18n";
import { Alert, Button, Field, Input, Select } from "../../components/ui";
import AuthShell, { PASSWORD_RULES, passwordIssues } from "./AuthShell";

const schema = z
  .object({
    full_name: z.string().trim().min(2, "Enter your full name"),
    email: z.string().trim().email("Enter a valid email"),
    mobile: z.string().trim().regex(/^(\+91)?[6-9]\d{9}$/, "Enter a valid 10-digit mobile number"),
    password: z.string().superRefine((v, ctx) => {
      const issue = passwordIssues(v);
      if (issue) ctx.addIssue({ code: z.ZodIssueCode.custom, message: issue });
    }),
    confirm_password: z.string(),
    state: z.string().trim().min(2, "Enter your state"),
    district: z.string().trim().min(2, "Enter your district"),
    village: z.string().trim().min(2, "Enter your village or town"),
    preferred_language: z.enum(["en", "mr", "hi"]),
    farm_name: z.string().optional(),
    farm_area: z.preprocess((v) => (v === "" || v === undefined ? undefined : Number(v)), z.number().positive("Area must be positive").optional()),
    farm_area_unit: z.string().optional(),
    main_crops: z.string().optional(),
    farming_experience_years: z.preprocess((v) => (v === "" || v === undefined ? undefined : Number(v)), z.number().int().min(0).max(90).optional()),
    accept_terms: z.literal(true, { errorMap: () => ({ message: "You must accept the terms and privacy policy" }) }),
  })
  .refine((d) => d.password === d.confirm_password, { path: ["confirm_password"], message: "Passwords do not match" });

type Values = z.infer<typeof schema>;

export default function RegisterFarmer() {
  const [done, setDone] = useState<{ message: string; email_sent: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError: setFieldError } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { preferred_language: "en", farm_area_unit: "acre" } as any,
  });
  const e = formState.errors;

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    const body: Record<string, any> = clean({ ...v, main_crops: undefined });
    body.main_crops = (v.main_crops || "").split(",").map((s) => s.trim()).filter(Boolean);
    if (!v.farm_area) delete body.farm_area_unit;
    try {
      const { data } = await api.post("/auth/register/farmer", body);
      setDone(data);
    } catch (err) {
      for (const fe of fieldErrors(err)) setFieldError(fe.field as keyof Values, { message: fe.message });
      setError(errorMessage(err));
    }
  });

  if (done)
    return (
      <AuthShell title="Account created">
        <Alert tone={done.email_sent ? "success" : "warning"}>{done.message}</Alert>
        <Link to="/login" className="mt-4 inline-block text-sm font-medium text-forest-700 hover:underline">Go to login</Link>
      </AuthShell>
    );

  return (
    <AuthShell title="Create your farmer account" subtitle="You can add your farms after registering." wide>
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        {error && <Alert tone="error">{error}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Full name" required error={e.full_name?.message}><Input autoComplete="name" {...register("full_name")} /></Field>
          <Field label="Email address" required error={e.email?.message}><Input type="email" autoComplete="email" {...register("email")} /></Field>
          <Field label="Mobile number" required error={e.mobile?.message}><Input inputMode="tel" autoComplete="tel" {...register("mobile")} /></Field>
          <Field label="Preferred language" required error={e.preferred_language?.message}>
            <Select options={LANG_OPTIONS} {...register("preferred_language")} />
          </Field>
          <Field label="Password" required hint={PASSWORD_RULES} error={e.password?.message}><Input type="password" autoComplete="new-password" {...register("password")} /></Field>
          <Field label="Confirm password" required error={e.confirm_password?.message}><Input type="password" autoComplete="new-password" {...register("confirm_password")} /></Field>
          <Field label="State" required error={e.state?.message}><Input {...register("state")} /></Field>
          <Field label="District" required error={e.district?.message}><Input {...register("district")} /></Field>
          <Field label="Village or town" required error={e.village?.message}><Input {...register("village")} /></Field>
        </div>
        <fieldset className="rounded-xl border border-cream-200 p-4">
          <legend className="px-1 text-sm font-medium text-earth-700">Optional initial information</legend>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Farm name"><Input {...register("farm_name")} /></Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Farm area" error={e.farm_area?.message as string | undefined}><Input type="number" step="any" {...register("farm_area")} /></Field>
              <Field label="Unit">
                <Select options={[{ value: "acre", label: "Acre" }, { value: "hectare", label: "Hectare" }, { value: "guntha", label: "Guntha" }]} {...register("farm_area_unit")} />
              </Field>
            </div>
            <Field label="Main crops" hint="Comma-separated, e.g. Onion, Soybean"><Input {...register("main_crops")} /></Field>
            <Field label="Farming experience (years)" error={e.farming_experience_years?.message as string | undefined}><Input type="number" {...register("farming_experience_years")} /></Field>
          </div>
        </fieldset>
        <label className="flex items-start gap-2 text-sm text-forest-900">
          <input type="checkbox" className="mt-0.5 h-4 w-4" {...register("accept_terms")} />
          <span>
            I accept the <Link to="/terms" target="_blank" className="underline">terms</Link> and{" "}
            <Link to="/privacy" target="_blank" className="underline">privacy policy</Link>.
          </span>
        </label>
        {e.accept_terms && <p className="text-xs text-red-700">{e.accept_terms.message}</p>}
        <Button type="submit" className="w-full" loading={formState.isSubmitting}>Create farmer account</Button>
        <p className="text-center text-sm text-earth-700">Already registered? <Link to="/login" className="font-medium text-forest-700 hover:underline">Log in</Link></p>
      </form>
    </AuthShell>
  );
}
