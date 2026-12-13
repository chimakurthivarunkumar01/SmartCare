export type Role =
  | "super_admin"
  | "hospital_admin"
  | "doctor"
  | "nurse"
  | "receptionist"
  | "pharmacist"
  | "lab_technician"
  | "patient";

export interface User {
  id: number;
  email: string;
  full_name: string;
  role: Role;
  phone: string | null;
}

export interface Metric {
  label: string;
  value: number | string;
  detail: string;
}

export interface DashboardSummary {
  role: Role;
  greeting: string;
  metrics: Metric[];
  enabled_modules: string[];
  planned_modules: string[];
}

export type AppointmentStatus =
  | "scheduled"
  | "confirmed"
  | "checked_in"
  | "in_progress"
  | "completed"
  | "cancelled";

export interface QueueSummary {
  token: string;
  position: number;
  people_ahead: number;
  estimated_wait_minutes: number;
  estimate_note: string;
}

export interface Appointment {
  id: number;
  patient_id: number;
  patient_name: string;
  doctor_id: number;
  doctor_name: string;
  department: string;
  appointment_date: string;
  appointment_time: string;
  status: AppointmentStatus;
  reason: string | null;
  queue: QueueSummary | null;
}

export interface Doctor {
  id: number;
  full_name: string;
  department: string;
  specialization: string;
  consultation_minutes: number;
}

export interface PatientProfile {
  user_id: number;
  patient_number: string;
  full_name: string;
  email: string;
  phone: string | null;
  date_of_birth: string | null;
  gender: string | null;
  blood_group: string | null;
  allergies: string | null;
  conditions: string | null;
  emergency_contact_name: string | null;
  emergency_contact_phone: string | null;
  address: string | null;
}
