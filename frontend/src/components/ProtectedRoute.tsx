import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import type { Role } from "../types";

export function ProtectedRoute({ roles }: { roles?: Role[] }) {
  const { user, loading, error, refresh } = useAuth();
  if (loading) return <div className="grid min-h-screen place-items-center text-sm text-muted">Loading your secure workspace...</div>;
  if (error) {
    return (
      <main className="grid min-h-screen place-items-center bg-canvas p-6">
        <section className="max-w-md rounded-2xl bg-white p-8 text-center shadow-soft">
          <h1 className="text-xl font-semibold text-ink">Service unavailable</h1>
          <p className="mt-2 text-sm text-muted">{error}</p>
          <button className="button-primary mt-6" onClick={() => void refresh()}>Retry connection</button>
        </section>
      </main>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/app" replace />;
  return <Outlet />;
}
