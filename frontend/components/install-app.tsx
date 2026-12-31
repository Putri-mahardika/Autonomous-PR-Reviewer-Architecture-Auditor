"use client";

import { useEffect, useRef, useState } from "react";
import { Download, X } from "lucide-react";

type InstallEvent = Event & { prompt: () => Promise<unknown> };

export function InstallApp() {
  const [available, setAvailable] = useState(false);
  const [prompt, setPrompt] = useState<InstallEvent | null>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    if (process.env.NODE_ENV === "production" && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("/sw.js").catch(console.error);
    }
    const display = window.matchMedia("(display-mode: standalone)");
    const update = () => setAvailable(!display.matches && !(navigator as Navigator & { standalone?: boolean }).standalone);
    const capture = (event: Event) => {
      event.preventDefault();
      setPrompt(event as InstallEvent);
    };
    const installed = () => setAvailable(false);
    update();
    display.addEventListener("change", update);
    window.addEventListener("beforeinstallprompt", capture);
    window.addEventListener("appinstalled", installed);
    return () => {
      display.removeEventListener("change", update);
      window.removeEventListener("beforeinstallprompt", capture);
      window.removeEventListener("appinstalled", installed);
    };
  }, []);

  if (!available) return null;
  return (
    <>
      <button type="button" className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-400/30 px-3 py-2 text-sm font-medium text-emerald-300 hover:bg-emerald-400/10"
        onClick={() => {
          if (!prompt) return dialog.current?.showModal();
          setPrompt(null);
          void prompt.prompt().catch(() => dialog.current?.showModal());
        }}>
        <Download size={16} aria-hidden /> Install app
      </button>
      <dialog ref={dialog} aria-labelledby="install-title" className="m-auto w-[min(90vw,24rem)] rounded-2xl border border-zinc-700 bg-zinc-900 p-6 text-left text-zinc-100 backdrop:bg-black/70">
        <form method="dialog" className="float-right">
          <button aria-label="Close" className="p-1"><X size={20} /></button>
        </form>
        <h2 id="install-title" className="text-lg font-semibold">Install Putri PR Reviewer</h2>
        <dl className="mt-5 space-y-3 text-sm text-zinc-300">
          <div><dt className="font-semibold text-emerald-300">Mac · Safari</dt><dd>File → Add to Dock → Add</dd></div>
          <div><dt className="font-semibold text-emerald-300">iPhone or iPad · Safari</dt><dd>Share → Add to Home Screen → Add. Enable Open as Web App if shown.</dd></div>
          <div><dt className="font-semibold text-emerald-300">Android · Chrome</dt><dd>Menu ⋮ → Add to Home screen → Install</dd></div>
          <div><dt className="font-semibold text-emerald-300">Desktop · Chrome</dt><dd>Select the install icon in the address bar.</dd></div>
        </dl>
      </dialog>
    </>
  );
}
