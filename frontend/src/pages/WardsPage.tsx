import { useEffect, useState, type FormEvent } from "react";
import { BedDouble, RefreshCw } from "lucide-react";
import { useAuth } from "../auth/AuthProvider";
import { api, getErrorMessage } from "../api";
import type { Role } from "../types";

interface Ward {
  id: number;
  name: string;
  department: string | null;
}

interface Bed {
  id: number;
  ward_id: number;
  ward_name: string;
  bed_number: string;
  status: string;
}

interface Admission {
  id: number;
  patient_id: number | null;
  patient_name: string;
  bed_id: number;
  bed_number: string;
  ward_name: string;
  reason: string;
  status: string;
  admitted_at: string;
  discharged_at: string | null;
}

interface DischargeRecord {
  id: number;
  admission_id: number;
  patient_id: number | null;
  patient_name: string;
  status: string;
  draft_summary: string | null;
  approved_summary: string | null;
  patient_instructions: string | null;
  follow_up_date: string | null;
  checklist: Record<string, string>;
}

const staffAdmissionRoles: Role[] = ["nurse", "doctor", "receptionist", "hospital_admin", "super_admin"];
const clearanceForRole: Partial<Record<Role, string>> = {
  nurse: "nurse",
  lab_technician: "lab",
  pharmacist: "pharmacy",
  receptionist: "billing",
};
const clearanceNames = ["doctor", "nurse", "lab", "pharmacy", "billing"];
const adminRoles: Role[] = ["hospital_admin", "super_admin"];

