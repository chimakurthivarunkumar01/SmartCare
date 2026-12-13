import { useEffect, useState } from "react";
import { Activity, ArrowRight, CalendarCheck2, Clock3, HeartHandshake, ShieldCheck, UsersRound } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Link } from "react-router-dom";
import { api, getErrorMessage } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useLanguage } from "../i18n";
import type { DashboardSummary, QueueSummary } from "../types";

const icons = [UsersRound, CalendarCheck2, Clock3, Activity];

export function DashboardPage() {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [queue, setQueue] = useState<QueueSummary | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [analytics, setAnalytics] = useState<Record<string, number | string | object> | null>(null);
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get<DashboardSummary>("/dashboard/summary");
      setSummary(data);
      if (data.role === "patient") {
        const queueResponse = await api.get<QueueSummary | null>("/queue/me");
        setQueue(queueResponse.data);
      }
      if (["super_admin", "hospital_admin", "receptionist"].includes(data.role)) {
        const analyticsResponse = await api.get<Record<string, number | string | object>>("/dashboard/analytics");
        setAnalytics(analyticsResponse.data);
      }
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function loadAnalytics() {
    try {
      const { data } = await api.get<Record<string, number | string | object>>("/dashboard/analytics", {
        params: {
          from_date: fromDate || undefined,
          to_date: toDate || undefined,
        },
      });
      setAnalytics(data);
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function exportCsv() {
    try {
      const response = await api.get<Blob>("/dashboard/export/csv", { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "smartcare-dashboard.csv";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  return (
    <div className="space-y-7">
      <section className="flex flex-col justify-between gap-5 rounded-2xl bg-[#e8f3f0] px-6 py-7 sm:flex-row sm:items-center md:px-8">
        <div>
          <p className="eyebrow text-brand">{t("dashboard")}</p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">{t("welcome")}, {user?.full_name.split(" ")[0]}</h1>
          <p className="mt-2 text-sm text-muted">Your care activity, in one place.</p>
        </div>
        {user?.role === "patient" && (
          <Link to="/app/appointments" className="button-primary shrink-0">{t("bookVisit")} <ArrowRight size={16} /></Link>
        )}
      </section>

      {loading ? <div className="rounded-xl border border-line bg-white p-8 text-sm text-muted">{t("loading")}</div> : null}
      {error && <div role="alert" className="flex items-center justify-between rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"><span>{error}</span><button className="font-semibold underline" onClick={() => void load()}>{t("retry")}</button></div>}

      {summary && !loading && (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {summary.metrics.map((metric, index) => {
              const Icon = icons[index % icons.length];
              return (
                <article key={metric.label} className="rounded-2xl border border-line bg-white p-5 shadow-soft">
                  <div className="flex items-start justify-between">
                    <span className="text-sm font-medium text-muted">{metric.label}</span>
                    <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#edf6f3] text-brand"><Icon size={19} /></span>
                  </div>
                  <p className="mt-5 text-3xl font-semibold tracking-tight">{metric.value}</p>
                  <p className="mt-1 text-xs text-muted">{metric.detail}</p>
                </article>
              );
            })}
          </section>

          {analytics && (
            <section className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-6">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div>
                  <h2 className="font-semibold">Administration analytics</h2>
                  <p className="mt-1 text-sm text-muted">Database-derived operational counts</p>
                </div>
                <button type="button" className="button-secondary" onClick={() => void exportCsv()}>Export CSV</button>
              </div>
              <div className="mt-4 flex flex-wrap gap-3">
                <label className="field-label">From<input className="field-input mt-2" type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} /></label>
                <label className="field-label">To<input className="field-input mt-2" type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} /></label>
                <button type="button" className="button-primary self-end" onClick={() => void loadAnalytics()}>Apply filters</button>
              </div>
              <div className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {([
                  ["Patients", analytics.total_registered_patients],
                  ["Active doctors", analytics.active_doctors],
                  ["Available beds", analytics.available_beds],
                  ["Pending labs", analytics.pending_lab_reports],
                  ["Pending bills", analytics.pending_bills],
                  ["Pending discharges", analytics.pending_discharges],
                  ["Open complaints", analytics.unresolved_complaints],
                  ["Filtered appointments", analytics.filtered_appointments],
                ] as [string, number | string | object][]).map(([label, value]) => (
                  <article key={String(label)} className="rounded-xl border border-line p-4">
                    <p className="text-xs text-muted">{label}</p>
                    <p className="mt-2 text-2xl font-semibold">{String(value)}</p>
                  </article>
                ))}
              </div>
            </section>
          )}

          <section className="grid gap-5 xl:grid-cols-[1.55fr_1fr]">
            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-6">
              <div className="flex items-start justify-between">
                <div><h2 className="font-semibold">Your workspace</h2><p className="mt-1 text-sm text-muted">Tools available for your role</p></div>
                <span className="rounded-full bg-[#edf6f3] px-3 py-1 text-xs font-medium capitalize text-brand">{summary.role.replace(/_/g, " ")}</span>
              </div>
              <div className="mt-6 grid gap-3 sm:grid-cols-2">
                {summary.enabled_modules.map((module) => (
                  <div key={module} className="flex items-center gap-3 rounded-xl border border-line p-4">
                    <span className="grid h-9 w-9 place-items-center rounded-lg bg-canvas text-brand"><ShieldCheck size={17} /></span>
                    <span className="text-sm font-medium">{module}</span>
                  </div>
                ))}
                {summary.enabled_modules.length === 0 && (
                  <div className="col-span-full rounded-xl border border-dashed border-line bg-canvas p-5 text-sm text-muted">
                    This role's operational tools are not part of Part 1 yet. No unfinished actions are shown here.
                  </div>
                )}
              </div>
            </article>
            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-6">
              <div className="flex items-start gap-3">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#fff4df] text-[#ad7518]"><HeartHandshake size={20} /></span>
                <div><h2 className="font-semibold">Module status</h2><p className="mt-1 text-sm text-muted">Implemented workflows and remaining provider setup.</p></div>
              </div>
              <ul className="mt-5 space-y-3">
                {summary.planned_modules.map((module) => <li key={module} className="flex items-center gap-3 text-sm text-ink"><span className="h-1.5 w-1.5 rounded-full bg-[#d49a3a]" />{module}<span className="ml-auto rounded-full bg-[#fff4df] px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-[#936210]">{t("planned")}</span></li>)}
                {summary.planned_modules.length === 0 && <li className="rounded-xl border border-line bg-canvas px-4 py-3 text-sm text-muted">Core workflows are implemented. External services activate only with valid credentials.</li>}
              </ul>
            </article>
          </section>

          {queue && (
            <section className="rounded-2xl border border-[#d1e8e2] bg-white p-6 shadow-soft">
              <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
                <div><p className="eyebrow text-brand">Today's queue</p><h2 className="mt-2 text-xl font-semibold">Your token <span className="text-brand">{queue.token}</span></h2></div>
                <div className="flex gap-8">
                  <div><p className="text-2xl font-semibold">{queue.position}</p><p className="text-xs text-muted">Your place</p></div>
                  <div><p className="text-2xl font-semibold">~{queue.estimated_wait_minutes} min</p><p className="text-xs text-muted">Estimated wait</p></div>
                </div>
              </div>
              <p className="mt-4 border-t border-line pt-4 text-xs leading-5 text-muted">{queue.estimate_note}</p>
            </section>
          )}

          {summary.metrics.length > 1 && summary.metrics.every((metric) => typeof metric.value === "number") && (
            <section className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-6">
              <div className="mb-5"><h2 className="font-semibold">At a glance</h2><p className="mt-1 text-sm text-muted">Current counts relevant to your workspace</p></div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={summary.metrics} margin={{ top: 10, right: 12, left: -20, bottom: 5 }}>
                    <CartesianGrid stroke="#eef1f5" vertical={false} />
                    <XAxis dataKey="label" tick={{ fill: "#718096", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fill: "#718096", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip cursor={{ fill: "#f6f8fc" }} />
                    <Bar dataKey="value" fill="#28736e" radius={[7, 7, 0, 0]} maxBarSize={56} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
