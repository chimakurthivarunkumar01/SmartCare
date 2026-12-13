import { useEffect, useState } from "react";
import { Bell, CheckCheck, RefreshCw } from "lucide-react";
import { api, getErrorMessage } from "../api";

interface NotificationItem {
  id: number;
  title: string;
  message: string;
  channel: string;
  delivery_status: string;
  read_at: string | null;
  created_at: string;
}

export function NotificationsPage() {
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const { data } = await api.get<NotificationItem[]>("/notifications/me", {
        params: { unread_only: unreadOnly || undefined },
      });
      setNotifications(data);
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { void load(); }, [unreadOnly]);

  async function markRead(notification: NotificationItem) {
    if (notification.read_at) return;
    setBusy(true);
    setError("");
    try {
      await api.patch(`/notifications/${notification.id}/read`);
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function markAllRead() {
    setBusy(true);
    setError("");
    try {
      await api.post("/notifications/read-all");
      await load();
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const unreadCount = notifications.filter((notification) => !notification.read_at).length;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="eyebrow text-brand">Your inbox</p>
          <h1 className="mt-2 text-2xl font-semibold sm:text-3xl">Notifications</h1>
          <p className="mt-1 text-sm text-muted">Appointment, billing, and claim updates for your account.</p>
        </div>
        <div className="flex gap-2">
          <button className="button-secondary" onClick={() => void load()} disabled={loading}><RefreshCw size={16} /> Refresh</button>
          <button className="button-primary" onClick={() => void markAllRead()} disabled={busy || unreadCount === 0}><CheckCheck size={16} /> Mark all read</button>
        </div>
      </header>

      {error && <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}
      <div className="flex items-center justify-between rounded-xl border border-line bg-white p-4">
        <p className="text-sm"><strong>{unreadCount}</strong> unread in this view</p>
        <label className="flex items-center gap-2 text-sm text-muted"><input type="checkbox" checked={unreadOnly} onChange={(event) => setUnreadOnly(event.target.checked)} /> Unread only</label>
      </div>

      {loading ? <div className="rounded-xl border border-line bg-white p-8 text-sm text-muted">Loading notifications...</div> : notifications.length === 0 ? (
        <div className="rounded-2xl border border-line bg-white p-10 text-center shadow-soft"><Bell className="mx-auto mb-3 text-muted" size={24} /><p className="font-medium">You’re all caught up</p><p className="mt-1 text-sm text-muted">New appointment and account updates will appear here.</p></div>
      ) : (
        <section className="space-y-3">{notifications.map((notification) => (
          <article key={notification.id} className={`rounded-2xl border bg-white p-5 shadow-soft ${notification.read_at ? "border-line" : "border-brand/40"}`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex gap-3">
                <span className={`mt-0.5 grid h-9 w-9 shrink-0 place-items-center rounded-xl ${notification.read_at ? "bg-canvas text-muted" : "bg-[#edf6f3] text-brand"}`}><Bell size={17} /></span>
                <div><h2 className="font-semibold">{notification.title}</h2><p className="mt-1 whitespace-pre-wrap text-sm text-muted">{notification.message}</p></div>
              </div>
              <div className="text-right"><time className="text-xs text-muted">{new Date(notification.created_at).toLocaleString()}</time><p className="mt-1 text-xs capitalize text-muted">{notification.channel.replace(/_/g, " ")} · {notification.delivery_status}</p></div>
            </div>
            {!notification.read_at && <button className="ml-12 mt-3 text-sm font-semibold text-brand disabled:opacity-50" onClick={() => void markRead(notification)} disabled={busy}>Mark as read</button>}
          </article>
        ))}</section>
      )}
      <p className="text-xs text-muted">Email and SMS notifications are not delivered by this development app; external-channel messages remain queued.</p>
    </div>
  );
}
