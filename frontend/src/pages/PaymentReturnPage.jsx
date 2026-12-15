import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { Loader2, CircleCheck, CircleAlert } from "lucide-react";
import { useApi } from "@/lib/api";
import { notifyBillingChanged } from "@/lib/billing";

// Stripe sends people back here; confirm the payment before unlocking.
export default function PaymentReturnPage() {
  const api = useApi();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [status, setStatus] = useState("checking");
  const sessionId = params.get("session_id");

  useEffect(() => {
    if (!sessionId) {
      navigate("/", { replace: true });
      return undefined;
    }
    let tries = 0;
    let timer;
    const poll = async () => {
      tries += 1;
      try {
        const s = await api("get", `/payments/status/${sessionId}`);
        if (s.payment_status === "paid") {
          setStatus("paid");
          notifyBillingChanged();
          toast.success("Welcome to VirtualPT Premium!");
          timer = setTimeout(() => navigate("/", { replace: true }), 1500);
          return;
        }
        if (s.status === "expired" || s.status === "failed") {
          setStatus("failed");
          return;
        }
      } catch {
        // keep polling
      }
      if (tries < 12) timer = setTimeout(poll, 2000);
      else setStatus("timeout");
    };
    poll();
    return () => clearTimeout(timer);
  }, [api, navigate, sessionId]);

  const msg = { checking: "Confirming your payment…", paid: "You're subscribed!", failed: "The payment didn't go through.", timeout: "Still confirming. This can take a minute." }[status];
  return (
    <div className="min-h-[100dvh] grid place-items-center px-6 text-center" data-testid="payment-return-page">
      <div>
        {status === "checking" && <Loader2 size={34} className="mx-auto animate-spin text-[var(--teal)]" />}
        {status === "paid" && <CircleCheck size={40} className="mx-auto text-[var(--teal)]" />}
        {(status === "failed" || status === "timeout") && <CircleAlert size={40} className="mx-auto text-[var(--ink-3)]" />}
        <p className="mt-4 text-lg font-semibold" data-testid="payment-return-status">{msg}</p>
        {(status === "failed" || status === "timeout") && (
          <button onClick={() => navigate("/", { replace: true })} data-testid="payment-return-home-btn"
            className="mt-5 h-11 px-5 rounded-xl bg-[var(--teal)] text-white font-semibold">Back to VirtualPT</button>
        )}
      </div>
    </div>
  );
}
