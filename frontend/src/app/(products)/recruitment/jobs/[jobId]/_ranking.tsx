"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Loader2, ShieldAlert } from "lucide-react";
import { useToast } from "@/components/ui/toast";
import { REJECT_REASONS, getJobCalibration, getJobRanking, setRankingWeights, errorMessage, type JobCalibration, type JobRanking } from "@/lib/recruitmentApi";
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
      <CalibrationPanel jobId={jobId} tick={tick} canEdit={canEdit}
        onUse={(w) => setWeights({ resume_match: Math.round(w.resume_match * 100), interview: Math.round(w.interview * 100), assessment: Math.round(w.assessment * 100) })} />
    </section>
  );
}

const REASON_LABEL: Record<string, string> = {
  ...Object.fromEntries(REJECT_REASONS.map((r) => [r.code, r.label])),
  offer_declined: "Offer declined", unspecified: "No reason given",
};

/** What the team's past decisions on this job say about each score
 *  (backend services/hiring_feedback.py). A suggestion only: "Use" fills the
 *  weight inputs above, and nothing changes until Save. */
function CalibrationPanel({ jobId, tick, canEdit, onUse }: {
  jobId: string; tick: number; canEdit: boolean;
  onUse: (w: { resume_match: number; interview: number; assessment: number }) => void;
}) {
  const [cal, setCal] = useState<JobCalibration | null>(null);

  useEffect(() => {
    let cancelled = false;
    getJobCalibration(jobId).then((c) => { if (!cancelled) setCal(c); }).catch(() => { if (!cancelled) setCal(null); });
    return () => { cancelled = true; };
  }, [jobId, tick]);

  if (!cal) return null;
  const sugg = cal.suggestion?.weights;
  return (
    <div className="space-y-3 border-t border-zinc-100 pt-4">
      <div>
        <h3 className="text-[13px] font-semibold text-zinc-900">Learned from your team&apos;s decisions</h3>
        <p className="text-xs text-zinc-500">
          {cal.decisions} decision{cal.decisions === 1 ? "" : "s"} so far ({cal.advanced} advanced, {cal.rejected} rejected).
          How well each score predicted who your team moved forward.
        </p>
      </div>
      <div className="grid gap-2 sm:grid-cols-3">
        {Object.values(cal.signals).map((s) => (
          <div key={s.signal} className="rounded-lg border border-zinc-200 p-3">
            <p className="text-xs font-medium text-zinc-700">{SIGNAL_LABEL[s.signal]}</p>
            {s.status === "computed" ? (
              <>
                <p className="text-lg font-semibold text-zinc-900">{Math.round((s.auc ?? 0) * 100)}%</p>
                <p className="text-[11px] text-zinc-500">
                  chance an advanced candidate outscored a rejected one (50% = no signal). Avg {s.avg_advanced} vs {s.avg_rejected}.
                </p>
              </>
            ) : (
              <p className="mt-1 text-[11px] text-zinc-400">Not enough decisions yet ({s.decisions}). {s.reason}</p>
            )}
          </div>
        ))}
      </div>
      {cal.suggestion && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-blue-50 px-3 py-2 text-xs text-blue-900">
          <span>
            {sugg
              ? `Suggested weights: resume ${Math.round(sugg.resume_match * 100)}%, interview ${Math.round(sugg.interview * 100)}%, assessment ${Math.round(sugg.assessment * 100)}%. ${cal.suggestion.reason}`
              : cal.suggestion.reason}
          </span>
          {sugg && canEdit && (
            <button type="button" onClick={() => onUse(sugg)} className="rounded-md bg-white px-2 py-1 font-medium text-blue-700 ring-1 ring-blue-200 hover:bg-blue-100">
              Use these weights
            </button>
          )}
        </div>
      )}
      {(cal.overrides.length > 0 || Object.keys(cal.reject_reasons).length > 0) && (
        <div className="grid gap-3 text-xs text-zinc-600 sm:grid-cols-2">
          {Object.keys(cal.reject_reasons).length > 0 && (
            <div>
              <p className="mb-1 font-medium text-zinc-700">Reject reasons</p>
              <ul className="space-y-0.5">{Object.entries(cal.reject_reasons).map(([k, v]) => <li key={k}>{REASON_LABEL[k] ?? k}: {v}</li>)}</ul>
            </div>
          )}
          {cal.overrides.length > 0 && (
            <div>
              <p className="mb-1 font-medium text-zinc-700">Decisions that went against the resume score</p>
              <ul className="space-y-0.5">
                {cal.overrides.map((o) => (
                  <li key={o.application_id}>
                    <Link href={`/recruitment/jobs/${jobId}/candidates/${o.application_id}`} className="text-blue-700 hover:underline">
                      {o.kind === "rejected_despite_high_score" ? "Rejected" : "Advanced"} at resume score {Math.round(o.match_score)}
                    </Link>
                    {o.reason_code && ` (${REASON_LABEL[o.reason_code] ?? o.reason_code})`}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
