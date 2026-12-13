import {
  Activity,
  Bell,
  CalendarDays,
  CreditCard,
  ChevronDown,
  ClipboardList,
  FileText,
  FlaskConical,
  HeartPulse,
  LayoutDashboard,
  LogOut,
  Pill,
  Search,
  Stethoscope,
  UserRound,
  UsersRound,
  BedDouble,
  Moon,
  Sun,
  MapPinned,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { useLanguage } from "../i18n";
import type { Role } from "../types";

interface LinkItem {
  label: string;
  to: string;
  icon: typeof LayoutDashboard;
  roles: Role[];
}

const allRoles: Role[] = [
  "super_admin", "hospital_admin", "doctor", "nurse",
  "receptionist", "pharmacist", "lab_technician", "patient",
];
const staffRoles: Role[] = ["super_admin", "hospital_admin", "receptionist", "doctor"];
const links: LinkItem[] = [
  { label: "overview", to: "/app", icon: LayoutDashboard, roles: allRoles },
  { label: "wards", to: "/app/wards", icon: BedDouble, roles: allRoles },
  { label: "billing", to: "/app/billing", icon: CreditCard, roles: ["receptionist", "hospital_admin", "super_admin"] },
  { label: "notifications", to: "/app/notifications", icon: Bell, roles: allRoles },
  { label: "navigation", to: "/app/navigation", icon: MapPinned, roles: allRoles },
  { label: "appointments", to: "/app/appointments", icon: CalendarDays, roles: ["patient", "doctor", "receptionist", "hospital_admin", "super_admin"] },
  { label: "profile", to: "/app/profile", icon: UserRound, roles: ["patient"] },
  { label: "records", to: "/app/records", icon: FileText, roles: ["patient"] },
  { label: "patients", to: "/app/patients", icon: UsersRound, roles: staffRoles },
  { label: "availability", to: "/app/schedule", icon: ClipboardList, roles: ["doctor", "receptionist", "hospital_admin", "super_admin"] },
  { label: "operations", to: "/app/operations", icon: Stethoscope, roles: ["super_admin", "hospital_admin", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician"] },
  { label: "laboratory", to: "/app/laboratory", icon: FlaskConical, roles: ["patient", "doctor", "receptionist", "lab_technician", "hospital_admin", "super_admin"] },
  { label: "pharmacy", to: "/app/pharmacy", icon: Pill, roles: ["pharmacist", "hospital_admin", "super_admin"] },
];

const roleNames: Record<Role, string> = {
  super_admin: "Super admin",
  hospital_admin: "Hospital admin",
  doctor: "Doctor",
  nurse: "Nurse",
  receptionist: "Reception",
  pharmacist: "Pharmacy",
  lab_technician: "Laboratory",
  patient: "Patient",
};

export function AppShell() {
  const { user, logout } = useAuth();
  const { language, setLanguage, t } = useLanguage();
  const navigate = useNavigate();
  const [darkMode, setDarkMode] = useState(() => localStorage.getItem("smartcare-theme") === "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = darkMode ? "dark" : "light";
    localStorage.setItem("smartcare-theme", darkMode ? "dark" : "light");
  }, [darkMode]);
  if (!user) return null;

  async function handleSignOut() {
    try {
      await logout();
    } finally {
      navigate("/login", { replace: true });
    }
  }

  return (
    <div className="min-h-screen bg-canvas text-ink">
      <aside className="fixed inset-y-0 left-0 z-20 hidden w-64 border-r border-line bg-white lg:flex lg:flex-col">
        <div className="flex h-[76px] items-center gap-3 border-b border-line px-6">
          <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand text-white"><HeartPulse size={22} /></span>
          <div>
            <p className="font-bold tracking-tight text-ink">SmartCare <span className="text-brand">AI</span></p>
            <p className="text-[11px] text-muted">Care, coordinated</p>
          </div>
        </div>
        <div className="px-5 pt-7">
          <p className="eyebrow px-3">{roleNames[user.role]} workspace</p>
          <nav className="mt-3 space-y-1">
            {links.filter((item) => item.roles.includes(user.role)).map((item) => {
              const Icon = item.icon;
              return (
                <NavLink key={item.to} to={item.to} end={item.to === "/app"} className={({ isActive }) => `nav-link ${isActive ? "nav-link-active" : ""}`}>
                  <Icon size={18} strokeWidth={1.8} />
                  <span>{t(item.label)}</span>
                </NavLink>
              );
            })}
          </nav>
        </div>
        <div className="mt-auto border-t border-line p-5">
          <div className="flex items-center gap-3 rounded-xl bg-canvas p-3">
            <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-[#dceeea] text-sm font-semibold text-brand">
              {user.full_name.split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-semibold">{user.full_name}</p>
              <p className="truncate text-xs capitalize text-muted">{roleNames[user.role]}</p>
            </div>
            <ChevronDown size={16} className="text-muted" />
          </div>
          <button onClick={() => void handleSignOut()} className="mt-3 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm text-muted transition hover:bg-red-50 hover:text-red-700">
            <LogOut size={17} /> {t("signOut")}
          </button>
        </div>
      </aside>

      <div className="lg:pl-64">
        <header className="sticky top-0 z-10 flex h-[76px] items-center justify-between border-b border-line bg-white/95 px-5 backdrop-blur md:px-9">
          <div className="relative hidden w-full max-w-sm sm:block">
            <Search size={17} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <span className="pl-10 text-sm text-muted">Hospital workspace</span>
          </div>
          <div className="ml-auto flex items-center gap-3">
            <label className="sr-only" htmlFor="language-select">{t("language")}</label>
            <select id="language-select" value={language} onChange={(event) => setLanguage(event.target.value as "en" | "te")} className="rounded-lg border border-line bg-white px-2.5 py-2 text-sm text-ink outline-none focus:border-brand">
              <option value="en">English</option>
              <option value="te">తెలుగు</option>
            </select>
            <button type="button" className="grid h-10 w-10 place-items-center rounded-full border border-line bg-white text-muted" onClick={() => setDarkMode((current) => !current)} aria-label={darkMode ? "Use light mode" : "Use dark mode"}>
              {darkMode ? <Sun size={18} /> : <Moon size={18} />}
            </button>
            <span className="grid h-10 w-10 place-items-center rounded-full bg-[#edf6f3] text-brand"><Activity size={19} /></span>
          </div>
        </header>
        <main className="mx-auto max-w-[1440px] px-5 py-7 md:px-9 md:py-9">
          <Outlet />
        </main>
      </div>

      <nav className="fixed inset-x-0 bottom-0 z-20 flex overflow-x-auto border-t border-line bg-white px-2 py-2 lg:hidden">
        {links.filter((item) => item.roles.includes(user.role)).map((item) => {
          const Icon = item.icon;
          return (
            <NavLink key={item.to} to={item.to} end={item.to === "/app"} className={({ isActive }) => `flex min-w-[68px] flex-none flex-col items-center gap-1 rounded-lg px-2 py-1 text-[10px] ${isActive ? "text-brand" : "text-muted"}`}>
              <Icon size={19} /><span>{t(item.label)}</span>
            </NavLink>
          );
        })}
      </nav>
    </div>
  );
}
