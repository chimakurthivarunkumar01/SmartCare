import { useEffect, useState, type FormEvent } from "react";
import { CreditCard, Download, FileText, RefreshCw, Upload } from "lucide-react";
import { api, getErrorMessage } from "../api";
import { useAuth } from "../auth/AuthProvider";

interface TimelineRecord {
  id: number;
  type: string;
  title: string;
  content: string;
  created_at: string;
}

interface PatientDocument {
  id: number;
  category: string;
  name: string;
  created_at: string;
}

interface Timeline {
  records: TimelineRecord[];
  documents: PatientDocument[];
}

interface Prescription {
  id: number;
  status: string;
  notes: string | null;
  created_at: string;
  items: {
    medicine_name: string;
    dosage: string;
    schedule: string;
    duration: string;
  }[];
}

interface Bill {
  id: number;
  subtotal: number;
  discount: number;
  total: number;
  paid: number;
  status: string;
  created_at: string;
  items: { category: string; description: string; quantity: number; unit_price: number; amount: number }[];
}

interface InsuranceClaim {
  id: number;
  bill_id: number | null;
  provider: string;
  policy_number_masked: string;
  status: string;
}

interface LaboratoryOrder {
  id: number;
  test_name: string;
  status: string;
  created_at: string;
  result: { values: string; created_at: string; disclaimer: string } | null;
}

function formatDate(value: string) {
  return new Date(value).toLocaleString();
}

