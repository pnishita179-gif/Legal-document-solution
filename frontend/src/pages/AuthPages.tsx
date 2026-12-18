import { useState, type ReactNode } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { CheckCircle2, GitCompare, MessageSquareText, Scale, ShieldCheck } from "lucide-react";
import { Button, Field, Input } from "@/components/ui";
import { useAuth } from "@/services/auth";
import { api } from "@/services/api";

const POINTS: [ReactNode, string, string][] = [
  [<ShieldCheck key="s" />, "Risks flagged in seconds", "Every clause checked against your company rules and templates."],
  [<GitCompare key="g" />, "Every revision compared", "See exactly what the counterparty changed, clause by clause."],
  [<MessageSquareText key="m" />, "Reviewer comments tracked", "Know which comments were addressed before anything is approved."],
];

function Logo({ light }: { light?: boolean }) {
  return (
    <div className="flex items-center gap-3">
      <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gold-gradient shadow-lg shadow-black/20 ring-1 ring-white/20"><Scale className="h-5 w-5 text-[#0B1433]" /></div>
      <div>
        <p className={`font-display text-xl font-bold tracking-tight ${light ? "text-white" : "text-slate-900"}`}>Legal Document <span className="text-gold">Intelligence</span></p>
        <p className={`text-[0.6875rem] font-medium uppercase tracking-[0.14em] ${light ? "text-sidebar-muted" : "text-slate-500"}`}>Solution · Contract review & management</p>
      </div>
    </div>
  );
}

function Shell({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="flex min-h-full bg-white">
      <aside className="relative hidden w-[46%] max-w-[640px] flex-col justify-between overflow-hidden bg-sidebar-gradient p-12 text-white lg:flex">
        <div className="pointer-events-none absolute -right-32 -top-32 h-96 w-96 rounded-full bg-primary/30 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-40 -left-20 h-96 w-96 rounded-full bg-gold/20 blur-3xl" />
        <div className="relative"><Logo light /></div>
        <div className="relative">
          <h2 className="font-display text-[2.125rem] font-bold leading-tight tracking-tight">Review contracts with<br /><span className="bg-gradient-to-r from-[#E2C275] to-[#C9A24B] bg-clip-text text-transparent">clarity and confidence.</span></h2>
          <p className="mt-4 max-w-md text-[0.9375rem] leading-relaxed text-slate-300">AI reads every agreement, highlights what matters, and keeps a full audit trail. Your legal team makes the final call.</p>
          <ul className="mt-10 space-y-5">
            {POINTS.map(([icon, head, text]) => (
              <li key={head} className="flex gap-4">
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/[0.07] text-gold ring-1 ring-white/10 [&_svg]:size-5">{icon}</span>
                <span><span className="block text-sm font-semibold text-white">{head}</span><span className="block text-[0.8125rem] text-slate-400">{text}</span></span>
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-xs text-sidebar-muted">AI findings are advisory. Final approval is always a human decision.</p>
      </aside>
      <main className="flex flex-1 items-center justify-center bg-hero px-4 py-12 sm:px-8">
        <div className="w-full max-w-[420px]">
          <div className="mb-10 lg:hidden"><Logo /></div>
          <h1 className="font-display text-[1.75rem] font-bold tracking-tight text-slate-900">{title}</h1>
          <p className="mb-8 mt-2 text-[0.9375rem] text-slate-500">{subtitle}</p>
          {children}
        </div>
      </main>
    </div>
  );
}

const loginSchema = z.object({ email: z.string().min(3, "Enter your email").regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, "Enter a valid email"), password: z.string().min(1, "Enter your password") });

const DEMO = [
  ["Super Admin", "admin@lexora.demo"], ["Legal Head (Legal Admin)", "legal.admin@lexora.demo"], ["Legal Reviewer", "arjun.mehta@lexora.demo"],
  ["Finance Reviewer", "priya.sharma@lexora.demo"], ["Procurement Reviewer", "rahul.verma@lexora.demo"], ["Compliance Reviewer", "anita.desai@lexora.demo"],
  ["Management (monitors)", "sanjay.iyer@lexora.demo"], ["Business owner (Department User)", "meera.joshi@lexora.demo"],
];

export function LoginPage() {
  const { login, user } = useAuth();
  const nav = useNavigate();
  const loc = useLocation() as { state?: { from?: string } };
  const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, setValue, formState: { errors, isSubmitting } } = useForm<z.infer<typeof loginSchema>>({ resolver: zodResolver(loginSchema) });
  if (user) return <Navigate to={loc.state?.from ?? "/"} replace />;
  const onSubmit = handleSubmit(async (v) => {
    setErr(null);
    try { await login(v.email, v.password); nav(loc.state?.from ?? "/", { replace: true }); } catch (e) { setErr((e as Error).message); }
  });
  return (
    <Shell title="Sign in" subtitle="Use your Legal Document Intelligence Solution account to continue.">
      <form onSubmit={onSubmit} className="space-y-5" noValidate>
        <Field label="Email" htmlFor="email" error={errors.email?.message}><Input id="email" type="email" autoComplete="username" className="h-11" placeholder="name@company.com" {...register("email")} /></Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}><Input id="password" type="password" autoComplete="current-password" className="h-11" {...register("password")} /></Field>
        <div className="-mt-2 text-right"><Link to="/forgot-password" className="text-[0.8125rem] font-medium text-primary hover:underline">Forgot password?</Link></div>
        {err && <p className="rounded-lg border border-red-100 bg-red-50 px-3 py-2 text-sm text-red-700" role="alert">{err}</p>}
        <Button type="submit" size="lg" className="w-full" loading={isSubmitting}>Sign in</Button>
      </form>
      <div className="mt-8 rounded-xl border border-slate-200 bg-white/70 p-4 shadow-xs">
        <p className="text-xs font-semibold text-slate-700">Demo accounts <span className="font-normal text-slate-500">(fictional) · password</span> <code className="rounded-md bg-slate-100 px-1.5 py-0.5 text-[0.6875rem] text-slate-700">Lexora@Demo2026</code></p>
        <div className="mt-3 flex flex-wrap gap-1.5">
          {DEMO.map(([role, email]) => (
            <button key={email} type="button" className="rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[0.71875rem] font-medium text-slate-600 transition-colors hover:border-primary hover:bg-primary-soft hover:text-primary"
              onClick={() => { setValue("email", email); setValue("password", "Lexora@Demo2026"); }}>{role}</button>
          ))}
        </div>
      </div>
    </Shell>
  );
}

export function ForgotPasswordPage() {
  const [sent, setSent] = useState<{ message: string; dev_reset_link?: string } | null>(null);
  const { register, handleSubmit, formState: { isSubmitting, errors } } = useForm<{ email: string }>({ resolver: zodResolver(z.object({ email: z.string().regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, "Enter a valid email") })) });
  return (
    <Shell title="Reset password" subtitle="We'll email you a link to set a new password.">
      {sent ? (
        <div className="space-y-3 text-sm">
          <p className="flex items-center gap-2 text-green-700"><CheckCircle2 className="h-4 w-4" />{sent.message}</p>
          {sent.dev_reset_link && <p className="rounded-md bg-amber-50 p-2 text-xs text-amber-900">SMTP is not configured (development). Reset link: <a className="break-all text-primary underline" href={sent.dev_reset_link}>{sent.dev_reset_link}</a></p>}
          <Link to="/login" className="text-primary hover:underline">Back to sign in</Link>
        </div>
      ) : (
        <form onSubmit={handleSubmit(async (v) => setSent(await api.post("/auth/forgot-password", v)))} className="space-y-4">
          <Field label="Email" error={errors.email?.message}><Input type="email" {...register("email")} /></Field>
          <Button type="submit" className="w-full" loading={isSubmitting}>Send reset link</Button>
          <div className="text-center"><Link to="/login" className="text-sm text-primary hover:underline">Back to sign in</Link></div>
        </form>
      )}
    </Shell>
  );
}

const resetSchema = z.object({ password: z.string().min(10, "At least 10 characters"), confirm: z.string() }).refine((v) => v.password === v.confirm, { message: "Passwords do not match", path: ["confirm"] });

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const [err, setErr] = useState<string | null>(null);
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<z.infer<typeof resetSchema>>({ resolver: zodResolver(resetSchema) });
  return (
    <Shell title="Choose a new password" subtitle="Passwords must be at least 10 characters.">
      <form className="space-y-4" onSubmit={handleSubmit(async (v) => {
        try { await api.post("/auth/reset-password", { token: params.get("token"), new_password: v.password }); nav("/login"); } catch (e) { setErr((e as Error).message); }
      })}>
        <Field label="New password" error={errors.password?.message}><Input type="password" {...register("password")} /></Field>
        <Field label="Confirm password" error={errors.confirm?.message}><Input type="password" {...register("confirm")} /></Field>
        {err && <p className="text-sm text-red-700">{err}</p>}
        <Button type="submit" className="w-full" loading={isSubmitting}>Update password</Button>
      </form>
    </Shell>
  );
}
