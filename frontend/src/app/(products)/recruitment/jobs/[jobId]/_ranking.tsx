"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Loader2, ShieldAlert } from "lucide-react";
import { useToast } from "@/components/ui/toast";
import { getJobRanking, setRankingWeights, errorMessage, type JobRanking } from "@/lib/recruitmentApi";
import { STAGE_LABEL } from "../../_components/stages";

const SIGNAL_LABEL = { resume_match: "Resume", interview: "Interview", assessment: "Assessment" } as const;
type SignalKey = keyof typeof SIGNAL_LABEL;

/** Explainable ranking for one job (backend services/ranking.py): composite
 *  of the job-related signals each candidate really has, with per-job weights
 *  and the reasons behind every position. */
export function RankingPanel({ jobId, canEdit }: { jobId: string; canEdit: boolean }) {
  const { toast } = useToast();
  const [data, setData] = useState<JobRanking | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [weights, setWeights] = useState<Record<SignalKey, number>>({ resume_match: 40, interview: 35, assessment: 25 });
  const [saving, setSaving] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    getJobRanking(jobId)
      .then((d) => {
        if (cancelled) return;
        setData(d);
        setWeights({
          resume_match: Math.round(d.weights.resume_match * 100),
          interview: Math.round(d.weights.interview * 100),
          assessment: Math.round(d.weights.assessment * 100),
        });
      })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)); });
    return () => { cancelled = true; };
  }, [jobId, tick]);

  const save = async () => {
    setSaving(true);
    try {
      await setRankingWeights(jobId, weights);
      toast("success", "Ranking weights saved.");
      setTick((n) => n + 1);
    } catch (e) {
      toast("error", errorMessage(e));
    } finally {
      setSaving(false);
    }
  };

  if (error) return <p className="text-sm text-rose-600">{error}</p>;
  if (!data) return <Loader2 className="h-5 w-5 animate-spin text-blue-600" />;

  return (
    <section className="space-y-4 rounded-xl border border-zinc-200 bg-white p-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">Candidate ranking</h2>
          <p className="text-xs text-zinc-500">
            Weighted across the results each candidate actually has. Missing steps are left out, not scored as zero. Fraud flags rank last.
          </p>
        </div>
        {canEdit && (
          <div className="flex flex-wrap items-end gap-3">
            {(Object.keys(SIGNAL_LABEL) as SignalKey[]).map((k) => (
              <label key={k} className="text-[11px] font-medium text-zinc-600">
                {SIGNAL_LABEL[k]} weight
                <input type="number" min={0} max={100} value={weights[k]}
                  onChange={(e) => setWeights((w) => ({ ...w, [k]: Math.max(0, Number(e.target.value) || 0) }))}
                  className="mt-1 block h-8 w-20 rounded-md border border-zinc-200 px-2 text-xs" />
              </label>
            ))}
            <button type="button" onClick={save} disabled={saving}
              className="h-8 rounded-md bg-zinc-900 px-3 text-xs font-medium text-white disabled:opacity-50">
              {saving ? "Saving…" : "Save weights"}
            </button>
          </div>
        )}
      </div>

      {data.ranked.length === 0 ? (
        <p className="py-6 text-center text-xs text-zinc-400">No active candidates to rank yet.</p>
      ) : (
        <div className="divide-y divide-zinc-100">
          {data.ranked.map((r) => (
            <div key={r.application_id} className="py-2.5">
              <button type="button" onClick={() => setOpen(open === r.application_id ? null : r.application_id)}
                className="grid w-full grid-cols-[40px_1fr_auto] items-center gap-3 text-left">
                <span className="text-sm font-semibold tabular-nums text-zinc-400">{r.rank ?? "—"}</span>
                <span className="min-w-0">
                  <span className="block truncate text-[13px] font-medium text-zinc-900">
                    {r.candidate_name || "Unnamed candidate"}
                    {r.fraud_flagged && <ShieldAlert className="ml-1.5 inline h-3.5 w-3.5 text-rose-600" />}
                  </span>
                  <span className="text-[11px] text-zinc-500">
                    {STAGE_LABEL[r.stage] ?? r.stage} ·{" "}
                    {(Object.keys(SIGNAL_LABEL) as SignalKey[])
                      .map((k) => `${SIGNAL_LABEL[k]} ${r.signals[k] !== null ? Math.round(r.signals[k] as number) : "—"}`)
                      .join(" · ")}
                  </span>
                </span>
                <span className="text-right">
                  <span className="block text-sm font-semibold tabular-nums text-zinc-900">{r.composite_score ?? "—"}</span>
                  <span className="text-[11px] text-zinc-400">{r.coverage} signals</span>
                </span>
              </button>
              {open === r.application_id && (
                <div className="ml-[52px] mt-2 space-y-1">
                  <ul className="list-disc space-y-0.5 pl-4 text-xs text-zinc-600">
                    {r.explanation.map((e, i) => <li key={i}>{e}</li>)}
                  </ul>
                  <Link href={`/recruitment/jobs/${jobId}/candidates/${r.application_id}`} className="text-xs font-medium text-blue-600 hover:underline">
                    Open candidate
                  </Link>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
