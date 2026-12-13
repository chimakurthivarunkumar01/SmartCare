import { useEffect, useState, type FormEvent } from "react";
import { ArrowRight, HeartPulse, ShieldCheck } from "lucide-react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { api, getErrorMessage } from "../api";
import { useLanguage } from "../i18n";

export function LoginPage() {
  const { user, login, register } = useAuth();
  const { language, setLanguage } = useLanguage();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [mode, setMode] = useState<"login" | "register" | "forgot" | "reset">("login");
  const [fullName, setFullName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [resetToken, setResetToken] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const token = searchParams.get("token");
    if (token) {
      setResetToken(token);
      setMode("reset");
    }
  }, [searchParams]);

  if (user) return <Navigate to="/app" replace />;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      if (mode === "forgot") {
        const { data } = await api.post<{ message: string }>("/auth/forgot-password", { email });
        setNotice(data.message);
        setMode("reset");
        setBusy(false);
        return;
      }
      if (mode === "reset") {
        const { data } = await api.post<{ message: string }>("/auth/reset-password", {
          token: resetToken,
          new_password: password,
        });
        setNotice(data.message);
        setPassword("");
        setResetToken("");
        setMode("login");
        setBusy(false);
        return;
      }
      if (mode === "login") {
        await login({ email, password });
      } else {
        await register({ email, password, full_name: fullName, phone: phone || undefined });
      }
      navigate("/app", { replace: true });
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="min-h-screen bg-white lg:grid lg:grid-cols-[1.05fr_.95fr]">
      <section className="relative hidden min-h-screen overflow-hidden bg-[#123e43] px-12 py-10 text-white lg:flex lg:flex-col lg:justify-between xl:px-20">
        <div className="absolute -right-32 -top-20 h-[480px] w-[480px] rounded-full border border-white/10" />
        <div className="absolute -right-12 top-12 h-[320px] w-[320px] rounded-full border border-white/10" />
        <div className="relative flex items-center gap-3">
          <span className="grid h-11 w-11 place-items-center rounded-xl bg-white/10"><HeartPulse size={24} /></span>
          <div><p className="text-lg font-bold">SmartCare <span className="text-[#9ce0d4]">AI</span></p><p className="text-xs text-white/60">Care, coordinated</p></div>
        </div>
        <div className="relative max-w-xl pb-16">
          <span className="rounded-full border border-white/20 px-3 py-1.5 text-xs font-medium text-[#b8e4de]">A calmer way to manage care</span>
          <h1 className="mt-7 text-5xl font-semibold leading-[1.12] tracking-tight xl:text-6xl">Better care starts with a clearer picture.</h1>
          <p className="mt-6 max-w-lg text-lg leading-8 text-white/70">Appointments, care teams and patient details—thoughtfully connected in one secure workspace.</p>
          <div className="mt-12 flex items-center gap-4 rounded-2xl border border-white/10 bg-white/[0.06] p-5">
            <span className="grid h-11 w-11 place-items-center rounded-xl bg-[#9ce0d4]/15 text-[#9ce0d4]"><ShieldCheck size={23} /></span>
            <div><p className="font-medium">Privacy comes first</p><p className="mt-1 text-sm text-white/60">Your role determines what you can see and do.</p></div>
          </div>
        </div>
        <p className="relative text-xs text-white/40">SmartCare AI · Hospital services portal</p>
      </section>

      <section className="flex min-h-screen flex-col px-5 py-6 sm:px-10 lg:px-14 xl:px-24">
        <div className="flex items-center justify-between lg:justify-end">
          <Link to="/" className="flex items-center gap-2 font-semibold text-ink lg:hidden"><HeartPulse className="text-brand" size={22} /> SmartCare AI</Link>
          <label className="sr-only" htmlFor="login-language">Language</label>
          <select id="login-language" value={language} onChange={(event) => setLanguage(event.target.value as "en" | "te")} className="rounded-lg border border-line bg-white px-3 py-2 text-sm text-muted">
            <option value="en">English</option><option value="te">తెలుగు</option>
          </select>
        </div>
        <div className="mx-auto my-auto w-full max-w-[420px] py-12">
          <p className="eyebrow">Your care workspace</p>
          <h2 className="mt-3 text-3xl font-semibold tracking-tight text-ink">
            {mode === "login" ? "Welcome back" : mode === "register" ? "Create your patient account" : mode === "forgot" ? "Reset your password" : "Choose a new password"}
          </h2>
          <p className="mt-2 text-sm leading-6 text-muted">
            {mode === "login" ? "Sign in with the account provided by your hospital." : "Create a secure account to manage your appointments and profile."}
          </p>

          {(mode === "login" || mode === "register") && (
            <div className="mt-8 grid grid-cols-2 rounded-xl bg-canvas p-1">
              <button type="button" onClick={() => { setMode("login"); setError(""); setNotice(""); }} className={`rounded-lg py-2.5 text-sm font-medium ${mode === "login" ? "bg-white text-ink shadow-sm" : "text-muted"}`}>Sign in</button>
              <button type="button" onClick={() => { setMode("register"); setError(""); setNotice(""); }} className={`rounded-lg py-2.5 text-sm font-medium ${mode === "register" ? "bg-white text-ink shadow-sm" : "text-muted"}`}>Patient registration</button>
            </div>
          )}

          <form onSubmit={submit} className="mt-7 space-y-4">
            {mode === "reset" && (
              <label className="field-label">Reset token<input className="field-input mt-2" value={resetToken} onChange={(event) => setResetToken(event.target.value)} minLength={1} required /></label>
            )}
            {mode === "register" && (
              <>
                <label className="field-label">Full name<input className="field-input mt-2" autoComplete="name" value={fullName} onChange={(event) => setFullName(event.target.value)} minLength={2} maxLength={160} required /></label>
                <label className="field-label">Phone <span className="font-normal text-muted">(optional)</span><input className="field-input mt-2" autoComplete="tel" value={phone} onChange={(event) => setPhone(event.target.value)} maxLength={32} /></label>
              </>
            )}
            {(mode === "login" || mode === "register" || mode === "forgot") && (
              <label className="field-label">Email address<input className="field-input mt-2" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
            )}
            {(mode === "login" || mode === "register" || mode === "reset") && (
              <label className="field-label">Password<input className="field-input mt-2" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={(event) => setPassword(event.target.value)} minLength={mode === "login" ? 1 : 12} maxLength={128} required />{mode !== "login" && <span className="mt-1 block text-xs font-normal text-muted">Use at least 12 characters.</span>}</label>
            )}
            {error && <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700">{error}</p>}
            {notice && <p role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-sm text-emerald-700">{notice}</p>}
            <button disabled={busy} className="button-primary mt-2 w-full justify-center py-3.5 disabled:cursor-not-allowed disabled:opacity-60">
              {busy ? "Please wait..." : mode === "login" ? "Sign in securely" : mode === "register" ? "Create account" : mode === "forgot" ? "Send reset instructions" : "Update password"}
              {!busy && <ArrowRight size={17} />}
            </button>
          </form>

          {mode === "login" && (
            <button type="button" className="mt-4 block w-full text-center text-sm font-medium text-brand" onClick={() => { setMode("forgot"); setError(""); setNotice(""); }}>
              Forgot password?
            </button>
          )}
          {(mode === "forgot" || mode === "reset") && (
            <button type="button" className="mt-4 block w-full text-center text-sm font-medium text-brand" onClick={() => { setMode("login"); setError(""); setNotice(""); }}>
              Back to sign in
            </button>
          )}

          <p className="mt-6 text-center text-xs leading-5 text-muted">Staff accounts are created by an authorized hospital administrator. Patient sign-up cannot grant staff access.</p>
          <p className="mt-10 text-center text-xs text-muted">Need help? Please contact your hospital reception team.</p>
        </div>
      </section>
    </main>
  );
}
