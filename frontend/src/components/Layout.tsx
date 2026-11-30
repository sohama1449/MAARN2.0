import { useState, type ReactNode } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  BarChart3, Bell, BookOpen, Bot, Boxes, CalendarDays, ClipboardCheck, CloudSun, FileText, Gauge, HeartPulse,
  IndianRupee, LayoutDashboard, Leaf, LogOut, Map, Menu, MessagesSquare, Package, Search, Settings, ShieldCheck,
  ShoppingBasket, Sprout, Store, Users, X,
} from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { api } from "../lib/api";
import { LANG_OPTIONS, useI18n, type TKey } from "../lib/i18n";
import type { Lang, Notification } from "../lib/types";
import { cx } from "./ui";

interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  end?: boolean;
}

function farmerNav(t: (k: TKey) => string): NavItem[] {
  const i = "h-4 w-4";
  return [
    { to: "/farmer", label: t("dashboard"), icon: <LayoutDashboard className={i} />, end: true },
    { to: "/farmer/farms", label: t("farms"), icon: <Map className={i} /> },
    { to: "/farmer/crops", label: t("crops"), icon: <Sprout className={i} /> },
    { to: "/farmer/calendar", label: t("calendar"), icon: <CalendarDays className={i} /> },
    { to: "/farmer/inventory", label: t("inventory"), icon: <Boxes className={i} /> },
    { to: "/farmer/weather", label: t("weather"), icon: <CloudSun className={i} /> },
    { to: "/farmer/crop-health", label: t("cropHealth"), icon: <HeartPulse className={i} /> },
    { to: "/farmer/analysis", label: t("analysis"), icon: <Gauge className={i} /> },
    { to: "/farmer/assistant", label: t("assistant"), icon: <Bot className={i} /> },
    { to: "/farmer/economics", label: t("economics"), icon: <IndianRupee className={i} /> },
    { to: "/farmer/market", label: t("market"), icon: <BarChart3 className={i} /> },
    { to: "/farmer/mandi", label: t("mandi"), icon: <Store className={i} /> },
    { to: "/farmer/knowledge", label: t("knowledge"), icon: <BookOpen className={i} /> },
  ];
}

const i = "h-4 w-4";
const buyerNav: NavItem[] = [
  { to: "/buyer", label: "Dashboard", icon: <LayoutDashboard className={i} />, end: true },
  { to: "/buyer/marketplace", label: "Discover produce", icon: <Search className={i} /> },
  { to: "/buyer/saved", label: "Saved listings", icon: <ShoppingBasket className={i} /> },
  { to: "/buyer/enquiries", label: "Enquiries", icon: <MessagesSquare className={i} /> },
  { to: "/buyer/orders", label: "Orders", icon: <Package className={i} /> },
  { to: "/buyer/market", label: "Market prices", icon: <BarChart3 className={i} /> },
  { to: "/buyer/verification", label: "Verification", icon: <ShieldCheck className={i} /> },
];
const adminNav: NavItem[] = [
  { to: "/admin", label: "Overview", icon: <LayoutDashboard className={i} />, end: true },
  { to: "/admin/verifications", label: "Buyer verification", icon: <ClipboardCheck className={i} /> },
  { to: "/admin/users", label: "Users", icon: <Users className={i} /> },
  { to: "/admin/listings", label: "Marketplace moderation", icon: <Store className={i} /> },
  { to: "/admin/orders", label: "Orders & disputes", icon: <Package className={i} /> },
  { to: "/admin/crops", label: "Reference crops", icon: <Leaf className={i} /> },
  { to: "/admin/knowledge", label: "Knowledge documents", icon: <BookOpen className={i} /> },
  { to: "/admin/system", label: "System health", icon: <Gauge className={i} /> },
  { to: "/admin/audit", label: "Audit logs", icon: <FileText className={i} /> },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const { t, lang, setLang } = useI18n();
  const nav = useNavigate();
  const [open, setOpen] = useState(false);
  const role = user?.role ?? "farmer";
  const items = role === "farmer" ? farmerNav(t) : role === "buyer" ? buyerNav : adminNav;
  const base = role === "farmer" ? "/farmer" : role === "buyer" ? "/buyer" : "/admin";

  const unread = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: async () => (await api.get<Notification[]>("/notifications", { params: { unread_only: true } })).data,
    refetchInterval: 60000,
    enabled: !!user,
  });

  const sidebar = (
    <nav className="flex h-full flex-col" aria-label="Main">
      <Link to={base} className="mb-6 flex items-center gap-2 px-3 text-lg font-semibold text-white" onClick={() => setOpen(false)}>
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-leaf-500/20">
          <Leaf className="h-5 w-5 text-leaf-400" />
        </span>
        AgriMind AI
      </Link>
      <ul className="flex-1 space-y-0.5 overflow-y-auto">
        {items.map((it) => (
          <li key={it.to}>
            <NavLink
              to={it.to}
              end={it.end}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                cx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition", isActive ? "bg-white/15 text-white" : "text-forest-100 hover:bg-white/10 hover:text-white")
              }
            >
              {it.icon}
              {it.label}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="mt-4 space-y-1 border-t border-white/10 pt-4">
        <NavLink to={`${base}/notifications`} onClick={() => setOpen(false)} className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-forest-100 hover:bg-white/10">
          <Bell className="h-4 w-4" /> {t("notifications")}
          {!!unread.data?.length && <span className="ml-auto rounded-full bg-leaf-500 px-2 text-xs text-white">{unread.data.length}</span>}
        </NavLink>
        <NavLink to={`${base}/settings`} onClick={() => setOpen(false)} className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-forest-100 hover:bg-white/10">
          <Settings className="h-4 w-4" /> {t("settings")}
        </NavLink>
        <button
          onClick={async () => {
            await logout();
            nav("/login");
          }}
          className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-forest-100 hover:bg-white/10"
        >
          <LogOut className="h-4 w-4" /> {t("logout")}
        </button>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen bg-cream-50">
      <aside className="fixed inset-y-0 left-0 hidden w-64 bg-forest-900 p-4 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-black/40" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 bg-forest-900 p-4">{sidebar}</aside>
        </div>
      )}
      <div className="lg:pl-64">
        <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-cream-200 bg-cream-50/90 px-4 py-3 backdrop-blur">
          <button className="rounded-lg p-2 text-forest-800 hover:bg-cream-100 lg:hidden" onClick={() => setOpen((o) => !o)} aria-label="Open menu">
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <div className="hidden text-sm text-earth-600 lg:block">
            {user?.role === "buyer" ? user.buyer_profile?.business_name : user?.full_name} · <span className="capitalize">{user?.role}</span>
          </div>
          <div className="flex items-center gap-2">
            <label className="sr-only" htmlFor="lang">Language</label>
            <select
              id="lang"
              value={lang}
              onChange={(e) => setLang(e.target.value as Lang)}
              className="rounded-lg border border-cream-200 bg-white px-2 py-1 text-sm"
            >
              {LANG_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
            <Link to={`${base}/notifications`} className="relative rounded-lg p-2 text-forest-800 hover:bg-cream-100" aria-label="Notifications">
              <Bell className="h-5 w-5" />
              {!!unread.data?.length && <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-red-600" />}
            </Link>
          </div>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
