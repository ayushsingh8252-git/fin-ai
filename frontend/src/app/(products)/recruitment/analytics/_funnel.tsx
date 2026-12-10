"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Loader2 } from "lucide-react";
import { getHiringFunnel, errorMessage, type HiringFunnel } from "@/lib/recruitmentApi";

const LABEL: Record<string, string> = {
  APPLIED: "Applied", SCREENING: "Screening", SHORTLISTED: "Shortlisted", INTERVIEW: "Interview",
  SELECTED: "Selected", OFFER: "Offer", HIRED: "Hired",
};

/** Hiring funnel: real stage counts, conversion and days-in-stage from
 *  GET /recruitment/analytics/funnel. Loads independently of the usage
 *  metrics so a failure here never blanks the rest of the page. */
export function HiringFunnelPanel({ days }: { days: number }) {
  const [data, setData] = useState<HiringFunnel | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getHiringFunnel(days)
      .then((d) => { if (!cancelled) { setData(d); setError(null); } })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)); });
    return () => { cancelled = true; };
  }, [days]);

  const max = Math.max(1, ...(data?.stages.map((s) => s.reached) ?? [1]));

  return (
    <section className="rounded-2xl border border-zinc-200/80 bg-white p-5 sm:p-6 shadow-2xs space-y-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">Hiring funnel</h2>
          <p className="text-xs text-zinc-500">
            Candidates reaching each stage, how many move on, and how long they wait (last {days} days)
          </p>
        </div>
        {!data && !error && <Loader2 className="h-4 w-4 animate-spin text-blue-600" />}
      </div>

      {error && <p className="text-xs text-red-600">{error}</p>}

      {data && !data.has_data && (
        <p className="text-xs text-zinc-400 py-6 text-center">No real applications in this period yet.</p>
      )}

      {data && data.has_data && (
        <>
          {data.bottleneck && (
            <div className="flex items-center gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              <span>
                Slowest stage: <b>{LABEL[data.bottleneck.stage] ?? data.bottleneck.stage}</b>, about{" "}
                {data.bottleneck.avg_days} days on average, {data.bottleneck.waiting_now} waiting now.
              </span>
            </div>
          )}
          <div className="space-y-2">
            {data.stages.map((s) => (
              <div key={s.stage} className="grid grid-cols-[90px_1fr_auto] items-center gap-3 text-xs">
                <span className="font-medium text-zinc-700">{LABEL[s.stage] ?? s.stage}</span>
                <div className="h-6 rounded-md bg-zinc-100 overflow-hidden">
                  <div
                    className="h-full bg-blue-600/80 rounded-md flex items-center px-2 text-[11px] font-semibold text-white"
                    style={{ width: `${Math.max(s.reached ? 6 : 0, (s.reached / max) * 100)}%` }}
                  >
                    {s.reached > 0 ? s.reached : ""}
                  </div>
                </div>
                <span className="text-zinc-500 tabular-nums w-48 text-right">
                  {s.conversion_from_previous !== null ? `${Math.round(s.conversion_from_previous * 100)}% moved on` : "—"}
                  {" · "}
                  {s.avg_days_in_stage !== null ? `${s.avg_days_in_stage} d avg` : s.avg_open_days !== null ? `${s.avg_open_days} d open` : "no wait data"}
                </span>
              </div>
            ))}
          </div>
          <p className="text-[11px] text-zinc-400">
            {data.total_applications} applications · {data.rejected} rejected · {data.withdrawn} withdrawn. Demo data excluded.
          </p>
        </>
      )}
    </section>
  );
}
