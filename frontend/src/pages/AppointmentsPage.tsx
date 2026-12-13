import { useEffect, useMemo, useState, type FormEvent } from "react";
import { CalendarDays, Check, Clock3, Plus, RefreshCw, X } from "lucide-react";
import { api, getErrorMessage } from "../api";
import { useAuth } from "../auth/AuthProvider";
import { useLanguage } from "../i18n";
import type { Appointment, AppointmentStatus, Doctor } from "../types";

const today = new Date();
const todayString = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;

const statusClass: Record<AppointmentStatus, string> = {
  scheduled: "bg-blue-50 text-blue-700",
  confirmed: "bg-emerald-50 text-emerald-700",
  checked_in: "bg-violet-50 text-violet-700",
  in_progress: "bg-amber-50 text-amber-700",
  completed: "bg-slate-100 text-slate-600",
  cancelled: "bg-red-50 text-red-700",
};

function formatTime(value: string) {
  const [hour, minute] = value.slice(0, 5).split(":").map(Number);
  return new Date(2000, 0, 1, hour, minute).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function AppointmentsPage() {
  const { user } = useAuth();
  const { t } = useLanguage();
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [availableSlots, setAvailableSlots] = useState<string[]>([]);
  const [doctorId, setDoctorId] = useState("");
  const [appointmentDate, setAppointmentDate] = useState(todayString);
  const [appointmentTime, setAppointmentTime] = useState("");
  const [patientId, setPatientId] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [reschedulingId, setReschedulingId] = useState<number | null>(null);
  const [rescheduleDate, setRescheduleDate] = useState(todayString);
  const [rescheduleTime, setRescheduleTime] = useState("");

  const isPatient = user?.role === "patient";
  const canBook = ["patient", "receptionist", "hospital_admin", "super_admin"].includes(user?.role ?? "");

  async function loadAppointments() {
    const { data } = await api.get<Appointment[]>("/appointments");
    setAppointments(data);
  }

  useEffect(() => {
    void loadAppointments().catch((reason: unknown) => setError(getErrorMessage(reason)));
    if (canBook) void api.get<Doctor[]>("/doctors").then(({ data }) => setDoctors(data)).catch((reason: unknown) => setError(getErrorMessage(reason)));
  }, []);

  useEffect(() => {
    setAvailableSlots([]);
    setAppointmentTime("");
    if (!doctorId || !appointmentDate) return;
    void api.get<{ slots: string[] }>(`/doctors/${doctorId}/availability`, { params: { date: appointmentDate } })
      .then(({ data }) => setAvailableSlots(data.slots))
      .catch((reason: unknown) => setError(getErrorMessage(reason)));
  }, [doctorId, appointmentDate]);

  async function createAppointment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!doctorId || !appointmentTime) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await api.post("/appointments", {
        doctor_id: Number(doctorId),
        appointment_date: appointmentDate,
        appointment_time: appointmentTime,
        reason: reason || undefined,
        ...(!isPatient ? { patient_id: Number(patientId) } : {}),
      });
      setSuccess("Appointment booked. Your queue token is ready.");
      setReason("");
      setPatientId("");
      await loadAppointments();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function updateStatus(id: number, status: AppointmentStatus) {
    setError("");
    try {
      await api.patch(`/appointments/${id}/status`, { status });
      await loadAppointments();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  async function reschedule(id: number) {
    setError("");
    try {
      await api.post(`/appointments/${id}/reschedule`, {
        appointment_date: rescheduleDate,
        appointment_time: rescheduleTime,
      });
      setReschedulingId(null);
      await loadAppointments();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  const sortedAppointments = useMemo(
    () => [...appointments].sort((a, b) => `${a.appointment_date} ${a.appointment_time}`.localeCompare(`${b.appointment_date} ${b.appointment_time}`)),
    [appointments],
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div><p className="eyebrow text-brand">Care calendar</p><h1 className="mt-2 text-2xl font-semibold tracking-tight">{t("appointments")}</h1><p className="mt-1 text-sm text-muted">Manage visits and see queue details.</p></div>
        <button className="button-secondary" onClick={() => void loadAppointments()}><RefreshCw size={15} /> Refresh</button>
      </div>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {success && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{success}</div>}

      {canBook && (
        <section className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-6">
          <div className="flex items-start gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-[#edf6f3] text-brand"><Plus size={19} /></span><div><h2 className="font-semibold">{t("bookVisit")}</h2><p className="mt-1 text-sm text-muted">{isPatient ? "Choose an available specialist and time." : "Book for a registered patient using their patient account ID."}</p></div></div>
          <form onSubmit={createAppointment} className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-5">
            {!isPatient && <label className="field-label">Patient account ID<input className="field-input mt-2" type="number" min="1" value={patientId} onChange={(event) => setPatientId(event.target.value)} required /></label>}
            <label className="field-label">Doctor<select className="field-input mt-2" value={doctorId} onChange={(event) => setDoctorId(event.target.value)} required><option value="">Select doctor</option>{doctors.map((doctor) => <option key={doctor.id} value={doctor.id}>Dr. {doctor.full_name} · {doctor.specialization}</option>)}</select></label>
            <label className="field-label">Date<input className="field-input mt-2" type="date" min={todayString} value={appointmentDate} onChange={(event) => setAppointmentDate(event.target.value)} required /></label>
            <label className="field-label">Available time<select className="field-input mt-2" value={appointmentTime} onChange={(event) => setAppointmentTime(event.target.value)} required disabled={!availableSlots.length}><option value="">{availableSlots.length ? "Select a slot" : "No available slots"}</option>{availableSlots.map((slot) => <option key={slot} value={slot}>{formatTime(slot)}</option>)}</select></label>
            <label className="field-label">Reason <span className="font-normal text-muted">(optional)</span><input className="field-input mt-2" value={reason} onChange={(event) => setReason(event.target.value)} maxLength={1000} /></label>
            <div className="md:col-span-2 xl:col-span-5"><button disabled={busy || !availableSlots.length} className="button-primary disabled:opacity-50">{busy ? "Booking..." : "Confirm appointment"} <CalendarDays size={16} /></button></div>
          </form>
          {!doctors.length && <p className="mt-4 text-sm text-muted">No doctors are available yet. Ask an administrator to add doctors and schedules.</p>}
        </section>
      )}

      <section className="space-y-3">
        <div className="flex items-center justify-between"><h2 className="font-semibold">Visit history</h2><span className="text-xs text-muted">{appointments.length} records</span></div>
        {sortedAppointments.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line bg-white px-6 py-12 text-center">
            <span className="mx-auto grid h-12 w-12 place-items-center rounded-2xl bg-canvas text-muted"><CalendarDays size={22} /></span>
            <h3 className="mt-4 font-medium">{t("noAppointments")}</h3>
            <p className="mt-1 text-sm text-muted">When a visit is booked, it will appear here.</p>
          </div>
        ) : sortedAppointments.map((appointment) => {
          const canCancel = isPatient && ["scheduled", "confirmed"].includes(appointment.status);
          const canReschedule = ["patient", "receptionist", "hospital_admin", "super_admin"].includes(user?.role ?? "") && ["scheduled", "confirmed"].includes(appointment.status);
          const isDoctor = user?.role === "doctor";
          return (
            <article key={appointment.id} className="rounded-2xl border border-line bg-white p-5 shadow-soft">
              <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
                <div className="flex items-start gap-4">
                  <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-canvas text-brand"><CalendarDays size={19} /></span>
                  <div><div className="flex flex-wrap items-center gap-2"><h3 className="font-semibold">{isPatient ? `Dr. ${appointment.doctor_name}` : appointment.patient_name}</h3><span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold capitalize ${statusClass[appointment.status]}`}>{appointment.status.replace(/_/g, " ")}</span></div>
                    <p className="mt-1 text-sm text-muted">{appointment.department} · {appointment.appointment_date} at {formatTime(appointment.appointment_time)}</p>
                    {appointment.reason && <p className="mt-2 text-sm text-muted">{appointment.reason}</p>}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2 md:justify-end">
                  {appointment.queue && <span className="rounded-lg bg-[#edf6f3] px-3 py-2 text-xs font-semibold text-brand">{appointment.queue.token} · queue #{appointment.queue.position}</span>}
                  {canCancel && <button className="button-secondary !px-3 !py-2 text-xs" onClick={() => void updateStatus(appointment.id, "cancelled")}><X size={14} /> Cancel</button>}
                  {canReschedule && <button className="button-secondary !px-3 !py-2 text-xs" onClick={() => { setReschedulingId(reschedulingId === appointment.id ? null : appointment.id); setRescheduleDate(appointment.appointment_date); setRescheduleTime(appointment.appointment_time.slice(0, 5)); }}><Clock3 size={14} /> Reschedule</button>}
                  {isDoctor && appointment.status === "scheduled" && <button className="button-primary !px-3 !py-2 text-xs" onClick={() => void updateStatus(appointment.id, "confirmed")}><Check size={14} /> Confirm</button>}
                  {isDoctor && appointment.status === "confirmed" && <button className="button-primary !px-3 !py-2 text-xs" onClick={() => void updateStatus(appointment.id, "checked_in")}>Check in</button>}
                  {isDoctor && appointment.status === "checked_in" && <button className="button-primary !px-3 !py-2 text-xs" onClick={() => void updateStatus(appointment.id, "in_progress")}>Start visit</button>}
                  {isDoctor && appointment.status === "in_progress" && <button className="button-primary !px-3 !py-2 text-xs" onClick={() => void updateStatus(appointment.id, "completed")}>Complete</button>}
                </div>
              </div>
              {reschedulingId === appointment.id && (
                <div className="mt-5 flex flex-col gap-3 border-t border-line pt-4 sm:flex-row sm:items-end">
                  <label className="field-label">New date<input className="field-input mt-2" type="date" min={todayString} value={rescheduleDate} onChange={(event) => setRescheduleDate(event.target.value)} /></label>
                  <label className="field-label">New time<input className="field-input mt-2" type="time" value={rescheduleTime} onChange={(event) => setRescheduleTime(event.target.value)} /></label>
                  <button disabled={!rescheduleDate || !rescheduleTime} className="button-primary disabled:opacity-50" onClick={() => void reschedule(appointment.id)}>Save new time</button>
                </div>
              )}
              {appointment.queue && isPatient && <p className="mt-4 border-t border-line pt-3 text-xs text-muted">{appointment.queue.estimate_note}</p>}
            </article>
          );
        })}
      </section>
    </div>
  );
}
