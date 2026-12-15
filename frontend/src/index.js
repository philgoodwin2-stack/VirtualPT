import React from "react";
import ReactDOM from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { toast } from "sonner";
import "@/index.css";
import App from "@/App";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 60_000,
      refetchOnWindowFocus: false,
    },
  },
});

window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  window.__vptInstallPrompt = e;
  window.dispatchEvent(new Event("vpt-install-ready"));
});

// Preview runs the dev server; a service worker there would serve stale code.
if ("serviceWorker" in navigator && process.env.NODE_ENV === "production") {
  const hadController = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener("controllerchange", () => {
    if (hadController) {
      toast("A new version of VirtualPT is ready", { duration: Infinity, action: { label: "Refresh", onClick: () => window.location.reload() } });
    }
  });
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js"));
}

const root = ReactDOM.createRoot(document.getElementById("root"));
root.render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </React.StrictMode>,
);
