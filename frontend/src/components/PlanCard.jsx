import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Crown, Loader2, Sparkles } from "lucide-react";
import { useApi, errorMessage } from "@/lib/api";
import { useBilling } from "@/lib/billing";
import { daysLeft } from "@/pages/PaywallPage";

const fmt = (iso) => new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export function PlanCard() {
  const api = useApi();
  const billing = useBilling();
  const [busy, setBusy] = useState(false);
  if (!billing) return null;

  const manage = async () => {
    setBusy(true);
    try {
      const { url } = await api("post", "/billing/portal", { origin_url: window.location.origin });
      window.location.href = url;
    } catch (e) {
      toast.error(errorMessage(e));
      setBusy(false);
    }
  };

  if (billing.reason === "trial") {
    const n = daysLeft(billing.trial_ends_at);
    return (
      <div className="rounded-2xl border border-[var(--ok-line)] bg-[var(--ok-bg)] p-4 flex items-center gap-3" data-testid="plan-card-trial">
        <Sparkles size={20} className="text-[var(--teal)] shrink-0" />
        <p className="flex-1 text-sm"><b data-testid="trial-days-left">{n} day{n === 1 ? "" : "s"}</b> left of your free trial</p>
        <Link to="/subscribe" data-testid="trial-subscribe-link" className="h-9 px-3.5 rounded-xl bg-[var(--teal)] text-white text-sm font-semibold grid place-items-center">Subscribe</Link>
      </div>
    );
  }
  if (billing.reason === "subscribed") {
    return (
      <div className="rounded-2xl border border-[var(--line)] bg-white p-4 flex items-center gap-3" data-testid="plan-card-subscribed">
        <Crown size={20} className="text-[var(--teal)] shrink-0" />
        <p className="flex-1 text-sm">
          <b>Premium · {billing.plan}</b>
          {billing.renews_at && <span className="block text-xs text-[var(--ink-2)]">{billing.cancel_at_period_end ? "Ends" : "Renews"} {fmt(billing.renews_at)}</span>}
        </p>
        <button onClick={manage} disabled={busy} data-testid="manage-subscription-btn" className="h-9 px-3.5 rounded-xl border border-[var(--line-strong)] text-sm font-medium flex items-center gap-1.5">
          {busy && <Loader2 size={14} className="animate-spin" />} Manage
        </button>
      </div>
    );
  }
  return (
    <div className="rounded-2xl border border-[var(--line)] bg-white p-4 flex items-center gap-3" data-testid="plan-card-free">
      <Crown size={20} className="text-[var(--teal)] shrink-0" />
      <p className="text-sm"><b>Free access</b> · Premium on the house</p>
    </div>
  );
}
