import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { useAuth } from "@clerk/react";
import { Loader2, RefreshCw } from "lucide-react";
import { useApi } from "@/lib/api";
import { TabBar } from "@/components/TabBar";
import PaywallPage from "@/pages/PaywallPage";

const BillingCtx = createContext(null);
export const useBilling = () => useContext(BillingCtx);

const cacheKey = (userId) => `vpt-billing-${userId}`;

function useBillingState() {
  const api = useApi();
  const { userId } = useAuth();
  const [state, setState] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(cacheKey(userId)));
    } catch {
      return null;
    }
  });
  const [error, setError] = useState(false);
  const refresh = useCallback(() => {
    setError(false);
    return api("get", "/billing/status").then((s) => {
      setState(s);
      localStorage.setItem(cacheKey(userId), JSON.stringify(s));
    }).catch(() => setError(true));
  }, [api, userId]);

  useEffect(() => {
    refresh();
    window.addEventListener("vpt-billing-changed", refresh);
    return () => window.removeEventListener("vpt-billing-changed", refresh);
  }, [refresh]);
  return { state, error, refresh };
}

// Lets users in only during the free trial, with a subscription, or with free access.
export function BillingGate({ children }) {
  const { state, error, refresh } = useBillingState();
  if (!state) {
    return (
      <div className="min-h-[100dvh] grid place-items-center px-6 text-center" data-testid="billing-loading">
        {error ? (
          <div>
            <p className="text-[var(--ink-2)]">Couldn't check your subscription.</p>
            <button onClick={refresh} data-testid="billing-retry-btn" className="mt-4 h-11 px-5 rounded-xl border border-[var(--line-strong)] bg-white font-medium inline-flex items-center gap-2">
              <RefreshCw size={16} /> Try again
            </button>
          </div>
        ) : <Loader2 className="animate-spin text-[var(--teal)]" size={28} />}
      </div>
    );
  }
  const value = { ...state, refresh };
  if (!state.access) return <BillingCtx.Provider value={value}><PaywallPage /></BillingCtx.Provider>;
  return <BillingCtx.Provider value={value}>{children}<TabBar /></BillingCtx.Provider>;
}

export function BillingProvider({ children }) {
  const { state, refresh } = useBillingState();
  return <BillingCtx.Provider value={state ? { ...state, refresh } : null}>{children}</BillingCtx.Provider>;
}

export const notifyBillingChanged = () => window.dispatchEvent(new Event("vpt-billing-changed"));
