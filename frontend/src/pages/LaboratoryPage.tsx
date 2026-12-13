import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, FlaskConical, RefreshCw } from "lucide-react";
import { api, getErrorMessage } from "../api";
import { useAuth } from "../auth/AuthProvider";
import type { Role } from "../types";

interface LabTest {
  id: number;
  name: string;
  category: string;
  price: number;
  reference_note: string | null;
}

interface LabOrder {
  id: number;
  patient_id: number | null;
  test_id: number;
  test_name: string;
  status: string;
  created_at: string;
  result: { values: string; created_at: string; disclaimer: string } | null;
}

const staffRoles: Role[] = ["lab_technician", "hospital_admin", "super_admin"];
const orderRoles: Role[] = ["doctor", "receptionist", "hospital_admin", "super_admin"];

export function LaboratoryPage() {
  const { user } = useAuth();
  const [tests, setTests] = useState<LabTest[]>([]);
  const [orders, setOrders] = useState<LabOrder[]>([]);
  const [testName, setTestName] = useState("");
  const [testCategory, setTestCategory] = useState("");
  const [testPrice, setTestPrice] = useState("0");
  const [patientId, setPatientId] = useState("");
  const [testId, setTestId] = useState("");
  const [resultValues, setResultValues] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const canManage = staffRoles.includes(user?.role ?? "patient");
  const canOrder = orderRoles.includes(user?.role ?? "patient");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [testResponse, orderResponse] = await Promise.all([
        api.get<LabTest[]>("/laboratory/tests"),
        api.get<LabOrder[]>("/laboratory/orders"),
      ]);
      setTests(testResponse.data);
      setOrders(orderResponse.data);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function createTest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/laboratory/tests", {
        name: testName,
        category: testCategory,
        price: Number(testPrice),
      });
      setTestName("");
      setTestCategory("");
      setTestPrice("0");
      setNotice("Laboratory test added.");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function createOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/laboratory/orders", { patient_id: Number(patientId), test_id: Number(testId) });
      setPatientId("");
      setTestId("");
      setNotice("Lab request created and queued for sample collection.");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function changeStatus(order: LabOrder, status: string) {
    setError("");
    try {
      await api.patch(`/laboratory/orders/${order.id}/status`, { status });
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function saveResult(order: LabOrder) {
    const values = resultValues[order.id]?.trim();
    if (!values) return;
    setError("");
    try {
      await api.post(`/laboratory/orders/${order.id}/result`, { values, released: false });
      setResultValues((current) => ({ ...current, [order.id]: "" }));
      setNotice(`Result saved for order #${order.id}; it is not released yet.`);
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function releaseResult(order: LabOrder) {
    setError("");
    try {
      await api.patch(`/laboratory/orders/${order.id}/result/release`);
      setNotice(`Verified result for order #${order.id} is now released.`);
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between gap-3">
        <div><p className="eyebrow text-brand">Laboratory workflow</p><h1 className="mt-2 text-2xl font-semibold sm:text-3xl">Tests and results</h1><p className="mt-1 text-sm text-muted">Track requests through collection, processing, verification, and release.</p></div>
        <button className="button-secondary" onClick={() => void load()} disabled={loading}><RefreshCw size={16} /> Refresh</button>
      </header>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</div>}

      {canManage && (
        <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <div className="flex items-center gap-3"><FlaskConical className="text-brand" size={19} /><div><h2 className="font-semibold">Test catalog</h2><p className="text-sm text-muted">Add tests offered by this laboratory.</p></div></div>
          <form onSubmit={(event) => void createTest(event)} className="mt-4 grid gap-3 sm:grid-cols-4">
            <label className="field-label">Test name<input className="field-input mt-2" value={testName} onChange={(event) => setTestName(event.target.value)} required maxLength={160} /></label>
            <label className="field-label">Category<input className="field-input mt-2" value={testCategory} onChange={(event) => setTestCategory(event.target.value)} required maxLength={80} /></label>
            <label className="field-label">Charge (₹)<input className="field-input mt-2" type="number" min="0" step="0.01" value={testPrice} onChange={(event) => setTestPrice(event.target.value)} required /></label>
            <button className="button-primary self-end" disabled={busy}>Add test</button>
          </form>
        </section>
      )}

      {canOrder && (
        <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <h2 className="font-semibold">Request a laboratory test</h2>
          <form onSubmit={(event) => void createOrder(event)} className="mt-4 grid gap-3 sm:grid-cols-3">
            <label className="field-label">Patient account ID<input className="field-input mt-2" type="number" min="1" value={patientId} onChange={(event) => setPatientId(event.target.value)} required /></label>
            <label className="field-label">Test<select className="field-input mt-2" value={testId} onChange={(event) => setTestId(event.target.value)} required><option value="">Select test</option>{tests.map((test) => <option key={test.id} value={test.id}>{test.name} · ₹{test.price.toFixed(2)}</option>)}</select></label>
            <button className="button-primary self-end" disabled={busy || tests.length === 0}>Create request</button>
          </form>
        </section>
      )}

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <h2 className="font-semibold">Laboratory orders</h2>
        {loading ? <p className="mt-4 text-sm text-muted">Loading lab orders...</p> : orders.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No laboratory orders are available.</p> : (
          <div className="mt-4 space-y-3">
            {orders.map((order) => (
              <article key={order.id} className="rounded-xl border border-line p-4">
                <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-start">
                  <div><h3 className="font-semibold">{order.test_name}</h3><p className="mt-1 text-xs text-muted">Order #{order.id}{order.patient_id ? ` · Patient #${order.patient_id}` : ""} · {new Date(order.created_at).toLocaleString()}</p><span className="mt-2 inline-flex rounded-full bg-[#edf6f3] px-2.5 py-1 text-xs capitalize text-brand">{order.status.replace(/_/g, " ")}</span></div>
                  {canManage && !["completed", "cancelled"].includes(order.status) && (
                    <div className="flex flex-wrap gap-2">
                      {order.status === "requested" && <button className="button-secondary" onClick={() => void changeStatus(order, "sample_collected")}>Mark sample collected</button>}
                      {order.status === "sample_collected" && <button className="button-secondary" onClick={() => void changeStatus(order, "processing")}>Start processing</button>}
                      {order.status === "processing" && <button className="button-secondary" onClick={() => void changeStatus(order, "awaiting_verification")}>Submit for verification</button>}
                      {["requested", "sample_collected", "processing"].includes(order.status) && <button className="button-secondary text-red-700" onClick={() => void changeStatus(order, "cancelled")}>Cancel</button>}
                    </div>
                  )}
                </div>
                {canManage && order.status === "awaiting_verification" && !order.result && (
                  <div className="mt-4 flex flex-col gap-2 sm:flex-row">
                    <textarea className="field-input min-h-20 flex-1" value={resultValues[order.id] ?? ""} onChange={(event) => setResultValues((current) => ({ ...current, [order.id]: event.target.value }))} placeholder="Enter verified laboratory values exactly as measured" maxLength={20000} />
                    <button className="button-primary self-end" disabled={!resultValues[order.id]?.trim()} onClick={() => void saveResult(order)}>Save result</button>
                  </div>
                )}
                {canManage && order.status === "awaiting_verification" && order.result && (
                  <div className="mt-4 rounded-lg bg-amber-50 p-4">
                    <p className="text-sm font-medium">Result saved; pending authorized release</p>
                    <pre className="mt-2 whitespace-pre-wrap text-sm">{order.result.values}</pre>
                    <button className="button-primary mt-3" onClick={() => void releaseResult(order)}><CheckCircle2 size={16} /> Verify and release</button>
                  </div>
                )}
                {order.result && order.status === "completed" && (
                  <div className="mt-4 rounded-lg bg-canvas p-4">
                    <p className="text-xs font-semibold uppercase tracking-wide text-brand">Released result</p>
                    <pre className="mt-2 whitespace-pre-wrap text-sm">{order.result.values}</pre>
                    <p className="mt-3 text-xs text-muted">{order.result.disclaimer}</p>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
