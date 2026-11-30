import AuthShell from "./AuthShell";

/** Placeholder policy text the platform operator must replace with reviewed legal documents before launch. */
export default function Legal({ kind }: { kind: "terms" | "privacy" }) {
  return (
    <AuthShell title={kind === "terms" ? "Terms of use" : "Privacy policy"} wide>
      <div className="space-y-3 text-sm text-forest-900">
        <p className="rounded-lg bg-amber-50 p-3 text-amber-900">
          Operator notice: replace this page with terms and a privacy policy reviewed for your organisation before production use.
        </p>
        {kind === "terms" ? (
          <>
            <p>AgriMind AI provides decision-support information. AI outputs are screenings and explanations, not guarantees of yield, price or diagnosis.</p>
            <p>Marketplace transactions are agreements between farmers and buyers. AgriMind does not process payments and does not mark payments as completed.</p>
            <p>Users must provide accurate information and must not misuse other users' contact details.</p>
          </>
        ) : (
          <>
            <p>We store the account, farm, crop, financial and marketplace records you enter so the platform can work for you. Each record is visible only to you unless a marketplace workflow requires sharing (for example, contact details after an order is confirmed).</p>
            <p>Buyer verification documents are visible only to the buyer and authorised administrators.</p>
            <p>Questions sent to the AI assistant are processed by Groq to generate responses. Passwords are stored only as Argon2id hashes.</p>
            <p>You can request account deletion from Profile & settings. Personal details are anonymised; completed transaction records are retained for the counterparty's history.</p>
          </>
        )}
      </div>
    </AuthShell>
  );
}
