import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { useAuth } from "../../auth/AuthContext";
import { api, errorMessage } from "../../lib/api";
import { LANG_OPTIONS, useI18n } from "../../lib/i18n";
import type { Lang } from "../../lib/types";
import { Alert, Button, Card, Field, Input, PageHeader, Select } from "../../components/ui";
import { passwordIssues, PASSWORD_RULES } from "../public/AuthShell";
import { BUSINESS_TYPES } from "../public/RegisterBuyer";

export default function Settings() {
  const { user, setUser, logout } = useAuth();
  const { t, setLang } = useI18n();
  const nav = useNavigate();
  const fp = user?.farmer_profile;
  const [p, setP] = useState({
    full_name: user?.full_name ?? "",
    mobile: user?.mobile ?? "",
    preferred_language: (user?.preferred_language ?? "en") as Lang,
    state: fp?.state ?? "",
    district: fp?.district ?? "",
    village: fp?.village ?? "",
    main_crops: (fp?.main_crops ?? []).join(", "),
  });
  const [prefs, setPrefs] = useState<Record<string, boolean>>(user?.notification_preferences ?? {});
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const saveProfile = useMutation({
    mutationFn: async () => {
      const body: Record<string, any> = { full_name: p.full_name, mobile: p.mobile, preferred_language: p.preferred_language, notification_preferences: prefs };
      if (user?.role === "farmer") Object.assign(body, { state: p.state, district: p.district, village: p.village, main_crops: p.main_crops.split(",").map((s) => s.trim()).filter(Boolean) });
      return (await api.put("/profile", body)).data;
    },
    onSuccess: (u) => {
      setUser(u);
      setLang(u.preferred_language);
      setMsg({ tone: "success", text: "Profile saved." });
    },
    onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
  });

  return (
    <>
      <PageHeader title={t("settings")} subtitle={`${user?.email} · ${user?.email_verified ? "email verified" : "email not verified"}`} />
      <div className="space-y-6">
        {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
        <Card title="Profile">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={user?.role === "buyer" ? "Contact person" : "Full name"}><Input value={p.full_name} onChange={(e) => setP({ ...p, full_name: e.target.value })} /></Field>
            <Field label="Mobile number" hint="Changing your number requires re-verification for mobile login."><Input value={p.mobile} onChange={(e) => setP({ ...p, mobile: e.target.value })} /></Field>
            <Field label="Preferred language"><Select value={p.preferred_language} onChange={(e) => setP({ ...p, preferred_language: e.target.value as Lang })} options={LANG_OPTIONS} /></Field>
            {user?.role === "farmer" && (
              <>
                <Field label="State"><Input value={p.state} onChange={(e) => setP({ ...p, state: e.target.value })} /></Field>
                <Field label="District"><Input value={p.district} onChange={(e) => setP({ ...p, district: e.target.value })} /></Field>
                <Field label="Village / town"><Input value={p.village} onChange={(e) => setP({ ...p, village: e.target.value })} /></Field>
                <Field label="Main crops"><Input value={p.main_crops} onChange={(e) => setP({ ...p, main_crops: e.target.value })} /></Field>
              </>
            )}
          </div>
          <h3 className="mt-6 text-sm font-semibold">Notification preferences</h3>
          <div className="mt-2 space-y-2 text-sm">
            {[
              ["in_app", "In-app notifications"],
              ["email_reminders", "Email me activity reminders (when enabled on the activity)"],
              ["email_marketplace", "Email me marketplace and verification updates"],
            ].map(([k, l]) => (
              <label key={k} className="flex items-center gap-2"><input type="checkbox" checked={!!prefs[k]} onChange={(e) => setPrefs({ ...prefs, [k]: e.target.checked })} /> {l}</label>
            ))}
          </div>
          <Button className="mt-4" loading={saveProfile.isPending} onClick={() => { setMsg(null); saveProfile.mutate(); }}>Save profile</Button>
        </Card>
        {user?.role === "buyer" && <BuyerBusiness />}
        <PasswordCard />
        <Card title="Sessions">
          <p className="text-sm text-earth-700">Sign out from every browser and device where your account is logged in, including this one.</p>
          <Button className="mt-3" variant="secondary" onClick={async () => {
            if (!window.confirm("Sign out of all devices?")) return;
            try {
              await api.post("/auth/logout-all");
            } finally {
              await logout();
              nav("/login");
            }
          }}>Sign out of all devices</Button>
        </Card>
        {user?.role !== "admin" && (
          <Card title="Delete account">
            <DeleteAccount onDeleted={async () => { await logout(); nav("/"); }} />
          </Card>
        )}
      </div>
    </>
  );
}

function BuyerBusiness() {
  const { user, refreshUser } = useAuth();
  const bp = user?.buyer_profile;
  const [b, setB] = useState({ business_name: bp?.business_name ?? "", business_type: bp?.business_type ?? "", business_location: bp?.business_location ?? "", state: bp?.state ?? "", district: bp?.district ?? "", preferred_commodities: (bp?.preferred_commodities ?? []).join(", ") });
  const [msg, setMsg] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: async () => api.put("/buyer/profile", { ...b, state: b.state || undefined, district: b.district || undefined, preferred_commodities: b.preferred_commodities.split(",").map((s) => s.trim()).filter(Boolean) }),
    onSuccess: async () => { await refreshUser(); setMsg("Business profile saved."); },
    onError: (e) => setMsg(errorMessage(e)),
  });
  return (
    <Card title="Business profile">
      {msg && <div className="mb-3"><Alert tone="info">{msg}</Alert></div>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Business name"><Input value={b.business_name} onChange={(e) => setB({ ...b, business_name: e.target.value })} /></Field>
        <Field label="Business type"><Select value={b.business_type} onChange={(e) => setB({ ...b, business_type: e.target.value })} options={BUSINESS_TYPES} /></Field>
        <Field label="Business location"><Input value={b.business_location} onChange={(e) => setB({ ...b, business_location: e.target.value })} /></Field>
        <Field label="Preferred commodities"><Input value={b.preferred_commodities} onChange={(e) => setB({ ...b, preferred_commodities: e.target.value })} /></Field>
        <Field label="State"><Input value={b.state} onChange={(e) => setB({ ...b, state: e.target.value })} /></Field>
        <Field label="District"><Input value={b.district} onChange={(e) => setB({ ...b, district: e.target.value })} /></Field>
      </div>
      <Button className="mt-4" loading={save.isPending} onClick={() => save.mutate()}>Save business profile</Button>
    </Card>
  );
}

