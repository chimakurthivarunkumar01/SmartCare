import { useEffect, useState, type FormEvent } from "react";
import { PackageSearch, RefreshCw } from "lucide-react";
import { api, getErrorMessage } from "../api";

interface Batch {
  id: number;
  batch_number: string;
  quantity: number;
  expiry_date: string;
  selling_price: number;
}

interface MedicineStock {
  id: number;
  name: string;
  category: string;
  quantity: number;
  reorder_level: number;
  low_stock: boolean;
  expiring_batches: string[];
  batches: Batch[];
}

interface Prescription {
  id: number;
  patient_id: number;
  status: string;
  notes: string | null;
  created_at: string;
  items: { medicine_name: string; dosage: string; schedule: string; duration: string }[];
}

export function PharmacyPage() {
  const [stock, setStock] = useState<MedicineStock[]>([]);
  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [name, setName] = useState("");
  const [category, setCategory] = useState("");
  const [manufacturer, setManufacturer] = useState("");
  const [reorderLevel, setReorderLevel] = useState("10");
  const [medicineId, setMedicineId] = useState("");
  const [batchNumber, setBatchNumber] = useState("");
  const [quantity, setQuantity] = useState("");
  const [expiryDate, setExpiryDate] = useState("");
  const [purchasePrice, setPurchasePrice] = useState("");
  const [sellingPrice, setSellingPrice] = useState("");
  const [batchAction, setBatchAction] = useState("");
  const [actionQuantity, setActionQuantity] = useState("");
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [stockResponse, prescriptionResponse] = await Promise.all([
        api.get<MedicineStock[]>("/inventory"),
        api.get<Prescription[]>("/pharmacy/prescriptions", { params: { status: "pending_review" } }),
      ]);
      setStock(stockResponse.data);
      setPrescriptions(prescriptionResponse.data);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, []);

  async function addMedicine(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const { data } = await api.post<{ id: number }>("/medicines", {
        name, category, manufacturer: manufacturer || null, reorder_level: Number(reorderLevel),
      });
      setMedicineId(String(data.id));
      setName("");
      setCategory("");
      setManufacturer("");
      setNotice("Medicine added. Add an expiry-tracked batch to stock it.");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function addBatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post("/medicine-batches", {
        medicine_id: Number(medicineId),
        batch_number: batchNumber,
        quantity: Number(quantity),
        expiry_date: expiryDate,
        purchase_price: Number(purchasePrice),
        selling_price: Number(sellingPrice),
      });
      setBatchNumber("");
      setQuantity("");
      setExpiryDate("");
      setPurchasePrice("");
      setSellingPrice("");
      setNotice("Batch received into inventory.");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function submitStockTransaction(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!batchAction) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api.post(`/medicine-batches/${batchAction}/transactions`, {
        transaction_type: "dispensed",
        quantity: Number(actionQuantity),
        reference: reference || "pharmacy dispense",
      });
      setActionQuantity("");
      setReference("");
      setNotice("Stock transaction recorded.");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function reviewPrescription(prescriptionId: number, status: "verified" | "rejected") {
    setError("");
    try {
      await api.patch(`/pharmacy/prescriptions/${prescriptionId}/review`, { status });
      setNotice(`Prescription #${prescriptionId} marked ${status}.`);
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between gap-3">
        <div><p className="eyebrow text-brand">Pharmacy operations</p><h1 className="mt-2 text-2xl font-semibold sm:text-3xl">Inventory and prescription review</h1><p className="mt-1 text-sm text-muted">Manage expiry-tracked batches and record stock movements.</p></div>
        <button className="button-secondary" onClick={() => void load()} disabled={loading}><RefreshCw size={16} /> Refresh</button>
      </header>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</div>}

      <section className="grid gap-5 xl:grid-cols-2">
        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <div className="flex items-center gap-3"><PackageSearch className="text-brand" size={19} /><div><h2 className="font-semibold">Register medicine</h2><p className="text-sm text-muted">Create a medicine catalog entry.</p></div></div>
          <form onSubmit={(event) => void addMedicine(event)} className="mt-4 grid gap-3 sm:grid-cols-2">
            <label className="field-label">Name<input className="field-input mt-2" value={name} onChange={(event) => setName(event.target.value)} required maxLength={160} /></label>
            <label className="field-label">Category<input className="field-input mt-2" value={category} onChange={(event) => setCategory(event.target.value)} required maxLength={80} /></label>
            <label className="field-label">Manufacturer<input className="field-input mt-2" value={manufacturer} onChange={(event) => setManufacturer(event.target.value)} maxLength={160} /></label>
            <label className="field-label">Reorder alert below<input className="field-input mt-2" type="number" min="0" value={reorderLevel} onChange={(event) => setReorderLevel(event.target.value)} required /></label>
            <button className="button-primary sm:col-span-2" disabled={busy}>Add medicine</button>
          </form>
        </article>

        <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <h2 className="font-semibold">Receive a new batch</h2>
          <form onSubmit={(event) => void addBatch(event)} className="mt-4 grid gap-3 sm:grid-cols-2">
            <label className="field-label">Medicine<select className="field-input mt-2" value={medicineId} onChange={(event) => setMedicineId(event.target.value)} required><option value="">Select medicine</option>{stock.map((medicine) => <option key={medicine.id} value={medicine.id}>{medicine.name}</option>)}</select></label>
            <label className="field-label">Batch number<input className="field-input mt-2" value={batchNumber} onChange={(event) => setBatchNumber(event.target.value)} required maxLength={80} /></label>
            <label className="field-label">Quantity<input className="field-input mt-2" type="number" min="0" value={quantity} onChange={(event) => setQuantity(event.target.value)} required /></label>
            <label className="field-label">Expiry date<input className="field-input mt-2" type="date" value={expiryDate} onChange={(event) => setExpiryDate(event.target.value)} required /></label>
            <label className="field-label">Purchase price<input className="field-input mt-2" type="number" min="0" step="0.01" value={purchasePrice} onChange={(event) => setPurchasePrice(event.target.value)} required /></label>
            <label className="field-label">Selling price<input className="field-input mt-2" type="number" min="0" step="0.01" value={sellingPrice} onChange={(event) => setSellingPrice(event.target.value)} required /></label>
            <button className="button-primary sm:col-span-2" disabled={busy || stock.length === 0}>Receive batch</button>
          </form>
        </article>
      </section>

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <h2 className="font-semibold">Dispense stock</h2>
        <form onSubmit={(event) => void submitStockTransaction(event)} className="mt-4 grid gap-3 sm:grid-cols-3">
          <label className="field-label">Unexpired batch<select className="field-input mt-2" value={batchAction} onChange={(event) => setBatchAction(event.target.value)} required><option value="">Select batch</option>{stock.flatMap((medicine) => medicine.batches.filter((batch) => batch.quantity > 0 && batch.expiry_date > new Date().toISOString().slice(0, 10)).map((batch) => <option key={batch.id} value={batch.id}>{medicine.name} · {batch.batch_number} · {batch.quantity} available</option>))}</select></label>
          <label className="field-label">Quantity<input className="field-input mt-2" type="number" min="1" value={actionQuantity} onChange={(event) => setActionQuantity(event.target.value)} required /></label>
          <label className="field-label">Reference (optional)<input className="field-input mt-2" value={reference} onChange={(event) => setReference(event.target.value)} maxLength={160} /></label>
          <button className="button-primary sm:col-span-3" disabled={busy || !batchAction}>Record dispense</button>
        </form>
      </section>

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <h2 className="font-semibold">Current stock</h2>
        {loading ? <p className="mt-4 text-sm text-muted">Loading stock...</p> : stock.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No medicines registered yet.</p> : (
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {stock.map((medicine) => (
              <article key={medicine.id} className="rounded-xl border border-line p-4">
                <div className="flex justify-between gap-3"><div><h3 className="font-semibold">{medicine.name}</h3><p className="text-xs text-muted">{medicine.category}</p></div><div className="text-right"><p className={medicine.low_stock ? "font-semibold text-red-700" : "font-semibold"}>{medicine.quantity} units</p><p className="text-xs text-muted">{medicine.low_stock ? "Below reorder level" : "In stock"}</p></div></div>
                <div className="mt-3 space-y-1 border-t border-line pt-3">{medicine.batches.map((batch) => <p key={batch.id} className={`text-xs ${batch.expiry_date <= new Date(Date.now() + 30 * 86400000).toISOString().slice(0, 10) ? "text-amber-700" : "text-muted"}`}>Batch {batch.batch_number} · {batch.quantity} · expires {batch.expiry_date}</p>)}</div>
              </article>
            ))}
          </div>
        )}
      </section>

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <h2 className="font-semibold">Pending prescription review</h2>
        {prescriptions.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No prescriptions are waiting for review.</p> : (
          <div className="mt-4 space-y-3">{prescriptions.map((prescription) => <article key={prescription.id} className="rounded-xl border border-line p-4">
            <div className="flex flex-wrap justify-between gap-2"><h3 className="font-medium">Prescription #{prescription.id} · Patient #{prescription.patient_id}</h3><span className="text-xs text-muted">{new Date(prescription.created_at).toLocaleString()}</span></div>
            <ul className="mt-3 space-y-1 text-sm">{prescription.items.map((item, index) => <li key={`${item.medicine_name}-${index}`}><strong>{item.medicine_name}</strong> · {item.dosage}, {item.schedule}, {item.duration}</li>)}</ul>
            {prescription.notes && <p className="mt-2 text-sm text-muted">{prescription.notes}</p>}
            <p className="mt-3 text-xs text-muted">Review is a professional check; it does not authorize dispensing or change the prescriber's instructions.</p>
            <div className="mt-3 flex gap-2"><button className="button-primary" onClick={() => void reviewPrescription(prescription.id, "verified")}>Verify</button><button className="button-secondary text-red-700" onClick={() => void reviewPrescription(prescription.id, "rejected")}>Reject</button></div>
          </article>)}</div>
        )}
      </section>
    </div>
  );
}
