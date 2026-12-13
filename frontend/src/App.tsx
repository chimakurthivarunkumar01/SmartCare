import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./components/AppShell";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { LoginPage } from "./pages/LoginPage";
import { DashboardPage } from "./pages/DashboardPage";
import { AppointmentsPage } from "./pages/AppointmentsPage";
import { PatientProfilePage } from "./pages/PatientProfilePage";
import { PatientsPage } from "./pages/PatientsPage";
import { SchedulePage } from "./pages/SchedulePage";
import { OperationsPage } from "./pages/OperationsPage";
import { PatientRecordsPage } from "./pages/PatientRecordsPage";
import { LaboratoryPage } from "./pages/LaboratoryPage";
import { PharmacyPage } from "./pages/PharmacyPage";
import { WardsPage } from "./pages/WardsPage";
import { BillingPage } from "./pages/BillingPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { NavigationPage } from "./pages/NavigationPage";
import type { Role } from "./types";

const appointmentRoles: Role[] = ["patient", "doctor", "receptionist", "hospital_admin", "super_admin"];
const directoryRoles: Role[] = ["doctor", "receptionist", "hospital_admin", "super_admin"];
const scheduleRoles: Role[] = ["doctor", "receptionist", "hospital_admin", "super_admin"];
const operationsRoles: Role[] = ["hospital_admin", "super_admin", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician"];
const laboratoryRoles: Role[] = ["patient", "doctor", "receptionist", "lab_technician", "hospital_admin", "super_admin"];
const pharmacyRoles: Role[] = ["pharmacist", "hospital_admin", "super_admin"];
const inpatientRoles: Role[] = ["patient", "doctor", "nurse", "receptionist", "pharmacist", "lab_technician", "hospital_admin", "super_admin"];
const billingRoles: Role[] = ["receptionist", "hospital_admin", "super_admin"];

function NotFound() {
  return (
    <div className="mx-auto max-w-xl rounded-2xl border border-line bg-white p-10 text-center shadow-soft">
      <p className="eyebrow">SmartCare AI</p>
      <h1 className="mt-3 text-2xl font-semibold">This page is not available</h1>
      <p className="mt-2 text-sm text-muted">The page may have moved or you may not have access to it.</p>
    </div>
  );
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<ProtectedRoute />}>
        <Route path="/app" element={<AppShell />}>
          <Route index element={<DashboardPage />} />
          <Route element={<ProtectedRoute roles={appointmentRoles} />}>
            <Route path="appointments" element={<AppointmentsPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={["patient"]} />}>
            <Route path="profile" element={<PatientProfilePage />} />
            <Route path="records" element={<PatientRecordsPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={directoryRoles} />}>
            <Route path="patients" element={<PatientsPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={scheduleRoles} />}>
            <Route path="schedule" element={<SchedulePage />} />
          </Route>
          <Route element={<ProtectedRoute roles={operationsRoles} />}>
            <Route path="operations" element={<OperationsPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={laboratoryRoles} />}>
            <Route path="laboratory" element={<LaboratoryPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={pharmacyRoles} />}>
            <Route path="pharmacy" element={<PharmacyPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={inpatientRoles} />}>
            <Route path="wards" element={<WardsPage />} />
          </Route>
          <Route element={<ProtectedRoute roles={billingRoles} />}>
            <Route path="billing" element={<BillingPage />} />
          </Route>
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="navigation" element={<NavigationPage />} />
          <Route path="*" element={<NotFound />} />
        </Route>
      </Route>
      <Route path="/" element={<Navigate to="/app" replace />} />
      <Route path="*" element={<NotFound />} />
    </Routes>
  );
}
