import { useEffect, useState } from "react";
import { Download } from "lucide-react";

// Android/Chrome install prompt, captured early in index.js.
export function InstallButton() {
  const [prompt, setPrompt] = useState(() => window.__vptInstallPrompt || null);

  useEffect(() => {
    const onReady = () => setPrompt(window.__vptInstallPrompt);
    const onInstalled = () => setPrompt(null);
    window.addEventListener("vpt-install-ready", onReady);
    window.addEventListener("appinstalled", onInstalled);
    return () => {
      window.removeEventListener("vpt-install-ready", onReady);
      window.removeEventListener("appinstalled", onInstalled);
    };
  }, []);

  if (!prompt) return null;
  const install = async () => {
    prompt.prompt();
    await prompt.userChoice;
    window.__vptInstallPrompt = null;
    setPrompt(null);
  };
  return (
    <button onClick={install} data-testid="install-app-btn"
      className="w-full h-12 rounded-2xl border border-[var(--ok-line)] bg-[var(--ok-bg)] text-[var(--teal)] font-semibold flex items-center justify-center gap-2 active:scale-[0.98] transition-transform">
      <Download size={17} /> Install VirtualPT on this phone
    </button>
  );
}