function PasswordCard() {
  const [v, setV] = useState({ current_password: "", password: "", confirm_password: "" });
  const [msg, setMsg] = useState<{ tone: "success" | "error"; text: string } | null>(null);
  const issue = v.password ? passwordIssues(v.password) : null;
  const save = useMutation({
    mutationFn: async () => (await api.put("/profile/password", v)).data,
    onSuccess: (d) => { setMsg({ tone: "success", text: d.message }); setV({ current_password: "", password: "", confirm_password: "" }); },
    onError: (e) => setMsg({ tone: "error", text: errorMessage(e) }),
  });
  return (
    <Card title="Change password">
      {msg && <div className="mb-3"><Alert tone={msg.tone}>{msg.text}</Alert></div>}
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Current password"><Input type="password" autoComplete="current-password" value={v.current_password} onChange={(e) => setV({ ...v, current_password: e.target.value })} /></Field>
        <Field label="New password" hint={PASSWORD_RULES} error={issue ?? undefined}><Input type="password" autoComplete="new-password" value={v.password} onChange={(e) => setV({ ...v, password: e.target.value })} /></Field>
        <Field label="Confirm new password" error={v.confirm_password && v.confirm_password !== v.password ? "Passwords do not match" : undefined}><Input type="password" autoComplete="new-password" value={v.confirm_password} onChange={(e) => setV({ ...v, confirm_password: e.target.value })} /></Field>
      </div>
      <Button className="mt-4" disabled={!v.current_password || !!issue || v.password !== v.confirm_password} loading={save.isPending} onClick={() => save.mutate()}>Update password</Button>
      <p className="mt-2 text-xs text-earth-600">Changing your password signs you out on other devices.</p>
    </Card>
  );
}

function DeleteAccount({ onDeleted }: { onDeleted: () => void }) {
  const [pw, setPw] = useState("");
  const [confirm, setConfirm] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const del = useMutation({
    mutationFn: async () => api.delete("/profile", { data: { password: pw, confirm } }),
    onSuccess: onDeleted,
    onError: (e) => setErr(errorMessage(e)),
  });
  return (
    <div className="space-y-3">
      <p className="text-sm text-earth-700">Your personal details are anonymised and your listings deactivated. Completed transaction records are retained in anonymised form for the other party's history. Open orders must be completed or cancelled first.</p>
      {err && <Alert tone="error">{err}</Alert>}
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Password"><Input type="password" value={pw} onChange={(e) => setPw(e.target.value)} /></Field>
        <Field label='Type "DELETE" to confirm'><Input value={confirm} onChange={(e) => setConfirm(e.target.value)} /></Field>
      </div>
      <Button variant="danger" disabled={!pw || confirm !== "DELETE"} loading={del.isPending} onClick={() => del.mutate()}>Delete my account</Button>
    </div>
  );
}
