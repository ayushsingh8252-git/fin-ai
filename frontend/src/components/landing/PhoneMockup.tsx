"use client";

import { useEffect, useState } from "react";
import { ClipboardList, Mic, Users, Video } from "lucide-react";

/** Hero phone: a lock screen where Fin AI notifications drop in one by one,
 * then the sequence replays. Sample content with made-up company names —
 * it illustrates what the product sends, not real activity. */

const NOTES = [
  { icon: ClipboardList, tint: "bg-[#5536c4]", app: "Interview Ready report", ago: "now",
    title: "Your report for SDE · Nimbus is ready", body: "Fit 78 · resume tailored to 82% of job keywords" },
  { icon: Users, tint: "bg-[#2f7a55]", app: "HR contacts", ago: "1m",
    title: "Recruiter found at Nimbus", body: "Priya M., Talent Acquisition · 3 emails drafted for you" },
  { icon: Mic, tint: "bg-[#c2410c]", app: "Mock interview", ago: "4m",
    title: "STAR score 84% — up 12", body: "Practise next: “Tell me about a time you scaled a service”" },
  { icon: Video, tint: "bg-[#23201b]", app: "Screening Agent · HR", ago: "9m",
    title: "5 candidates interviewed overnight", body: "2 strong matches ready for your review" },
];

const CYCLE_MS = 9000;

export default function PhoneMockup() {
  // Bumping the key remounts the list so the drop-in animation replays.
  const [cycle, setCycle] = useState(0);
  useEffect(() => {
    const id = window.setInterval(() => setCycle((c) => c + 1), CYCLE_MS);
    return () => window.clearInterval(id);
  }, []);

  return (
    <div className="relative mx-auto w-[300px]" aria-label="Example Fin AI notifications on a phone" role="img">
      <div className="rounded-[46px] bg-[#1b1916] p-[10px] shadow-[0_40px_80px_-30px_rgba(20,24,60,0.55),inset_0_0_0_1px_rgba(255,255,255,0.08)]">
        <div className="relative h-[600px] overflow-hidden rounded-[38px] bg-[linear-gradient(170deg,#c8b8f0_0%,#e9c6b5_45%,#f3d9b8_70%,#cfe0c4_100%)]">
          {/* status bar + dynamic island */}
          <div className="flex items-center justify-between px-7 pt-4 text-[12px] font-semibold text-white">
            <span>9:41</span>
            <span className="absolute left-1/2 top-3 h-[26px] w-[96px] -translate-x-1/2 rounded-full bg-[#1b1916]" />
            <span className="flex items-center gap-1 opacity-90">
              <span className="h-2 w-3 rounded-[2px] bg-white/90" />
              <span className="h-2.5 w-5 rounded-[3px] border border-white/90" />
            </span>
          </div>

          <div className="mt-6 text-center text-white drop-shadow-[0_2px_12px_rgba(60,40,90,0.35)]">
            <p className="text-[15px] font-medium opacity-90">Monday</p>
            <p className="font-sans text-[78px] font-semibold leading-none tracking-tight">9:41</p>
            <p className="mt-3 text-[12px] opacity-85">{NOTES.length} new from Fin AI</p>
          </div>

          <div key={cycle} className="absolute inset-x-3 bottom-4 space-y-2">
            {NOTES.map(({ icon: Icon, tint, app, ago, title, body }, i) => (
              <div
                key={app}
                className="fin-drop rounded-[22px] bg-white/80 p-3 shadow-[0_8px_24px_-10px_rgba(40,30,60,0.35)] backdrop-blur-md"
                style={{ "--d": 0.4 + i * 0.9 } as React.CSSProperties}
              >
                <div className="flex items-start gap-2.5">
                  <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] text-white ${tint}`}>
                    <Icon className="h-4.5 w-4.5" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline justify-between gap-2">
                      <p className="truncate text-[12px] font-semibold text-zinc-900">{app}</p>
                      <span className="shrink-0 text-[10px] text-zinc-500">{ago}</span>
                    </div>
                    <p className="text-[12px] leading-snug text-zinc-800">{title}</p>
                    <p className="text-[11px] leading-snug text-zinc-500">{body}</p>
                  </div>
                </div>
              </div>
            ))}
          </div>
          <span className="absolute bottom-1.5 left-1/2 h-1 w-28 -translate-x-1/2 rounded-full bg-white/70" />
        </div>
      </div>
      <p className="mt-3 text-center font-mono text-[10px] uppercase tracking-[0.14em] text-zinc-500">Example notifications</p>
    </div>
  );
}
