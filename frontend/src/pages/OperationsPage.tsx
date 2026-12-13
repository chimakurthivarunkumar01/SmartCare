import { useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  BedDouble,
  Bot,
  ClipboardCheck,
  FlaskConical,
  PackageSearch,
  Send,
  type LucideIcon,
} from "lucide-react";
import { api, getErrorMessage } from "../api";

type CommandCenter = Record<string, number | string>;

export function OperationsPage() {
  const [center, setCenter] = useState<CommandCenter | null>(null);
  const [inventory, setInventory] = useState<any[]>([]);
  const [beds, setBeds] = useState<any[]>([]);
  const [tasks, setTasks] = useState<any[]>([]);
  const [complaints, setComplaints] = useState<any[]>([]);
  const [alerts, setAlerts] = useState<any[]>([]);
  const [monitoring, setMonitoring] = useState<any | null>(null);
  const [predictions, setPredictions] = useState<any[]>([]);
  const [message, setMessage] = useState("");
  const [chat, setChat] = useState<{ question: string; answer: string }[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const requests: Promise<{ data: unknown } | null>[] = [
        api.get<CommandCenter>("/command-center").catch(() => null),
        api.get<any[]>("/inventory").catch(() => null),
        api.get<any[]>("/beds").catch(() => null),
        api.get<any[]>("/nursing/tasks").catch(() => null),
        api.get<any[]>("/complaints").catch(() => null),
        api.get<any[]>("/emergency-alerts").catch(() => null),
        api.get<any>("/ml/monitoring").catch(() => null),
        api.get<any[]>("/ml/predictions").catch(() => null),
      ];
      const [centerResponse, inventoryResponse, bedsResponse, tasksResponse, complaintsResponse, alertsResponse, monitoringResponse, predictionsResponse] =
        await Promise.all(requests);
      setCenter((centerResponse?.data as CommandCenter) ?? null);
      setInventory((inventoryResponse?.data as any[]) ?? []);
      setBeds((bedsResponse?.data as any[]) ?? []);
      setTasks((tasksResponse?.data as any[]) ?? []);
      setComplaints((complaintsResponse?.data as any[]) ?? []);
      setAlerts((alertsResponse?.data as any[]) ?? []);
      setMonitoring((monitoringResponse?.data as any) ?? null);
      setPredictions((predictionsResponse?.data as any[]) ?? []);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function sendChat() {
    const question = message.trim();
    if (!question) return;
    setMessage("");
    try {
      const { data } = await api.post<{ answer: string }>("/ai/chat", { message: question, language: "en" });
      setChat((current) => [...current, { question, answer: data.answer }]);
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function submitComplaint() {
    const subject = window.prompt("Complaint subject");
    if (!subject) return;
    const description = window.prompt("Complaint description");
    if (!description) return;
    try {
      await api.post("/complaints", { subject, description });
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function resolveComplaint(complaintId: number) {
    const resolution = window.prompt("Enter the reviewed resolution summary");
    if (!resolution) return;
    try {
      await api.patch(`/complaints/${complaintId}/resolve`, { resolution });
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  return (
    <div className="space-y-6">
      <section className="flex items-end justify-between gap-4">
        <div>
          <p className="eyebrow text-brand">SmartCare operations</p>
          <h1 className="mt-2 text-2xl font-semibold sm:text-3xl">Hospital workspace</h1>
        </div>
        <button className="button-secondary" onClick={() => void load()}><Activity size={16} /> Refresh</button>
      </section>

      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      {loading && <div className="rounded-xl border border-line bg-white p-8 text-sm text-muted">Loading operational data...</div>}

      {!loading && center && (
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {([
            ["Available beds", center.available_beds, BedDouble],
            ["Active admissions", center.current_admissions, ClipboardCheck],
            ["Pending lab reports", center.pending_lab_reports, FlaskConical],
            ["Emergency alerts", center.active_emergency_alerts, AlertTriangle],
          ] as [string, number | string, LucideIcon][]).map(([label, value, Icon]) => (
            <article key={String(label)} className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <div className="flex items-center justify-between text-muted"><span className="text-sm">{String(label)}</span><Icon size={19} /></div>
              <p className="mt-4 text-3xl font-semibold">{String(value)}</p>
            </article>
          ))}
        </section>
      )}

      <section className="grid gap-5 xl:grid-cols-2">
        {complaints.length > 0 && (
          <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
            <h2 className="font-semibold">Complaint review</h2>
            <p className="mt-1 text-sm text-muted">Review priority suggestions and record an authorized resolution. No complaint is automatically dismissed.</p>
            <div className="mt-4 space-y-2">
              {complaints.map((complaint) => (
                <div key={complaint.id} className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line p-3">
                  <div><p className="text-sm font-medium">{complaint.subject}</p><p className="mt-1 text-xs capitalize text-muted">{complaint.sentiment} sentiment · {complaint.priority_suggestion} priority · {complaint.status}</p></div>
                  {complaint.status !== "resolved" && <button className="button-secondary" onClick={() => void resolveComplaint(complaint.id)}>Resolve</button>}
                </div>
              ))}
            </div>
          </section>
        )}

        {monitoring && (
          <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
            <h2 className="font-semibold">ML monitoring</h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div className="rounded-xl border border-line p-4"><p className="text-xs text-muted">Registered model versions</p><p className="mt-2 text-2xl font-semibold">{monitoring.models?.length ?? 0}</p></div>
              <div className="rounded-xl border border-line p-4"><p className="text-xs text-muted">Recorded predictions</p><p className="mt-2 text-2xl font-semibold">{monitoring.prediction_count ?? 0}</p></div>
              <div className="rounded-xl border border-line p-4"><p className="text-xs text-muted">Recent prediction history</p><p className="mt-2 text-2xl font-semibold">{predictions.length}</p></div>
            </div>
            {monitoring.models?.length > 0 && (
              <div className="mt-4 space-y-2">
                {monitoring.models.slice(0, 8).map((model: any) => (
                  <div key={model.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm"><span>{model.model_name} · v{model.version}</span><span className="text-xs text-muted">{model.synthetic_demo ? "Synthetic demo" : "Database-trained"} · {model.is_active ? "Active" : "Disabled"}</span></div>
                ))}
              </div>
            )}
          </section>
        )}

        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <div className="flex items-center gap-3"><PackageSearch className="text-brand" size={20} /><h2 className="font-semibold">Medicine inventory</h2></div>
          <div className="mt-4 space-y-2">
            {inventory.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No inventory records available or this role cannot view stock.</p> : inventory.slice(0, 8).map((item) => (
              <div key={item.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
                <span>{item.name}</span><span className={item.low_stock ? "font-semibold text-red-700" : "text-muted"}>{item.quantity} units</span>
              </div>
            ))}
          </div>
        </article>

        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <div className="flex items-center gap-3"><BedDouble className="text-brand" size={20} /><h2 className="font-semibold">Bed status</h2></div>
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            {beds.length === 0 ? <p className="col-span-full rounded-lg bg-canvas p-4 text-sm text-muted">No bed records available.</p> : beds.slice(0, 12).map((bed) => (
              <div key={bed.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm">
                <span>Bed {bed.bed_number}</span><span className="capitalize text-muted">{bed.status}</span>
              </div>
            ))}
          </div>
        </article>

        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <div className="flex items-center justify-between"><div className="flex items-center gap-3"><ClipboardCheck className="text-brand" size={20} /><h2 className="font-semibold">Care tasks</h2></div></div>
          <div className="mt-4 space-y-2">
            {tasks.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No assigned tasks.</p> : tasks.slice(0, 8).map((task) => (
              <div key={task.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm"><span>{task.title}</span><span className="capitalize text-muted">{task.status}</span></div>
            ))}
          </div>
        </article>

        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <div className="flex items-center justify-between"><div className="flex items-center gap-3"><AlertTriangle className="text-brand" size={20} /><h2 className="font-semibold">Alerts and complaints</h2></div><button className="text-sm font-semibold text-brand" onClick={() => void submitComplaint()}>Submit complaint</button></div>
          <div className="mt-4 space-y-2">
            {[...alerts.map((item) => ({ id: `a-${item.id}`, title: item.location, status: item.status })), ...complaints.map((item) => ({ id: `c-${item.id}`, title: item.subject, status: item.status }))].slice(0, 8).map((item) => (
              <div key={item.id} className="flex items-center justify-between rounded-lg border border-line px-3 py-2 text-sm"><span>{item.title}</span><span className="capitalize text-muted">{item.status}</span></div>
            ))}
            {alerts.length === 0 && complaints.length === 0 && <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No unresolved alerts or complaints.</p>}
          </div>
        </article>
      </section>

      <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <div className="flex items-center gap-3"><Bot className="text-brand" size={20} /><div><h2 className="font-semibold">SmartCare assistant</h2><p className="text-xs text-muted">General hospital guidance only; not a diagnostic or prescribing service.</p></div></div>
        <div className="mt-4 max-h-64 space-y-3 overflow-y-auto rounded-xl bg-canvas p-4">
          {chat.length === 0 ? <p className="text-sm text-muted">Ask about appointments, laboratories, billing, discharge, or hospital navigation.</p> : chat.map((entry, index) => (
            <div key={index} className="space-y-2 text-sm"><p className="font-medium">You: {entry.question}</p><p className="rounded-lg bg-white p-3">{entry.answer}</p></div>
          ))}
        </div>
        <div className="mt-3 flex gap-2">
          <input className="field-input" value={message} onChange={(event) => setMessage(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") void sendChat(); }} placeholder="Ask a hospital question" />
          <button className="button-primary shrink-0" onClick={() => void sendChat()}><Send size={16} /> Send</button>
        </div>
      </article>
    </div>
  );
}