export function PatientRecordsPage() {
  const { user } = useAuth();
  const [timeline, setTimeline] = useState<Timeline>({ records: [], documents: [] });
  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [bills, setBills] = useState<Bill[]>([]);
  const [claims, setClaims] = useState<InsuranceClaim[]>([]);
  const [labOrders, setLabOrders] = useState<LaboratoryOrder[]>([]);
  const [paymentAmounts, setPaymentAmounts] = useState<Record<number, string>>({});
  const [claimProvider, setClaimProvider] = useState("");
  const [claimPolicyNumber, setClaimPolicyNumber] = useState("");
  const [claimBillId, setClaimBillId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [category, setCategory] = useState("medical_report");
  const [language, setLanguage] = useState<"en" | "te">("en");
  const [explanation, setExplanation] = useState<Record<number, { summary: string; uncertain: boolean; original_text: string }>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [paypalConfigured, setPaypalConfigured] = useState(false);

  async function load() {
    if (!user) return;
    setLoading(true);
    setError("");
    try {
      const [timelineResponse, prescriptionResponse, billResponse, labResponse, claimResponse] = await Promise.all([
        api.get<Timeline>(`/patients/${user.id}/timeline`),
        api.get<Prescription[]>(`/patients/${user.id}/prescriptions`),
        api.get<Bill[]>(`/patients/${user.id}/bills`),
        api.get<LaboratoryOrder[]>("/laboratory/orders"),
        api.get<InsuranceClaim[]>("/insurance/claims"),
      ]);
      setTimeline(timelineResponse.data);
      setPrescriptions(prescriptionResponse.data);
      setBills(billResponse.data);
      setLabOrders(labResponse.data);
      setClaims(claimResponse.data);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [user?.id]);

  useEffect(() => {
    void api.get<{ paypal: { configured: boolean } }>("/payments/providers")
      .then(({ data }) => setPaypalConfigured(data.paypal.configured))
      .catch(() => setPaypalConfigured(false));
  }, []);

  async function uploadDocument(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || !user) return;
    setBusy(true);
    setError("");
    setNotice("");
    const body = new FormData();
    body.append("patient_id", String(user.id));
    body.append("category", category);
    body.append("language", language);
    body.append("file", file);
    try {
      await api.post("/documents", body, {
        headers: { "Content-Type": "multipart/form-data" },
      });
      setFile(null);
      event.currentTarget.reset();
      setNotice("Document uploaded. Automated medical interpretation is not performed.");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function downloadDocument(document: PatientDocument) {
    setError("");
    try {
      const response = await api.get<Blob>(`/documents/${document.id}`, { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = document.name;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function explainDocument(document: PatientDocument) {
    setBusy(true);
    setError("");
    try {
      const { data } = await api.post<{
        summary: string;
        uncertain_extraction: boolean;
        original_text: string;
      }>(`/documents/${document.id}/extract`);
      setExplanation((current) => ({
        ...current,
        [document.id]: {
          summary: data.summary,
          uncertain: data.uncertain_extraction,
          original_text: data.original_text,
        },
      }));
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function downloadBill(billId: number) {
    setError("");
    try {
      const response = await api.get<Blob>(`/bills/${billId}/pdf`, { responseType: "blob" });
      const url = URL.createObjectURL(response.data);
      const anchor = window.document.createElement("a");
      anchor.href = url;
      anchor.download = `smartcare-bill-${billId}.pdf`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function recordMockPayment(event: FormEvent<HTMLFormElement>, billId: number) {
    event.preventDefault();
    const amount = Number(paymentAmounts[billId]);
    if (!user || !Number.isFinite(amount) || amount <= 0) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post<{ notice: string }>(`/bills/${billId}/payments`, { amount, method: "mock" });
      setNotice(data.notice);
      setPaymentAmounts((current) => ({ ...current, [billId]: "" }));
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function payWithPaypal(bill: Bill) {
    const amount = Number(paymentAmounts[bill.id]);
    if (!Number.isFinite(amount) || amount <= 0) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post<{ approval_url?: string; order_id: string }>(
        `/bills/${bill.id}/paypal/create`,
        { amount },
      );
      if (data.approval_url) {
        window.open(data.approval_url, "_blank", "noopener,noreferrer");
      }
      const orderId = window.prompt("After approving in PayPal sandbox, enter the PayPal order ID to capture:");
      if (orderId) {
        const captured = await api.post<{ bill_status: string }>(`/bills/${bill.id}/paypal/capture`, { order_id: orderId });
        setNotice(`PayPal sandbox payment captured. Bill status: ${captured.data.bill_status}.`);
        setPaymentAmounts((current) => ({ ...current, [bill.id]: "" }));
        await load();
      } else {
        setNotice(`PayPal sandbox checkout created (${data.order_id}). Approve it, then capture the order.`);
      }
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function submitInsuranceClaim(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/insurance/claims", {
        patient_id: user.id,
        bill_id: claimBillId ? Number(claimBillId) : null,
        provider: claimProvider,
        policy_number: claimPolicyNumber,
      });
      setClaimProvider("");
      setClaimPolicyNumber("");
      setClaimBillId("");
      setNotice("Insurance claim submitted for manual review.");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between gap-3">
        <div>
          <p className="eyebrow text-brand">Patient portal</p>
          <h1 className="mt-2 text-2xl font-semibold sm:text-3xl">Health records</h1>
          <p className="mt-1 text-sm text-muted">Your authorized medical documents, prescriptions, and bills.</p>
        </div>
        <button className="button-secondary" onClick={() => void load()} disabled={loading}>
          <RefreshCw size={16} /> Refresh
        </button>
      </header>

      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</div>}
      {loading && <div className="rounded-xl border border-line bg-white p-8 text-sm text-muted">Loading your records...</div>}

      {!loading && (
        <>
          <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
            <div className="flex items-center gap-3">
              <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#edf6f3] text-brand"><Upload size={19} /></span>
              <div><h2 className="font-semibold">Upload a document</h2><p className="text-sm text-muted">PDF or image, maximum 10 MB.</p></div>
            </div>
            <form className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-end" onSubmit={(event) => void uploadDocument(event)}>
              <label className="field-label">Category
                <select className="field-input mt-2" value={category} onChange={(event) => setCategory(event.target.value)}>
                  <option value="medical_report">Medical report</option>
                  <option value="laboratory_report">Laboratory report</option>
                  <option value="prescription">Prescription</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <label className="field-label">Explanation language
                <select className="field-input mt-2" value={language} onChange={(event) => setLanguage(event.target.value as "en" | "te")}>
                  <option value="en">English</option>
                  <option value="te">తెలుగు</option>
                </select>
              </label>
              <label className="field-label flex-1">File
                <input className="field-input mt-2" type="file" accept=".pdf,image/png,image/jpeg,image/webp" onChange={(event) => setFile(event.target.files?.[0] ?? null)} required />
              </label>
              <button className="button-primary" disabled={busy || !file}><Upload size={16} /> {busy ? "Uploading..." : "Upload securely"}</button>
            </form>
            <p className="mt-3 text-xs text-muted">Uploaded files are private. This portal does not diagnose or recommend treatment changes.</p>
          </section>

          <section className="grid gap-5 xl:grid-cols-2">
            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <div className="flex items-center gap-3"><FileText className="text-brand" size={19} /><h2 className="font-semibold">Medical timeline</h2></div>
              <div className="mt-4 space-y-3">
                {timeline.records.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No medical records are available yet.</p> : timeline.records.map((record) => (
                  <div key={record.id} className="rounded-xl border border-line p-4">
                    <div className="flex flex-wrap justify-between gap-2"><h3 className="font-medium">{record.title}</h3><time className="text-xs text-muted">{formatDate(record.created_at)}</time></div>
                    <p className="mt-1 text-xs capitalize text-brand">{record.type.replace(/_/g, " ")}</p>
                    <p className="mt-3 whitespace-pre-wrap text-sm text-muted">{record.content}</p>
                  </div>
                ))}
              </div>
            </article>

            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <h2 className="font-semibold">Documents</h2>
              <div className="mt-4 space-y-2">
                {timeline.documents.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No uploaded documents yet.</p> : timeline.documents.map((document) => (
                  <div key={document.id} className="rounded-xl border border-line p-3">
                    <div className="flex items-center gap-3">
                      <FileText size={18} className="shrink-0 text-brand" />
                      <div className="min-w-0 flex-1"><p className="truncate text-sm font-medium">{document.name}</p><p className="text-xs capitalize text-muted">{document.category.replace(/_/g, " ")} · {formatDate(document.created_at)}</p></div>
                      <button className="button-secondary !px-3 !py-2" aria-label={`Extract ${document.name}`} disabled={busy} onClick={() => void explainDocument(document)}>Explain</button>
                      <button className="button-secondary !px-3 !py-2" aria-label={`Download ${document.name}`} onClick={() => void downloadDocument(document)}><Download size={15} /></button>
                    </div>
                    {explanation[document.id] && (
                      <div className="mt-3 rounded-lg bg-canvas p-3">
                        <p className="text-sm">{explanation[document.id].summary}</p>
                        {explanation[document.id].uncertain && <p className="mt-2 text-xs font-semibold text-amber-700">Extraction uncertain: professional verification is required.</p>}
                        {explanation[document.id].original_text && <details className="mt-2"><summary className="cursor-pointer text-xs font-medium text-brand">View original extracted text</summary><pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap text-xs text-muted">{explanation[document.id].original_text}</pre></details>}
                        <p className="mt-2 text-xs text-muted">This does not diagnose a condition or recommend changing treatment.</p>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </article>

            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <h2 className="font-semibold">Prescriptions</h2>
              <div className="mt-4 space-y-3">
                {prescriptions.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No prescriptions are available yet.</p> : prescriptions.map((prescription) => (
                  <div key={prescription.id} className="rounded-xl border border-line p-4">
                    <div className="flex justify-between gap-2"><p className="font-medium">Prescription #{prescription.id}</p><span className="text-xs capitalize text-muted">{prescription.status.replace(/_/g, " ")}</span></div>
                    <p className="mt-1 text-xs text-muted">{formatDate(prescription.created_at)}</p>
                    <ul className="mt-3 space-y-2 text-sm">{prescription.items.map((item, index) => <li key={`${item.medicine_name}-${index}`}><span className="font-medium">{item.medicine_name}</span> · {item.dosage}, {item.schedule}, {item.duration}</li>)}</ul>
                    {prescription.notes && <p className="mt-3 text-sm text-muted">{prescription.notes}</p>}
                    <p className="mt-3 text-xs text-muted">Follow only the instructions confirmed by your prescribing clinician.</p>
                  </div>
                ))}
              </div>
            </article>

            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <h2 className="font-semibold">Laboratory reports</h2>
              <div className="mt-4 space-y-3">
                {labOrders.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No laboratory orders are available.</p> : labOrders.map((order) => (
                  <div key={order.id} className="rounded-xl border border-line p-4">
                    <div className="flex flex-wrap justify-between gap-2"><p className="font-medium">{order.test_name}</p><span className="text-xs capitalize text-muted">{order.status.replace(/_/g, " ")}</span></div>
                    <p className="mt-1 text-xs text-muted">Requested {formatDate(order.created_at)}</p>
                    {order.result ? <><pre className="mt-3 whitespace-pre-wrap rounded-lg bg-canvas p-3 text-sm">{order.result.values}</pre><p className="mt-2 text-xs text-muted">{order.result.disclaimer}</p></> : <p className="mt-2 text-sm text-muted">Results will appear after laboratory verification and release.</p>}
                  </div>
                ))}
              </div>
            </article>

            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <h2 className="font-semibold">Bills and payment status</h2>
              <div className="mt-4 space-y-2">
                {bills.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No bills are available yet.</p> : bills.map((bill) => (
                  <article key={bill.id} className="rounded-xl border border-line p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div><p className="font-medium">Invoice #{bill.id}</p><p className="text-xs text-muted">{formatDate(bill.created_at)}</p></div>
                      <div className="text-right"><p className="font-semibold">₹{bill.total.toFixed(2)}</p><p className="text-xs capitalize text-muted">{bill.status}</p></div>
                    </div>
                    <div className="mt-3 space-y-1 border-t border-line pt-3">{bill.items.map((item, index) => <p key={`${item.description}-${index}`} className="flex justify-between gap-2 text-sm"><span>{item.description} · {item.quantity} × ₹{item.unit_price.toFixed(2)}</span><span>₹{item.amount.toFixed(2)}</span></p>)}</div>
                    <p className="mt-3 text-sm text-muted">Paid ₹{bill.paid.toFixed(2)} · Balance ₹{Math.max(bill.total - bill.paid, 0).toFixed(2)}</p>
                    <button type="button" className="button-secondary mt-3" onClick={() => void downloadBill(bill.id)}><Download size={16} /> Download PDF</button>
                    {bill.total > bill.paid && <form onSubmit={(event) => void recordMockPayment(event, bill.id)} className="mt-3 flex flex-wrap items-end gap-2">
                      <label className="field-label">Development mock amount<input className="field-input mt-2" type="number" min="0.01" max={(bill.total - bill.paid).toFixed(2)} step="0.01" value={paymentAmounts[bill.id] ?? ""} onChange={(event) => setPaymentAmounts((current) => ({ ...current, [bill.id]: event.target.value }))} required /></label>
                      <button className="button-secondary" disabled={busy}>Record mock payment</button>
                      {paypalConfigured && <button type="button" className="button-primary" disabled={busy} onClick={() => void payWithPaypal(bill)}><CreditCard size={16} /> Pay with PayPal sandbox</button>}
                    </form>}
                  </article>
                ))}
              </div>
              <p className="mt-3 text-xs text-muted">Mock payments are development records only; they do not transfer money or charge a payment method.</p>
            </article>

            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <h2 className="font-semibold">Insurance claims</h2>
              <form onSubmit={(event) => void submitInsuranceClaim(event)} className="mt-4 grid gap-3">
                <label className="field-label">Provider<input className="field-input mt-2" value={claimProvider} onChange={(event) => setClaimProvider(event.target.value)} required minLength={2} maxLength={160} /></label>
                <label className="field-label">Policy number<input className="field-input mt-2" value={claimPolicyNumber} onChange={(event) => setClaimPolicyNumber(event.target.value)} required minLength={4} maxLength={160} autoComplete="off" /></label>
                <label className="field-label">Related bill (optional)<select className="field-input mt-2" value={claimBillId} onChange={(event) => setClaimBillId(event.target.value)}><option value="">No bill linked</option>{bills.map((bill) => <option key={bill.id} value={bill.id}>Invoice #{bill.id} · ₹{bill.total.toFixed(2)}</option>)}</select></label>
                <button className="button-primary" disabled={busy}>Submit claim</button>
              </form>
              <div className="mt-4 space-y-2">
                {claims.length === 0 ? <p className="rounded-lg bg-canvas p-4 text-sm text-muted">No insurance claims submitted yet.</p> : claims.map((claim) => (
                  <div key={claim.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-line p-3">
                    <div><p className="text-sm font-medium">{claim.provider} · Policy {claim.policy_number_masked}</p><p className="text-xs text-muted">{claim.bill_id ? `Invoice #${claim.bill_id}` : "No bill linked"}</p></div>
                    <span className="text-xs capitalize text-muted">{claim.status.replace(/_/g, " ")}</span>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-xs text-muted">Claims are tracked for manual review; only the policy’s final four characters are retained. This app does not contact insurers.</p>
            </article>
          </section>
        </>
      )}
    </div>
  );
}
