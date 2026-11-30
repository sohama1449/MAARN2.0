import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, errorMessage } from "../../lib/api";
import { Alert, Button, Field, Input } from "../../components/ui";
import AuthShell from "./AuthShell";

export default function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [state, setState] = useState<{ tone: "success" | "error" | "info"; text: string }>({ tone: "info", text: "Verifying your email…" });
  const [email, setEmail] = useState("");
  const [resent, setResent] = useState<string | null>(null);
  const ran = useRef(false);

  useEffect(() => {
    if (ran.current) return; // the token is single-use; avoid double submission in StrictMode
    ran.current = true;
    if (!token) {
      setState({ tone: "error", text: "This verification link is incomplete." });
      return;
    }
    api
      .post("/auth/verify-email", { token })
      .then((r) => setState({ tone: "success", text: r.data.message }))
      .catch((e) => setState({ tone: "error", text: errorMessage(e) }));
  }, [token]);

  return (
    <AuthShell title="Email verification">
      <Alert tone={state.tone}>{state.text}</Alert>
      {state.tone === "success" && (
        <Link to="/login" className="mt-4 inline-block font-medium text-forest-700 hover:underline">Continue to login</Link>
      )}
      {state.tone === "error" && (
        <form
          className="mt-6 space-y-3"
          onSubmit={async (e) => {
            e.preventDefault();
            const { data } = await api.post("/auth/resend-verification", { email });
            setResent(data.message);
          }}
        >
          <Field label="Request a new verification email">
            <Input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required placeholder="your@email.com" />
          </Field>
          <Button type="submit">Resend</Button>
          {resent && <Alert tone="success">{resent}</Alert>}
        </form>
      )}
    </AuthShell>
  );
}
