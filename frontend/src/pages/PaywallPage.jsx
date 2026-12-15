import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import { useClerk } from "@clerk/react";
import { toast } from "sonner";
import { Check, Dumbbell, Loader2, LogOut, ArrowLeft, ShieldCheck } from "lucide-react";
import { useApi, errorMessage } from "@/lib/api";
import { useBilling } from "@/lib/billing";

const PLANS = [
  { key: "vpt_yearly", name: "Yearly", price: "£10", per: "year", note: "Save £2 — just 83p a month" },
  { key: "vpt_monthly", name: "Monthly", price: "£1", per: "month", note: "Cancel anytime" },
];
const PERKS = ["Plan every day of your week", "Tick off each set as you go", "Exercise photos and library", "Weekly streaks"];

export const daysLeft = (iso) => Math.max(0, Math.ceil((new Date(iso) - Date.now()) / 86400000));

function PlanOption({ plan, selected, onSelect }) {
  const on = selected === plan.key;
  return (
    <button onClick={() => onSelect(plan.key)} aria-pressed={on} data-testid={`plan-option-${plan.key}`}
      className={`w-full text-left rounded-2xl border-2 p-4 flex items-center gap-4 transition-colors ${on ? "border-[var(--teal)] bg-[var(--ok-bg)]" : "border-[var(--line)] bg-white"}`}>
      <span className={`h-6 w-6 rounded-full border-2 grid place-items-center shrink-0 ${on ? "bg-[var(--teal)] border-[var(--teal)] text-white" : "border-[var(--line-strong)] text-transparent"}`}><Check size={14} strokeWidth={3} /></span>
      <span className="flex-1">
        <span className="block font-semibold">{plan.name}</span>
        <span className="block text-xs text-[var(--ink-2)]">{plan.note}</span>
      </span>
      <span className="text-right"><span className="text-xl font-semibold">{plan.price}</span><span className="text-xs text-[var(--ink-2)]"> / {plan.per}</span></span>
    </button>
  );
}

export default function PaywallPage() {
  const api = useApi();
  const billing = useBilling();
  const { signOut } = useClerk();
  const [plan, setPlan] = useState("vpt_yearly");
  const [busy, setBusy] = useState(false);
  const expired = billing && !billing.access;
  const chosen = PLANS.find((p) => p.key === plan);
  if (billing && (billing.reason === "subscribed" || billing.reason === "free")) return <Navigate to="/" replace />;

  const subscribe = async () => {
    setBusy(true);
    try {
      const { checkout_url } = await api("post", "/billing/checkout", { lookup_key: plan, origin_url: window.location.origin });
      window.location.href = checkout_url;
    } catch (e) {
      toast.error(errorMessage(e));
      setBusy(false);
    }
  };

  return (
    <div className="min-h-[100dvh] mx-auto w-full max-w-xl flex flex-col px-5 pt-[calc(env(safe-area-inset-top)+1.5rem)] pb-[calc(1.5rem+env(safe-area-inset-bottom))]" data-testid="paywall-page">
      {!expired && <Link to="/" className="self-start h-10 -ml-2 px-2 flex items-center gap-1 text-sm text-[var(--ink-2)]" data-testid="paywall-back-link"><ArrowLeft size={16} /> Back</Link>}
      <span className="mt-4 h-12 w-12 rounded-2xl bg-[var(--teal)] text-white grid place-items-center fade-up"><Dumbbell size={22} /></span>
      <h1 className="mt-5 text-3xl sm:text-4xl font-semibold tracking-tight fade-up" data-testid="paywall-title">
        {expired ? "Your free trial has ended" : "Go Premium"}
      </h1>
      <p className="mt-2 text-[var(--ink-2)] fade-up" data-testid="paywall-subtitle">
        {expired ? "Subscribe to keep planning and ticking off your workouts. Your exercises are safe and waiting."
          : billing?.reason === "trial" ? `${daysLeft(billing.trial_ends_at)} days left of your free trial. Subscribe now and you won't be charged until it ends.` : "Keep your VirtualPT plan going."}
      </p>
      <ul className="mt-6 space-y-2.5 fade-up" style={{ animationDelay: "60ms" }}>
        {PERKS.map((p) => <li key={p} className="flex items-center gap-2.5 text-sm"><Check size={16} className="text-[var(--teal)]" strokeWidth={3} />{p}</li>)}
      </ul>
      <div className="mt-7 space-y-3 fade-up" style={{ animationDelay: "120ms" }} data-testid="plan-options">
        {PLANS.map((p) => <PlanOption key={p.key} plan={p} selected={plan} onSelect={setPlan} />)}
      </div>
      <div className="mt-auto pt-8 space-y-3">
        <button onClick={subscribe} disabled={busy} data-testid="subscribe-btn"
          className="w-full min-h-[52px] rounded-2xl bg-[var(--teal)] text-white font-semibold flex items-center justify-center gap-2 disabled:opacity-60 active:scale-[0.98] transition-transform">
          {busy ? <Loader2 size={18} className="animate-spin" /> : null} Subscribe · {chosen.price} / {chosen.per}
        </button>
        <p className="text-xs text-center text-[var(--ink-3)] flex items-center justify-center gap-1.5"><ShieldCheck size={14} /> Secure payment by Stripe. Cancel anytime.</p>
        {expired && (
          <button onClick={() => signOut({ redirectUrl: "/sign-in" })} data-testid="paywall-logout-btn"
            className="w-full h-11 rounded-2xl text-[var(--ink-2)] text-sm font-medium flex items-center justify-center gap-2">
            <LogOut size={16} /> Log out
          </button>
        )}
      </div>
    </div>
  );
}