export function WardsPage() {
  const { user } = useAuth();
  const [wards, setWards] = useState<Ward[]>([]);
  const [beds, setBeds] = useState<Bed[]>([]);
  const [admissions, setAdmissions] = useState<Admission[]>([]);
  const [discharges, setDischarges] = useState<DischargeRecord[]>([]);
  const [wardName, setWardName] = useState("");
  const [department, setDepartment] = useState("");
  const [selectedWard, setSelectedWard] = useState("");
  const [bedNumber, setBedNumber] = useState("");
  const [patientId, setPatientId] = useState("");
  const [selectedBed, setSelectedBed] = useState("");
  const [reason, setReason] = useState("");
  const [approvals, setApprovals] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const role = user?.role;
  const isPatient = role === "patient";
  const isClearanceOnly = role === "lab_technician" || role === "pharmacist";

  async function load() {
    setLoading(true);
    setError("");
    try {
      const dischargeRequest = api.get<DischargeRecord[]>("/discharge");
      if (isPatient) {
        const [admissionResponse, dischargeResponse] = await Promise.all([
          api.get<Admission[]>("/admissions"),
          dischargeRequest,
        ]);
        setAdmissions(admissionResponse.data);
        setDischarges(dischargeResponse.data);
      } else if (isClearanceOnly) {
        const { data } = await dischargeRequest;
        setDischarges(data);
      } else {
        const [wardResponse, bedResponse, admissionResponse, dischargeResponse] = await Promise.all([
          api.get<Ward[]>("/wards"),
          api.get<Bed[]>("/beds"),
          api.get<Admission[]>("/admissions"),
          dischargeRequest,
        ]);
        setWards(wardResponse.data);
        setBeds(bedResponse.data);
        setAdmissions(admissionResponse.data);
        setDischarges(dischargeResponse.data);
        if (!wardResponse.data.some((ward) => String(ward.id) === selectedWard)) {
          setSelectedWard(String(wardResponse.data[0]?.id ?? ""));
        }
        const availableBeds = bedResponse.data.filter((bed) => bed.status === "available");
        if (!availableBeds.some((bed) => String(bed.id) === selectedBed)) {
          setSelectedBed(String(availableBeds[0]?.id ?? ""));
        }
      }
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [role]);

  async function runAction(action: () => Promise<unknown>, successMessage: string): Promise<boolean> {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(successMessage);
      await load();
      return true;
    } catch (reason) {
      setError(getErrorMessage(reason));
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function createWard(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const succeeded = await runAction(
      () => api.post("/wards", { name: wardName, department: department || null }),
      "Ward created.",
    );
    if (succeeded) {
      setWardName("");
      setDepartment("");
    }
  }

  async function createBed(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const succeeded = await runAction(
      () => api.post("/beds", { ward_id: Number(selectedWard), bed_number: bedNumber }),
      "Bed added.",
    );
    if (succeeded) setBedNumber("");
  }

  async function createAdmission(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const succeeded = await runAction(
      () => api.post("/admissions", {
        patient_id: Number(patientId),
        bed_id: Number(selectedBed),
        reason,
      }),
      "Admission created and bed reserved.",
    );
    if (succeeded) {
      setPatientId("");
      setReason("");
    }
  }

  function canCompleteClearance(clearance: string) {
    return adminRoles.includes(role as Role) || clearanceForRole[role as Role] === clearance;
  }

  return (
    <div className="space-y-6">
      <header className="flex items-end justify-between gap-3">
        <div>
          <p className="eyebrow text-brand">{isPatient ? "Your care" : "Inpatient care"}</p>
          <h1 className="mt-2 text-2xl font-semibold sm:text-3xl">{isPatient ? "Admissions and discharge" : "Wards and discharge coordination"}</h1>
          <p className="mt-1 text-sm text-muted">
            {isPatient ? "View your admission and doctor-approved discharge instructions." : "Manage bed occupancy and complete required discharge checks."}
          </p>
        </div>
        <button className="button-secondary" onClick={() => void load()} disabled={loading}><RefreshCw size={16} /> Refresh</button>
      </header>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">{notice}</div>}

      {!isPatient && !isClearanceOnly && (
        <section className="grid gap-5 xl:grid-cols-2">
          {role && adminRoles.includes(role) && (
            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <h2 className="font-semibold">Create a ward</h2>
              <form onSubmit={(event) => void createWard(event)} className="mt-4 grid gap-3 sm:grid-cols-2">
                <label className="field-label">Ward name<input className="field-input mt-2" value={wardName} onChange={(event) => setWardName(event.target.value)} required maxLength={120} /></label>
                <label className="field-label">Department (optional)<input className="field-input mt-2" value={department} onChange={(event) => setDepartment(event.target.value)} maxLength={120} /></label>
                <button className="button-primary sm:col-span-2" disabled={busy}>Create ward</button>
              </form>
            </article>
          )}
          {["nurse", "receptionist", ...adminRoles].includes(role ?? "") && (
            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <h2 className="font-semibold">Add a bed</h2>
              <form onSubmit={(event) => void createBed(event)} className="mt-4 grid gap-3 sm:grid-cols-2">
                <label className="field-label">Ward<select className="field-input mt-2" value={selectedWard} onChange={(event) => setSelectedWard(event.target.value)} required><option value="">Select ward</option>{wards.map((ward) => <option key={ward.id} value={ward.id}>{ward.name}</option>)}</select></label>
                <label className="field-label">Bed number<input className="field-input mt-2" value={bedNumber} onChange={(event) => setBedNumber(event.target.value)} required maxLength={32} /></label>
                <button className="button-primary sm:col-span-2" disabled={busy || wards.length === 0}>Add bed</button>
              </form>
            </article>
          )}
          {role && staffAdmissionRoles.includes(role) && (
            <article className="rounded-2xl border border-line bg-white p-5 shadow-soft xl:col-span-2">
              <h2 className="font-semibold">Admit a patient</h2>
              <form onSubmit={(event) => void createAdmission(event)} className="mt-4 grid gap-3 sm:grid-cols-3">
                <label className="field-label">Patient ID<input className="field-input mt-2" type="number" min="1" value={patientId} onChange={(event) => setPatientId(event.target.value)} required /></label>
                <label className="field-label">Available bed<select className="field-input mt-2" value={selectedBed} onChange={(event) => setSelectedBed(event.target.value)} required><option value="">Select bed</option>{beds.filter((bed) => bed.status === "available").map((bed) => <option key={bed.id} value={bed.id}>{bed.ward_name} · {bed.bed_number}</option>)}</select></label>
                <label className="field-label">Admission reason<input className="field-input mt-2" value={reason} onChange={(event) => setReason(event.target.value)} required maxLength={4000} /></label>
                <button className="button-primary sm:col-span-3" disabled={busy || beds.every((bed) => bed.status !== "available")}>Create admission</button>
              </form>
            </article>
          )}
        </section>
      )}

      {!isPatient && !isClearanceOnly && (
        <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <div className="flex items-center gap-2"><BedDouble size={19} className="text-brand" /><h2 className="font-semibold">Bed availability</h2></div>
          {beds.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No beds are configured yet.</p> : (
            <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {beds.map((bed) => (
                <article key={bed.id} className="flex items-center justify-between gap-3 rounded-xl border border-line p-4">
                  <div><h3 className="font-medium">{bed.ward_name} · {bed.bed_number}</h3><p className="text-xs capitalize text-muted">{bed.status}</p></div>
                  {bed.status === "cleaning" && ["nurse", "receptionist", ...adminRoles].includes(role ?? "") && (
                    <button className="button-secondary text-xs" disabled={busy} onClick={() => void runAction(() => api.patch(`/beds/${bed.id}/status`, { status: "available" }), "Bed marked available.")}>Mark clean</button>
                  )}
                </article>
              ))}
            </div>
          )}
        </section>
      )}

      {!isClearanceOnly && (
        <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
          <h2 className="font-semibold">{isPatient ? "Your admissions" : "Admissions"}</h2>
          {loading ? <p className="mt-4 text-sm text-muted">Loading admissions...</p> : admissions.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No admissions to show.</p> : (
            <div className="mt-4 space-y-3">{admissions.map((admission) => {
              const discharge = discharges.find((item) => item.admission_id === admission.id);
              return (
                <article key={admission.id} className="rounded-xl border border-line p-4">
                  <div className="flex flex-wrap justify-between gap-2"><h3 className="font-semibold">{admission.patient_name} · {admission.ward_name} / {admission.bed_number}</h3><span className="text-xs capitalize text-muted">{admission.status}</span></div>
                  <p className="mt-1 text-sm text-muted">{admission.reason}</p>
                  <p className="mt-1 text-xs text-muted">Admitted {new Date(admission.admitted_at).toLocaleString()}</p>
                  {!isPatient && admission.status === "active" && ["doctor", "nurse", ...adminRoles].includes(role ?? "") && (
                    <button className="button-secondary mt-3" disabled={busy} onClick={() => void runAction(() => api.post("/discharge", { admission_id: admission.id }), "Discharge review requested.")}>Request discharge</button>
                  )}
                  {discharge && (
                    <div className="mt-4 rounded-lg bg-canvas p-4">
                      <div className="flex flex-wrap justify-between gap-2"><h4 className="text-sm font-semibold">Discharge review</h4><span className="text-xs capitalize text-muted">{discharge.status.replace(/_/g, " ")}</span></div>
                      {discharge.approved_summary && <p className="mt-2 whitespace-pre-wrap text-sm">{discharge.approved_summary}</p>}
                      {discharge.patient_instructions && <p className="mt-2 text-sm"><strong>Instructions:</strong> {discharge.patient_instructions}</p>}
                      {discharge.follow_up_date && <p className="mt-1 text-sm"><strong>Follow-up:</strong> {discharge.follow_up_date}</p>}
                    </div>
                  )}
                </article>
              );
            })}</div>
          )}
        </section>
      )}

      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft">
        <h2 className="font-semibold">Discharge clearance queue</h2>
        {loading ? <p className="mt-4 text-sm text-muted">Loading discharge records...</p> : discharges.length === 0 ? <p className="mt-4 rounded-lg bg-canvas p-4 text-sm text-muted">No discharge records need review.</p> : (
          <div className="mt-4 space-y-4">{discharges.map((record) => (
            <article key={record.id} className="rounded-xl border border-line p-4">
              <div className="flex flex-wrap justify-between gap-2"><h3 className="font-semibold">{record.patient_name} · Discharge #{record.id}</h3><span className="text-xs capitalize text-muted">{record.status.replace(/_/g, " ")}</span></div>
              {record.draft_summary && !isPatient && role !== "pharmacist" && role !== "lab_technician" && <p className="mt-2 whitespace-pre-wrap text-sm text-muted">{record.draft_summary}</p>}

              {role === "doctor" && record.status !== "completed" && !record.approved_summary && (
                <form onSubmit={(event) => { event.preventDefault(); void runAction(() => api.patch(`/discharge/${record.id}/approve`, { approved_summary: approvals[record.id] ?? "" }), "Doctor approval saved."); }} className="mt-3 space-y-2">
                  <label className="field-label">Doctor-approved summary<textarea className="field-input mt-2 min-h-24" value={approvals[record.id] ?? ""} onChange={(event) => setApprovals((current) => ({ ...current, [record.id]: event.target.value }))} required minLength={5} maxLength={20000} /></label>
                  <button className="button-primary" disabled={busy}>Approve discharge summary</button>
                </form>
              )}

              <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
                {clearanceNames.map((name) => {
                  const complete = record.checklist[name] === "complete";
                  return (
                    <div key={name} className="rounded-lg bg-canvas p-3 text-sm">
                      <p className="font-medium capitalize">{name}: <span className={complete ? "text-emerald-700" : "text-amber-700"}>{complete ? "Complete" : "Pending"}</span></p>
                      {!complete && canCompleteClearance(name) && record.status !== "completed" && (
                        <button className="mt-2 text-xs font-semibold text-brand disabled:opacity-50" disabled={busy} onClick={() => void runAction(() => api.patch(`/discharge/${record.id}/clearance`, { clearance: name, status: "complete" }), `${name} clearance recorded.`)}>Complete check</button>
                      )}
                    </div>
                  );
                })}
              </div>
              {!isPatient && record.status !== "completed" && role && (role === "doctor" || adminRoles.includes(role)) && (
                <button className="button-primary mt-4" disabled={busy} onClick={() => void runAction(() => api.post(`/discharge/${record.id}/complete`), "Discharge completed; bed moved to cleaning.")}>Complete discharge</button>
              )}
            </article>
          ))}</div>
        )}
      </section>
    </div>
  );
}
