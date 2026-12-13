import { useEffect, useState, type FormEvent } from "react";
import { CreditCard, Plus, RefreshCw, Trash2 } from "lucide-react";
import { api, getErrorMessage } from "../api";

interface PatientOption {
  user_id: number;
  patient_number: string;
  full_name: string;
  email: string;
}

interface BillItem {
  category: string;
  description: string;
  quantity: number;
  unit_price: number;
  amount: number;
}

interface Bill {
  id: number;
  subtotal: number;
  discount: number;
  total: number;
  paid: number;
  status: string;
  created_at: string;
  items: BillItem[];
}

interface Claim {
  id: number;
  patient_id: number;
  bill_id: number | null;
  provider: string;
  policy_number_masked: string;
  status: string;
  notes: string | null;
}

interface BillDraftItem {
  category: string;
  description: string;
  quantity: string;
  unit_price: string;
}

const initialBillItem: BillDraftItem = {
  category: "consultation",
  description: "",
  quantity: "1",
  unit_price: "",
};

const claimTransitions: Record<string, string[]> = {
  submitted: ["under_review", "rejected"],
  under_review: ["approved", "rejected"],
};

export function BillingPage() {
  const [patients, setPatients] = useState<PatientOption[]>([]);
  const [patientQuery, setPatientQuery] = useState("");
  const [selectedPatient, setSelectedPatient] = useState("");
  const [bills, setBills] = useState<Bill[]>([]);
  const [claims, setClaims] = useState<Claim[]>([]);
  const [items, setItems] = useState<BillDraftItem[]>([{ ...initialBillItem }]);
  const [discount, setDiscount] = useState("0.00");
  const [provider, setProvider] = useState("");
  const [policyNumber, setPolicyNumber] = useState("");
  const [claimBill, setClaimBill] = useState("");
  const [paymentAmounts, setPaymentAmounts] = useState<Record<number, string>>({});
  const [paymentMethods, setPaymentMethods] = useState<Record<number, "cash" | "bank_transfer" | "mock" | "paypal">>({});
  const [references, setReferences] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [paypalConfigured, setPaypalConfigured] = useState(false);

  async function searchPatients(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    setError("");
    try {
      const { data } = await api.get<PatientOption[]>("/patients", {
        params: { q: patientQuery.trim() || undefined },
      });
      setPatients(data);
      if (!data.some((patient) => String(patient.user_id) === selectedPatient)) {
        setSelectedPatient(String(data[0]?.user_id ?? ""));
      }
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function loadPatientDetails() {
    if (!selectedPatient) {
      setBills([]);
      setClaims([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    setError("");
    try {
      const [billResponse, claimResponse] = await Promise.all([
        api.get<Bill[]>(`/patients/${selectedPatient}/bills`),
        api.get<Claim[]>("/insurance/claims", { params: { patient_id: Number(selectedPatient) } }),
      ]);
      setBills(billResponse.data);
      setClaims(claimResponse.data);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void searchPatients();
    void api.get<{ paypal: { configured: boolean } }>("/payments/providers")
      .then(({ data }) => setPaypalConfigured(data.paypal.configured))
      .catch(() => setPaypalConfigured(false));
  }, []);
  useEffect(() => { void loadPatientDetails(); }, [selectedPatient]);

  async function createBill(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedPatient) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/bills", {
        patient_id: Number(selectedPatient),
        discount: Number(discount),
        items: items.map((item) => ({
          category: item.category,
          description: item.description,
          quantity: Number(item.quantity),
          unit_price: Number(item.unit_price),
        })),
      });
      setItems([{ ...initialBillItem }]);
      setDiscount("0.00");
      setNotice("Itemized bill created.");
      await loadPatientDetails();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function recordPayment(event: FormEvent<HTMLFormElement>, bill: Bill) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const method = paymentMethods[bill.id] ?? "cash";
      if (method === "paypal") {
        const { data } = await api.post<{ approval_url?: string; order_id: string; sandbox: boolean }>(
          `/bills/${bill.id}/paypal/create`,
          { amount: Number(paymentAmounts[bill.id]) },
        );
        if (data.approval_url) window.open(data.approval_url, "_blank", "noopener,noreferrer");
        const orderId = window.prompt("After approving in PayPal sandbox, enter the PayPal order ID to capture:");
        if (orderId) {
          const captured = await api.post<{ bill_status: string }>(`/bills/${bill.id}/paypal/capture`, { order_id: orderId });
          setNotice(`PayPal sandbox payment captured. Bill status: ${captured.data.bill_status}.`);
          await loadPatientDetails();
        } else {
          setNotice(`PayPal sandbox checkout created (${data.order_id}). Approve it, then capture the order.`);
        }
        return;
      }
      const { data } = await api.post<{ notice: string }>(`/bills/${bill.id}/payments`, {
        amount: Number(paymentAmounts[bill.id]),
        method,
        reference: references[bill.id] || null,
      });
      setNotice(data.notice);
      setPaymentAmounts((current) => ({ ...current, [bill.id]: "" }));
      setReferences((current) => ({ ...current, [bill.id]: "" }));
      await loadPatientDetails();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function createClaim(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedPatient) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/insurance/claims", {
        patient_id: Number(selectedPatient),
        bill_id: claimBill ? Number(claimBill) : null,
        provider,
        policy_number: policyNumber,
      });
      setProvider("");
      setPolicyNumber("");
      setClaimBill("");
      setNotice("Insurance claim recorded for manual review.");
      await loadPatientDetails();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function updateClaim(claim: Claim, status: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.patch(`/insurance/claims/${claim.id}/status`, { status });
      setNotice(`Claim #${claim.id} moved to ${status.replace(/_/g, " ")}.`);
      await loadPatientDetails();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  function updateItem(index: number, field: keyof BillDraftItem, value: string) {
    setItems((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, [field]: value } : item));
  }

  const estimate = items.reduce((total, item) => {
    const quantity = Number(item.quantity);
    const price = Number(item.unit_price);
    return total + (Number.isFinite(quantity) && Number.isFinite(price) ? quantity * price : 0);
  }, 0);

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between gap-3">
        <div>
          <p className="eyebrow text-brand">Revenue cycle</p>
          <h1 className="mt-2 text-2xl font-semibold sm:text-3xl">Billing and insurance</h1>
          <p className="mt-1 text-sm text-muted">Create itemized bills, record received payments, and review insurance claims.</p>
        </div>
        <button className="button-secondary" onClick={() => { void searchPatients(); void loadPatientDetails(); }} disabled={loading}><RefreshCw size={16} /> Refresh</button>
      </header>

      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</div>}

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <form onSubmit={(event) => void searchPatients(event)} className="grid gap-3 sm:grid-cols-[1fr_auto_1fr] sm:items-end">
          <label className="field-label">Find a patient<input className="field-input mt-2" value={patientQuery} onChange={(event) => setPatientQuery(event.target.value)} placeholder="Name, email, or patient number" /></label>
          <button className="button-secondary" type="submit">Search</button>
          <label className="field-label">Selected patient<select className="field-input mt-2" value={selectedPatient} onChange={(event) => setSelectedPatient(event.target.value)}><option value="">Select a patient</option>{patients.map((patient) => <option key={patient.user_id} value={patient.user_id}>{patient.full_name} · {patient.patient_number}</option>)}</select></label>
        </form>
      </section>

      <section className="grid gap-5 xl:grid-cols-2">
        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <h2 className="font-semibold">Create itemized bill</h2>
          <form onSubmit={(event) => void createBill(event)} className="mt-4 space-y-3">
            {items.map((item, index) => (
              <div key={index} className="grid gap-3 rounded-xl border border-line p-3 sm:grid-cols-2">
                <label className="field-label">Category<input className="field-input mt-2" value={item.category} onChange={(event) => updateItem(index, "category", event.target.value)} required maxLength={80} /></label>
                <label className="field-label">Description<input className="field-input mt-2" value={item.description} onChange={(event) => updateItem(index, "description", event.target.value)} required maxLength={255} /></label>
                <label className="field-label">Quantity<input className="field-input mt-2" type="number" min="1" value={item.quantity} onChange={(event) => updateItem(index, "quantity", event.target.value)} required /></label>
                <label className="field-label">Unit price<input className="field-input mt-2" type="number" min="0" step="0.01" value={item.unit_price} onChange={(event) => updateItem(index, "unit_price", event.target.value)} required /></label>
                {items.length > 1 && <button className="button-secondary justify-self-start text-red-700 sm:col-span-2" type="button" onClick={() => setItems((current) => current.filter((_, itemIndex) => itemIndex !== index))}><Trash2 size={15} /> Remove item</button>}
              </div>
            ))}
            <button className="button-secondary" type="button" onClick={() => setItems((current) => [...current, { ...initialBillItem }])}><Plus size={16} /> Add line item</button>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="field-label">Discount<input className="field-input mt-2" type="number" min="0" max={estimate.toFixed(2)} step="0.01" value={discount} onChange={(event) => setDiscount(event.target.value)} /></label>
              <p className="self-end pb-3 text-sm text-muted">Estimated total: <strong className="text-ink">₹{Math.max(estimate - Number(discount || 0), 0).toFixed(2)}</strong></p>
            </div>
            <button className="button-primary" disabled={busy || !selectedPatient}>Create bill</button>
          </form>
        </article>

        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <h2 className="font-semibold">Submit insurance claim</h2>
          <form onSubmit={(event) => void createClaim(event)} className="mt-4 grid gap-3">
            <label className="field-label">Insurance provider<input className="field-input mt-2" value={provider} onChange={(event) => setProvider(event.target.value)} required minLength={2} maxLength={160} /></label>
            <label className="field-label">Policy number<input className="field-input mt-2" value={policyNumber} onChange={(event) => setPolicyNumber(event.target.value)} required minLength={4} maxLength={160} autoComplete="off" /></label>
            <label className="field-label">Related bill (optional)<select className="field-input mt-2" value={claimBill} onChange={(event) => setClaimBill(event.target.value)}><option value="">No bill linked</option>{bills.map((bill) => <option key={bill.id} value={bill.id}>Invoice #{bill.id} · ₹{bill.total.toFixed(2)}</option>)}</select></label>
            <button className="button-primary" disabled={busy || !selectedPatient}>Record claim</button>
          </form>
          <p className="mt-3 text-xs text-muted">Claims are tracked locally for manual review; only the policy’s final four characters are retained. No insurer is contacted.</p>
        </article>
      </section>

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <h2 className="font-semibold">Bills and payments</h2>
        {loading ? <p className="mt-4 text-sm text-muted">Loading billing records...</p> : bills.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No bills for the selected patient.</p> : (
          <div className="mt-4 space-y-4">{bills.map((bill) => {
            const balance = Math.max(bill.total - bill.paid, 0);
            return (
              <article key={bill.id} className="rounded-xl border border-line p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div><h3 className="font-semibold">Invoice #{bill.id}</h3><p className="text-xs text-muted">{new Date(bill.created_at).toLocaleString()}</p></div>
                  <div className="text-right"><p className="font-semibold">₹{bill.total.toFixed(2)}</p><p className="text-xs capitalize text-muted">{bill.status}</p></div>
                </div>
                <div className="mt-3 divide-y divide-line border-y border-line">{bill.items.map((item, index) => <div key={`${item.description}-${index}`} className="flex justify-between gap-3 py-2 text-sm"><span>{item.description} <span className="text-muted">({item.quantity} × ₹{item.unit_price.toFixed(2)})</span></span><span>₹{item.amount.toFixed(2)}</span></div>)}</div>
                <p className="mt-3 text-sm text-muted">Paid ₹{bill.paid.toFixed(2)} · Balance <strong className="text-ink">₹{balance.toFixed(2)}</strong></p>
                {balance > 0 && (
                  <form onSubmit={(event) => void recordPayment(event, bill)} className="mt-3 grid gap-3 sm:grid-cols-4">
                    <label className="field-label">Amount<input className="field-input mt-2" type="number" min="0.01" max={balance.toFixed(2)} step="0.01" value={paymentAmounts[bill.id] ?? ""} onChange={(event) => setPaymentAmounts((current) => ({ ...current, [bill.id]: event.target.value }))} required /></label>
                    <label className="field-label">Method<select className="field-input mt-2" value={paymentMethods[bill.id] ?? "cash"} onChange={(event) => setPaymentMethods((current) => ({ ...current, [bill.id]: event.target.value as "cash" | "bank_transfer" | "mock" | "paypal" }))}><option value="cash">Cash received</option><option value="bank_transfer">Bank transfer received</option><option value="mock">Development mock</option>{paypalConfigured && <option value="paypal">PayPal sandbox</option>}</select></label>
                    <label className="field-label">Reference (optional)<input className="field-input mt-2" value={references[bill.id] ?? ""} onChange={(event) => setReferences((current) => ({ ...current, [bill.id]: event.target.value }))} maxLength={160} /></label>
                    <button className="button-primary self-end" disabled={busy}><CreditCard size={16} /> Record payment</button>
                  </form>
                )}
              </article>
            );
          })}</div>
        )}
      </section>

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <h2 className="font-semibold">Insurance claim review</h2>
        {claims.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No claims for the selected patient.</p> : (
          <div className="mt-4 space-y-3">{claims.map((claim) => (
            <article key={claim.id} className="rounded-xl border border-line p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div><h3 className="font-medium">Claim #{claim.id} · {claim.provider}</h3><p className="text-xs text-muted">Patient #{claim.patient_id}{claim.bill_id ? ` · Invoice #${claim.bill_id}` : ""}</p></div>
                <span className="rounded-full bg-canvas px-3 py-1 text-xs capitalize text-muted">{claim.status.replace(/_/g, " ")}</span>
              </div>
              <p className="mt-3 text-sm text-muted">Policy {claim.policy_number_masked}</p>
              {claim.notes && <p className="mt-2 text-sm text-muted">{claim.notes}</p>}
              <div className="mt-3 flex flex-wrap gap-2">
                {(claimTransitions[claim.status] ?? []).map((status) => (
                  <button key={status} className={status === "rejected" ? "button-secondary text-red-700" : "button-secondary"} disabled={busy} onClick={() => void updateClaim(claim, status)}>{status.replace(/_/g, " ")}</button>
                ))}
              </div>
            </article>
          ))}</div>
        )}
      </section>
    </div>
  );
}
