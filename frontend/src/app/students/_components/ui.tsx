"use client";

import { useState } from "react";
import { AlertTriangle, Check, Copy, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";

export function scoreTone(v: number | null | undefined) {
  if (v == null) return { text: "text-zinc-400", bar: "#d4d4d8" };
  return v >= 70 ? { text: "text-emerald-600", bar: "#10b981" } : v >= 45 ? { text: "text-amber-600", bar: "#f59e0b" } : { text: "text-red-500", bar: "#ef4444" };
}

export function SectionCard({
  id, letter, title, subtitle, loading, error, loadingText, children, actions,
}: {
  id: string;
  letter: string;
  title: string;
  subtitle?: string;
  loading: boolean;
  error?: string | null;
  loadingText?: string;
  actions?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <section id={id} className="fin-card scroll-mt-24 overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-100 px-6 py-4">
        <div className="flex items-center gap-3">
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-zinc-900 font-serif text-[15px] italic text-white shadow-[inset_0_-2px_0_var(--fin-gold)]">{letter}</span>
          <div>
            <h3 className="font-serif text-[1.45rem] font-medium leading-tight text-zinc-900">{title}</h3>
            {subtitle && <p className="text-[12px] text-zinc-500">{subtitle}</p>}
          </div>
        </div>
        {actions}
      </header>
      <div className="p-6">
        {loading ? (
          <div className="space-y-2.5" aria-busy="true">
            <p className="flex items-center gap-2 text-xs text-zinc-500">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> {loadingText || "Working on it…"}
            </p>
            <div className="h-3 w-3/4 animate-pulse rounded bg-zinc-100" />
            <div className="h-3 w-1/2 animate-pulse rounded bg-zinc-100" />
            <div className="h-3 w-2/3 animate-pulse rounded bg-zinc-100" />
          </div>
        ) : error ? (
          <p className="flex items-start gap-2 text-sm text-amber-700">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {error}
          </p>
        ) : (
          children
        )}
      </div>
    </section>
  );
}

export function ScoreRing({ value, label, size = 64 }: { value: number | null | undefined; label: string; size?: number }) {
  const r = (size - 8) / 2;
  const c = 2 * Math.PI * r;
  const pct = value ?? 0;
  const tone = scoreTone(value);
  return (
    <div className="flex flex-col items-center gap-1">
      <div className="relative" style={{ width: size, height: size }}>
        <svg width={size} height={size} className="-rotate-90">
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#f4f4f5" strokeWidth={6} />
          <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={tone.bar} strokeWidth={6}
            strokeDasharray={c} strokeDashoffset={c - (pct / 100) * c} strokeLinecap="round" />
        </svg>
        <span className={cn("absolute inset-0 flex items-center justify-center text-sm font-bold", tone.text)}>
          {value == null ? "—" : value}
        </span>
      </div>
      <span className="text-center text-[11px] font-medium leading-tight text-zinc-500">{label}</span>
    </div>
  );
}

export function Chip({ children, tone = "zinc" }: { children: React.ReactNode; tone?: "zinc" | "green" | "amber" | "blue" | "red" }) {
  const tones = {
    zinc: "border-zinc-200 bg-zinc-50 text-zinc-600",
    green: "border-emerald-200 bg-emerald-50 text-emerald-700",
    amber: "border-amber-200 bg-amber-50 text-amber-700",
    blue: "border-blue-200 bg-blue-50 text-blue-700",
    red: "border-red-200 bg-red-50 text-red-600",
  };
  return <span className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium", tones[tone])}>{children}</span>;
}

export function Label({ children, className }: { children: React.ReactNode; className?: string }) {
  return <p className={cn("mb-1.5 text-[10px] font-semibold uppercase tracking-wide text-zinc-400", className)}>{children}</p>;
}

export function CopyButton({ text, label = "Copy" }: { text: string; label?: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={() => void navigator.clipboard.writeText(text).then(() => { setCopied(true); window.setTimeout(() => setCopied(false), 1500); })}
      className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-600 hover:bg-zinc-50"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
      {copied ? "Copied" : label}
    </button>
  );
}

/** lucide-react dropped brand icons; same inline mark the landing page uses. */
export function Linkedin({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M19 3a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h14m-.5 15.5v-5.3a3.26 3.26 0 0 0-3.26-3.26c-.85 0-1.84.52-2.28 1.3v-1.11h-2.79v8.37h2.79v-4.93c0-.77.62-1.4 1.39-1.4a1.4 1.4 0 0 1 1.4 1.4v4.93h2.75M6.46 10.9v8.37H9.25V10.9H6.46M7.86 6.7a1.63 1.63 0 1 0 1.63 1.63A1.63 1.63 0 0 0 7.86 6.7z" />
    </svg>
  );
}

export function ExternalLink({ href, children, className }: { href: string; children: React.ReactNode; className?: string }) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer nofollow" className={cn("text-blue-600 hover:underline", className)}>
      {children}
    </a>
  );
}
