import { useState } from "react";
import { Link } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { api, errorMessage, fieldErrors } from "../../lib/api";
import { clean } from "../../lib/format";
import { Alert, Button, Field, Input, Select, Textarea } from "../../components/ui";
import AuthShell, { PASSWORD_RULES, passwordIssues } from "./AuthShell";

export const BUSINESS_TYPES = [
  { value: "trader", label: "Trader" },
  { value: "wholesaler", label: "Wholesaler" },
  { value: "retailer", label: "Retailer" },
  { value: "processor", label: "Processor" },
  { value: "exporter", label: "Exporter" },
  { value: "fpo", label: "Farmer Producer Organisation" },
  { value: "institution", label: "Institution" },
  { value: "hotel_restaurant", label: "Hotel / restaurant" },
  { value: "individual", label: "Individual buyer" },
  { value: "other", label: "Other" },
];

const schema = z
  .object({
    business_name: z.string().trim().min(2, "Enter the business or buyer name"),
    contact_person: z.string().trim().min(2, "Enter the contact person's name"),
    email: z.string().trim().email("Enter a valid email"),
    mobile: z.string().trim().regex(/^(\+91)?[6-9]\d{9}$/, "Enter a valid 10-digit mobile number"),
    password: z.string().superRefine((v, ctx) => {
      const issue = passwordIssues(v);
      if (issue) ctx.addIssue({ code: z.ZodIssueCode.custom, message: issue });
    }),
    confirm_password: z.string(),
    business_type: z.string().min(1, "Select a business type"),
    business_location: z.string().trim().min(2, "Enter the business location"),
    state: z.string().optional(),
    district: z.string().optional(),
    preferred_commodities: z.string().trim().min(2, "Enter at least one commodity"),
    gstin: z
      .string()
      .trim()
      .optional()
      .refine((v) => !v || /^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/.test(v.toUpperCase()), "GSTIN format is invalid"),
    business_registration_number: z.string().optional(),
    business_address: z.string().optional(),
    accept_terms: z.literal(true, { errorMap: () => ({ message: "You must accept the terms and privacy policy" }) }),
  })
  .refine((d) => d.password === d.confirm_password, { path: ["confirm_password"], message: "Passwords do not match" });

type Values = z.infer<typeof schema>;

export default function RegisterBuyer() {
  const [done, setDone] = useState<{ message: string; email_sent: boolean } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const { register, handleSubmit, formState, setError: setFieldError } = useForm<Values>({ resolver: zodResolver(schema) });
  const e = formState.errors;

  const onSubmit = handleSubmit(async (v) => {
    setError(null);
    const body: Record<string, any> = clean({ ...v, preferred_commodities: undefined });
    body.preferred_commodities = v.preferred_commodities.split(",").map((s) => s.trim()).filter(Boolean);
    try {
      const { data } = await api.post("/auth/register/buyer", body);
      setDone(data);
    } catch (err) {
      for (const fe of fieldErrors(err)) setFieldError(fe.field as keyof Values, { message: fe.message });
      setError(errorMessage(err));
    }
  });

  if (done)
    return (
      <AuthShell title="Buyer account created">
        <Alert tone={done.email_sent ? "success" : "warning"}>{done.message}</Alert>
        <p className="mt-3 text-sm text-earth-700">
          After verifying your email and logging in, submit your business verification. Until AgriMind approves it you can browse and
          save listings, but cannot send enquiries or place orders.
        </p>
        <Link to="/login" className="mt-4 inline-block text-sm font-medium text-forest-700 hover:underline">Go to login</Link>
      </AuthShell>
    );

  return (
    <AuthShell title="Create your buyer account" subtitle="Registration and business verification are separate steps." wide>
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        {error && <Alert tone="error">{error}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Business or buyer name" required error={e.business_name?.message}><Input {...register("business_name")} /></Field>
          <Field label="Contact person" required error={e.contact_person?.message}><Input autoComplete="name" {...register("contact_person")} /></Field>
          <Field label="Email address" required error={e.email?.message}><Input type="email" autoComplete="email" {...register("email")} /></Field>
          <Field label="Mobile number" required error={e.mobile?.message}><Input inputMode="tel" {...register("mobile")} /></Field>
          <Field label="Password" required hint={PASSWORD_RULES} error={e.password?.message}><Input type="password" autoComplete="new-password" {...register("password")} /></Field>
          <Field label="Confirm password" required error={e.confirm_password?.message}><Input type="password" autoComplete="new-password" {...register("confirm_password")} /></Field>
          <Field label="Business type" required error={e.business_type?.message}><Select options={BUSINESS_TYPES} placeholder="Select…" {...register("business_type")} /></Field>
          <Field label="Business location" required error={e.business_location?.message}><Input placeholder="e.g. Vashi APMC, Navi Mumbai" {...register("business_location")} /></Field>
          <Field label="State"><Input {...register("state")} /></Field>
          <Field label="District"><Input {...register("district")} /></Field>
          <Field label="Preferred commodities" required hint="Comma-separated" error={e.preferred_commodities?.message}><Input {...register("preferred_commodities")} /></Field>
          <Field label="GSTIN (if applicable)" error={e.gstin?.message} hint="Optional; validated when supplied"><Input className="uppercase" {...register("gstin")} /></Field>
          <Field label="Business registration number"><Input {...register("business_registration_number")} /></Field>
        </div>
        <Field label="Business address"><Textarea {...register("business_address")} /></Field>
        <label className="flex items-start gap-2 text-sm text-forest-900">
          <input type="checkbox" className="mt-0.5 h-4 w-4" {...register("accept_terms")} />
          <span>I accept the <Link to="/terms" target="_blank" className="underline">terms</Link> and <Link to="/privacy" target="_blank" className="underline">privacy policy</Link>.</span>
        </label>
        {e.accept_terms && <p className="text-xs text-red-700">{e.accept_terms.message}</p>}
        <Button type="submit" className="w-full" loading={formState.isSubmitting}>Create buyer account</Button>
        <p className="text-center text-sm text-earth-700">Already registered? <Link to="/login" className="font-medium text-forest-700 hover:underline">Log in</Link></p>
      </form>
    </AuthShell>
  );
}
