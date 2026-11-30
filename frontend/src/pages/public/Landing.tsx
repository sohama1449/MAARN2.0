import { Link } from "react-router-dom";
import { BarChart3, Bot, CloudSun, HeartPulse, IndianRupee, Leaf, ShieldCheck, Sprout, Store } from "lucide-react";

const features = [
  { icon: Sprout, title: "Complete crop lifecycle", text: "Plan, sow, monitor, irrigate, fertilise, harvest, store and close each crop cycle with a permanent history." },
  { icon: Bot, title: "Multi-agent AI analysis", text: "A LangGraph workflow of specialist agents reviews your own records, weather, soil and knowledge sources." },
  { icon: CloudSun, title: "Weather intelligence", text: "Open-Meteo forecasts for your farm coordinates, with spraying windows and irrigation guidance." },
  { icon: HeartPulse, title: "Crop health screening", text: "Photo and symptom screening that lists possible causes and uncertainty, with expert escalation." },
  { icon: IndianRupee, title: "Farm economics", text: "Track every expense and sale; see actual profit, profit per acre and break-even price." },
  { icon: Store, title: "Digital Mandi", text: "Sell recorded harvest directly to verified buyers with negotiation and order tracking." },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-cream-50">
      <header className="mx-auto flex max-w-6xl items-center justify-between px-4 py-5">
        <div className="flex items-center gap-2 text-lg font-semibold text-forest-900">
          <Leaf className="h-6 w-6 text-leaf-500" /> AgriMind AI
        </div>
        <nav className="flex items-center gap-2">
          <Link to="/login" className="rounded-lg px-4 py-2 text-sm font-medium text-forest-800 hover:bg-cream-100">Log in</Link>
          <Link to="/register/farmer" className="rounded-lg bg-forest-700 px-4 py-2 text-sm font-medium text-white hover:bg-forest-800">Get started</Link>
        </nav>
      </header>
      <section className="mx-auto grid max-w-6xl items-center gap-10 px-4 py-12 lg:grid-cols-2">
        <div>
          <p className="mb-3 inline-flex items-center gap-2 rounded-full bg-forest-50 px-3 py-1 text-xs font-medium text-forest-700">
            <ShieldCheck className="h-3.5 w-3.5" /> English · मराठी · हिंदी
          </p>
          <h1 className="text-4xl font-semibold leading-tight text-forest-900 sm:text-5xl">
            Farm decisions grounded in <span className="text-leaf-600">your own data</span>.
          </h1>
          <p className="mt-4 max-w-xl text-lg text-earth-700">
            AgriMind AI is an agricultural operating system for the whole farming journey: from farm planning and soil testing to harvest,
            selling through the Digital Mandi and profitability review.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link to="/register/farmer" className="rounded-xl bg-forest-700 px-5 py-3 font-medium text-white hover:bg-forest-800">I am a farmer</Link>
            <Link to="/register/buyer" className="rounded-xl border border-earth-400 bg-white px-5 py-3 font-medium text-earth-700 hover:bg-cream-100">I am a buyer</Link>
          </div>
          <p className="mt-4 text-sm text-earth-600">Accounts are created by you. AgriMind starts empty — no sample farms, prices or listings.</p>
        </div>
        <div className="rounded-3xl bg-gradient-to-br from-forest-800 to-forest-900 p-8 text-white shadow-xl">
          <h2 className="text-lg font-semibold">How the AI works</h2>
          <ol className="mt-4 space-y-3 text-sm text-forest-100">
            <li>1. An intent router reads your question or request.</li>
            <li>2. A farm-context agent loads only <em>your</em> farm records.</li>
            <li>3. Specialist agents (weather, soil, pest risk, irrigation, nutrients, market, economics, harvest, knowledge) run in parallel.</li>
            <li>4. A decision engine validates results, flags missing data and conflicts, and prioritises actions.</li>
            <li>5. Groq explains the verified findings in your language — it never invents measurements.</li>
          </ol>
          <div className="mt-6 flex items-center gap-2 text-xs text-forest-200">
            <BarChart3 className="h-4 w-4" /> Every result shows its sources, missing information and limitations.
          </div>
        </div>
      </section>
      <section className="mx-auto max-w-6xl px-4 pb-16">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((f) => (
            <div key={f.title} className="rounded-2xl border border-cream-200 bg-white p-5">
              <f.icon className="h-6 w-6 text-leaf-600" />
              <h3 className="mt-3 font-semibold text-forest-900">{f.title}</h3>
              <p className="mt-1 text-sm text-earth-700">{f.text}</p>
            </div>
          ))}
        </div>
      </section>
      <footer className="border-t border-cream-200 py-6 text-center text-xs text-earth-600">
        <Link to="/terms" className="hover:underline">Terms</Link> · <Link to="/privacy" className="hover:underline">Privacy</Link>
      </footer>
    </div>
  );
}
