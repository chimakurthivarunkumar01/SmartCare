import { useEffect, useState } from "react";
import { Search, UserRound } from "lucide-react";
import { api, getErrorMessage } from "../api";
import type { PatientProfile } from "../types";

export function PatientsPage() {
  const [query, setQuery] = useState("");
  const [patients, setPatients] = useState<PatientProfile[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function search(searchTerm: string) {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get<PatientProfile[]>("/patients", { params: { q: searchTerm || undefined } });
      setPatients(data);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void search(""); }, []);

  return (
    <div className="space-y-6">
      <div><p className="eyebrow text-brand">Care directory</p><h1 className="mt-2 text-2xl font-semibold">Patients</h1><p className="mt-1 text-sm text-muted">Access is limited to authorized staff and existing care relationships.</p></div>
      <form onSubmit={(event) => { event.preventDefault(); void search(query); }} className="flex max-w-xl gap-2">
        <label className="sr-only" htmlFor="patient-search">Search patients</label>
        <div className="relative flex-1"><Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" size={17} /><input id="patient-search" className="field-input pl-10" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search name, email or patient ID" /></div>
        <button className="button-primary">Search</button>
      </form>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {loading ? <div className="rounded-xl border border-line bg-white p-6 text-sm text-muted">Searching records...</div> : (
        <div className="overflow-hidden rounded-2xl border border-line bg-white shadow-soft">
          {patients.length === 0 ? <div className="p-10 text-center text-sm text-muted"><UserRound className="mx-auto mb-3 text-muted" size={24} />No matching patient records.</div> : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[760px] text-left text-sm">
                <thead className="bg-canvas text-xs uppercase tracking-wide text-muted"><tr><th className="px-5 py-3">Patient</th><th className="px-5 py-3">Patient ID</th><th className="px-5 py-3">Contact</th><th className="px-5 py-3">Allergies</th><th className="px-5 py-3">Conditions</th></tr></thead>
                <tbody className="divide-y divide-line">{patients.map((patient) => <tr key={patient.user_id} className="align-top"><td className="px-5 py-4 font-medium">{patient.full_name}</td><td className="px-5 py-4 text-muted">{patient.patient_number}</td><td className="px-5 py-4 text-muted">{patient.email}<br />{patient.phone ?? "No phone"}</td><td className="max-w-48 px-5 py-4 text-muted">{patient.allergies || "Not recorded"}</td><td className="max-w-48 px-5 py-4 text-muted">{patient.conditions || "Not recorded"}</td></tr>)}</tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
