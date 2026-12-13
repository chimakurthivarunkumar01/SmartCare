import { useEffect, useState, type FormEvent } from "react";
import { CalendarClock, Plus } from "lucide-react";
import { api, getErrorMessage } from "../api";
import { useAuth } from "../auth/AuthProvider";
import type { Doctor } from "../types";

interface Schedule {
  id: number;
  doctor_id: number;
  weekday: number;
  start_time: string;
  end_time: string;
  is_active: boolean;
}

const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const isStaffScheduler = (role?: string) => ["super_admin", "hospital_admin", "receptionist"].includes(role ?? "");

export function SchedulePage() {
  const { user } = useAuth();
  const [doctors, setDoctors] = useState<Doctor[]>([]);
  const [schedules, setSchedules] = useState<Schedule[]>([]);
  const [doctorId, setDoctorId] = useState("");
  const [weekday, setWeekday] = useState("0");
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("17:00");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  async function loadSchedules() {
    if (isStaffScheduler(user?.role) && doctorId) {
      const { data } = await api.get<Schedule[]>(`/doctors/${doctorId}/schedules`);
      setSchedules(data);
    } else if (user?.role === "doctor") {
      const { data } = await api.get<Schedule[]>("/doctors/me/schedules");
      setSchedules(data);
    }
  }

  useEffect(() => {
    if (isStaffScheduler(user?.role)) {
      void api.get<Doctor[]>("/doctors").then(({ data }) => {
        setDoctors(data);
        if (data.length) setDoctorId(String(data[0].id));
      }).catch((reason: unknown) => setError(getErrorMessage(reason)));
    } else {
      void loadSchedules().catch((reason: unknown) => setError(getErrorMessage(reason)));
    }
  }, []);

  useEffect(() => {
    if (isStaffScheduler(user?.role) && doctorId) void loadSchedules().catch((reason: unknown) => setError(getErrorMessage(reason)));
  }, [doctorId]);

  async function addSchedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");
    try {
      await api.post("/doctors/me/schedules", {
        doctor_id: isStaffScheduler(user?.role) ? Number(doctorId) : undefined,
        weekday: Number(weekday),
        start_time: startTime,
        end_time: endTime,
      });
      setSuccess("Availability saved.");
      await loadSchedules();
    } catch (reason) {
      setError(getErrorMessage(reason));
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div><p className="eyebrow text-brand">Clinic hours</p><h1 className="mt-2 text-2xl font-semibold">Doctor availability</h1><p className="mt-1 text-sm text-muted">Set recurring hours used to offer appointment slots.</p></div>
      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {success && <div role="status" className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">{success}</div>}
      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-6">
        <div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-[#edf6f3] text-brand"><Plus size={19} /></span><div><h2 className="font-semibold">Add weekly availability</h2><p className="mt-1 text-sm text-muted">New appointment slots use the configured consultation length.</p></div></div>
        <form onSubmit={addSchedule} className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {isStaffScheduler(user?.role) && <label className="field-label">Doctor<select className="field-input mt-2" value={doctorId} onChange={(event) => setDoctorId(event.target.value)} required><option value="">Select doctor</option>{doctors.map((doctor) => <option key={doctor.id} value={doctor.id}>{doctor.full_name}</option>)}</select></label>}
          <label className="field-label">Day<select className="field-input mt-2" value={weekday} onChange={(event) => setWeekday(event.target.value)}>{weekdays.map((day, index) => <option key={day} value={index}>{day}</option>)}</select></label>
          <label className="field-label">Start time<input className="field-input mt-2" type="time" value={startTime} onChange={(event) => setStartTime(event.target.value)} required /></label>
          <label className="field-label">End time<input className="field-input mt-2" type="time" value={endTime} onChange={(event) => setEndTime(event.target.value)} required /></label>
          <div className="sm:col-span-2 xl:col-span-4"><button className="button-primary"><Plus size={16} /> Save availability</button></div>
        </form>
      </section>
      <section className="rounded-2xl border border-line bg-white p-5 shadow-soft md:p-6">
        <div className="flex items-center gap-3"><CalendarClock className="text-brand" size={20} /><div><h2 className="font-semibold">Saved schedule</h2><p className="mt-1 text-sm text-muted">Appointment slots are generated from these hours.</p></div></div>
        {schedules.length === 0 ? <p className="mt-5 rounded-xl border border-dashed border-line p-6 text-center text-sm text-muted">No availability has been set.</p> : <div className="mt-5 divide-y divide-line">{schedules.map((schedule) => <div key={schedule.id} className="flex items-center justify-between py-3 text-sm"><span className="font-medium">{weekdays[schedule.weekday]}</span><span className="text-muted">{schedule.start_time.slice(0, 5)} – {schedule.end_time.slice(0, 5)}</span></div>)}</div>}
      </section>
    </div>
  );
}
