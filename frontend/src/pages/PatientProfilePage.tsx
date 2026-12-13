import { useEffect, useState, type FormEvent } from "react";
import { Save } from "lucide-react";
import { api, getErrorMessage } from "../api";
import { useLanguage } from "../i18n";
import type { PatientProfile } from "../types";

type ProfileForm = Omit<PatientProfile, "user_id" | "patient_number" | "full_name" | "email" | "phone">;
const empty: ProfileForm = {
  date_of_birth: null,
  gender: null,
  blood_group: null,
  allergies: null,
  conditions: null,
  emergency_contact_name: null,
  emergency_contact_phone: null,
  address: null,
};

export function PatientProfilePage() {
  const { t } = useLanguage();
  const [profile, setProfile] = useState<PatientProfile | null>(null);
  const [form, setForm] = useState<ProfileForm>(empty);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [phone, setPhone] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    void api.get<PatientProfile>("/patients/me").then(({ data }) => {
      setProfile(data);
      setPhone(data.phone ?? "");
      setForm({
        date_of_birth: data.date_of_birth,
        gender: data.gender,
        blood_group: data.blood_group,
        allergies: data.allergies,
        conditions: data.conditions,
        emergency_contact_name: data.emergency_contact_name,
        emergency_contact_phone: data.emergency_contact_phone,
        address: data.address,
      });
    }).catch((reason: unknown) => setError(getErrorMessage(reason)));
  }, []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const { data } = await api.patch<PatientProfile>("/patients/me", form);
      await api.patch("/auth/me", { phone });
      setProfile({ ...data, phone });
      setSuccess("Your profile has been updated.");
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  function setField<K extends keyof ProfileForm>(key: K, value: ProfileForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  if (!profile && !error) return <div className="rounded-xl border border-line bg-white p-8 text-sm text-muted">{t("loading")}</div>;
  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div><p className="eyebrow text-brand">Personal details</p><h1 className="mt-2 text-2xl font-semibold">{t("profile")}</h1><p className="mt-1 text-sm text-muted">Only you can edit this profile. Clinical history is not changed here.</p></div>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {success && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{success}</div>}
      {profile && (
        <form onSubmit={save} className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-7">
          <div className="flex flex-col justify-between gap-3 border-b border-line pb-5 sm:flex-row sm:items-center"><div><h2 className="font-semibold">{profile.full_name}</h2><p className="mt-1 text-sm text-muted">{profile.email} · Patient ID {profile.patient_number}</p></div><span className="rounded-full bg-[#edf6f3] px-3 py-1.5 text-xs font-medium text-brand">Verified account</span></div>
          <div className="mt-6 grid gap-4 sm:grid-cols-2">
            <label className="field-label">Date of birth<input className="field-input mt-2" type="date" value={form.date_of_birth ?? ""} onChange={(event) => setField("date_of_birth", event.target.value || null)} /></label>
            <label className="field-label">Gender<input className="field-input mt-2" value={form.gender ?? ""} onChange={(event) => setField("gender", event.target.value || null)} maxLength={40} /></label>
            <label className="field-label">Blood group<input className="field-input mt-2" value={form.blood_group ?? ""} onChange={(event) => setField("blood_group", event.target.value || null)} maxLength={8} /></label>
            <label className="field-label">Phone<input className="field-input mt-2" value={phone} onChange={(event) => setPhone(event.target.value)} maxLength={32} /></label>
            <label className="field-label sm:col-span-2">Allergies<textarea className="field-input mt-2 min-h-20" value={form.allergies ?? ""} onChange={(event) => setField("allergies", event.target.value || null)} maxLength={2000} placeholder="List known allergies, or leave blank if unknown." /></label>
            <label className="field-label sm:col-span-2">Existing conditions<textarea className="field-input mt-2 min-h-20" value={form.conditions ?? ""} onChange={(event) => setField("conditions", event.target.value || null)} maxLength={2000} /></label>
            <label className="field-label">Emergency contact name<input className="field-input mt-2" value={form.emergency_contact_name ?? ""} onChange={(event) => setField("emergency_contact_name", event.target.value || null)} maxLength={160} /></label>
            <label className="field-label">Emergency contact phone<input className="field-input mt-2" value={form.emergency_contact_phone ?? ""} onChange={(event) => setField("emergency_contact_phone", event.target.value || null)} maxLength={32} /></label>
            <label className="field-label sm:col-span-2">Address<textarea className="field-input mt-2 min-h-20" value={form.address ?? ""} onChange={(event) => setField("address", event.target.value || null)} maxLength={500} /></label>
          </div>
          <div className="mt-6 flex justify-end"><button disabled={busy} className="button-primary disabled:opacity-50"><Save size={16} /> {busy ? "Saving..." : t("save")}</button></div>
        </form>
      )}
    </div>
  );
}
