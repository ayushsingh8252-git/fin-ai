"use client";

import { useEffect, useState } from "react";
import { Loader2, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { cn } from "@/lib/utils";
import {
  getDecisionSummary, createAssessment, listAssessments, recordAssessmentSubmission, evaluateAssessment,
  errorMessage, type DecisionSummary, type AssessmentItem,
} from "@/lib/recruitmentApi";
import { Panel, EmptyNote, Tag, btnPrimary, btnSecondary, inputCls } from "./_ui";
import { EmailDraftsPanel, SlotFinderPanel } from "./_outreach";

const SKILL_TONE: Record<string, string> = {
  verified: "bg-emerald-50 text-emerald-700 border-emerald-200",
  contradicted: "bg-rose-50 text-rose-700 border-rose-200",
  unverified: "bg-zinc-50 text-zinc-600 border-zinc-200",
  not_claimed: "bg-amber-50 text-amber-700 border-amber-200",
};
const SKILL_LABEL: Record<string, string> = {
  verified: "Verified", contradicted: "Contradicted", unverified: "Not checked yet", not_claimed: "Required, not on resume",
};

function Cited({ items, evidence }: { items: { point: string; evidence: string[] }[]; evidence: DecisionSummary["evidence"] }) {
  if (!items.length) return <p className="text-[13px] text-zinc-400">None recorded.</p>;
  return (
    <ul className="space-y-1.5">
      {items.map((it, i) => (
        <li key={i} className="text-[13px] text-zinc-700">
          {it.point}{" "}
          {it.evidence.map((id) => {
            const e = evidence.find((x) => x.id === id);
            return (
              <span key={id} title={e ? `${e.source}: ${e.text}` : id} className="ml-0.5 cursor-help rounded bg-blue-50 px-1 text-[11px] font-medium text-blue-700">
                {id}
              </span>
            );
          })}
        </li>
      ))}
    </ul>
  );
}

function AssessmentsPanel({ applicationId, canAnalyze }: { applicationId: string; canAnalyze: boolean }) {
  const { toast } = useToast();
  const [items, setItems] = useState<AssessmentItem[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [repo, setRepo] = useState("");
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let cancelled = false;
    listAssessments(applicationId).then((r) => { if (!cancelled) setItems(r.items); }).catch(() => { if (!cancelled) setItems([]); });
    return () => { cancelled = true; };
  }, [applicationId, tick]);

  const run = async (key: string, fn: () => Promise<unknown>, ok: string) => {
    setBusy(key);
    try {
      await fn();
      toast("success", ok);
      setTick((n) => n + 1);
    } catch (err) {
      toast("error", errorMessage(err));
    } finally {
      setBusy(null);
    }
  };

  return (
    <Panel
      title="Technical assessment"
      description="Role-specific take-home task, the candidate's submission and its evaluation"
      action={canAnalyze ? (
        <Button className={btnSecondary} disabled={busy !== null}
          onClick={() => run("create", () => createAssessment(applicationId), "Assessment created and emailed to the candidate.")}>
          {busy === "create" && <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />}Send assessment
        </Button>
      ) : undefined}
    >
      {items === null && <Loader2 className="h-4 w-4 animate-spin text-zinc-400" />}
      {items?.length === 0 && <EmptyNote>No assessment sent yet.</EmptyNote>}
      <div className="space-y-4">
        {items?.map((a) => {
          const ev = a.evaluation;
          return (
            <div key={a.id} className="space-y-2 rounded-lg border border-zinc-200 p-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[13px] font-medium text-zinc-900">{a.assignment.title || "Assessment"}</span>
                <Tag>{a.status}</Tag>
                {a.score !== null && <Tag>{a.score}/100</Tag>}
                {ev && <Tag>{ev.test_verified ? "tests run" : "code not executed"}</Tag>}
              </div>
              {a.submit_link && a.status === "sent" && (
                <p className="break-all text-xs text-zinc-500">Candidate link: {a.submit_link}</p>
              )}
              {a.status === "sent" && canAnalyze && (
                <div className="flex gap-2">
                  <input value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="Record a GitHub repo URL for the candidate" className={inputCls} />
                  <Button className={btnSecondary} disabled={!repo.trim() || busy !== null}
                    onClick={() => run(a.id, () => recordAssessmentSubmission(a.id, "github", repo.trim()), "Submission recorded.")}>Save</Button>
                </div>
              )}
              {a.status === "submitted" && canAnalyze && (
                <Button className={btnPrimary} disabled={busy !== null}
                  onClick={() => run(a.id, () => evaluateAssessment(a.id), "Assessment evaluated.")}>
                  {busy === a.id && <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />}Evaluate code
                </Button>
              )}
              {ev && (
                <div className="space-y-1 text-[13px] text-zinc-700">
                  {ev.review?.summary && <p>{ev.review.summary}</p>}
                  <p className="text-xs text-zinc-500">
                    Signals used: {ev.signals_used.join(", ") || "none"}
                    {ev.review?.complexity?.time ? ` · time ${ev.review.complexity.time}` : ""}
                    {ev.static_analysis?.max_cyclomatic_complexity ? ` · max complexity ${ev.static_analysis.max_cyclomatic_complexity}` : ""}
                  </p>
                  {ev.execution?.status !== "executed" && ev.execution?.reason && <p className="text-xs text-amber-700">{ev.execution.reason}</p>}
                  {(ev.review?.issues || []).length > 0 && (
                    <ul className="list-disc pl-5 text-xs text-zinc-600">{ev.review!.issues.map((x, i) => <li key={i}>{x}</li>)}</ul>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </Panel>
  );
}

export function DecisionTab({ applicationId, canAnalyze, canDecide = false }: { applicationId: string; canAnalyze: boolean; canDecide?: boolean }) {
  const [data, setData] = useState<DecisionSummary | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const generate = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await getDecisionSummary(applicationId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-4">
      <Panel
        title="Decision summary"
        description="Strengths, gaps and risks, each linked to recorded evidence. A recommendation only — you decide."
        action={
          <Button className={btnPrimary} onClick={generate} disabled={loading}>
            {loading ? <Loader2 className="mr-1.5 h-4 w-4 animate-spin" /> : <Sparkles className="mr-1.5 h-4 w-4" />}
            {data ? "Refresh" : "Build summary"}
          </Button>
        }
      >
        {error && <p className="text-[13px] text-rose-600">{error}</p>}
        {!data && !error && <EmptyNote>Builds a summary from the resume match, interviews, assessments, skill checks and fraud scan.</EmptyNote>}
        {data && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              {data.recommendation && <Tag>{data.recommendation}</Tag>}
              {data.ranking.composite_score !== null && <Tag>Score {data.ranking.composite_score} ({data.ranking.coverage} signals)</Tag>}
              <span className="text-[11px] text-zinc-400">{data.generated_by === "ai" ? "Written by AI from the evidence below" : data.generated_by === "rules" ? "AI unavailable: rule-based summary" : ""}</span>
            </div>
            {data.headline && <p className="text-[14px] text-zinc-800">{data.headline}</p>}
            {data.recommendation_reason && <p className="text-[13px] text-zinc-500">{data.recommendation_reason}</p>}
            <div className="grid gap-4 md:grid-cols-3">
              <div><p className="mb-1 text-xs font-medium text-emerald-700">Strengths</p><Cited items={data.strengths} evidence={data.evidence} /></div>
              <div><p className="mb-1 text-xs font-medium text-amber-700">Gaps</p><Cited items={data.gaps} evidence={data.evidence} /></div>
              <div><p className="mb-1 text-xs font-medium text-rose-700">Risks</p><Cited items={data.risks} evidence={data.evidence} /></div>
            </div>
            {data.open_questions.length > 0 && (
              <div>
                <p className="mb-1 text-xs font-medium text-zinc-600">Still to find out</p>
                <ul className="list-disc pl-5 text-[13px] text-zinc-700">{data.open_questions.map((q, i) => <li key={i}>{q}</li>)}</ul>
              </div>
            )}
            <details className="text-xs text-zinc-500">
              <summary className="cursor-pointer">Evidence ({data.evidence.length})</summary>
              <ul className="mt-2 space-y-1">{data.evidence.map((e) => <li key={e.id}><b>{e.id}</b> [{e.source}] {e.text}</li>)}</ul>
            </details>
            {(data.policy_refs?.length ?? 0) > 0 && (
              <details className="text-xs text-zinc-500">
                <summary className="cursor-pointer">Company hiring policy considered ({data.policy_refs!.length})</summary>
                <ul className="mt-2 space-y-1">
                  {data.policy_refs!.map((p) => (
                    <li key={p.id}><b>{p.id}</b> {p.text}{p.document && <span className="text-zinc-400"> ({p.document}{p.page ? `, p.${p.page}` : ""})</span>}</li>
                  ))}
                </ul>
              </details>
            )}
          </div>
        )}
      </Panel>

      {data && (
        <Panel title="Skill verification" description={`Required skills verified: ${data.skill_verification.required_verified}. Sources: ${data.skill_verification.sources_checked.join(", ") || "none yet"}`}>
          {data.skill_verification.skills.length === 0 ? <EmptyNote>No skills on the resume or job.</EmptyNote> : (
            <div className="flex flex-wrap gap-1.5">
              {data.skill_verification.skills.map((s) => (
                <span key={s.skill} title={[...s.evidence_for.map((x) => `shown in ${x}`), ...s.evidence_against.map((x) => `missing in ${x}`)].join("; ") || SKILL_LABEL[s.status]}
                  className={cn("rounded-full border px-2 py-0.5 text-[12px]", SKILL_TONE[s.status])}>
                  {s.skill}{s.required ? " *" : ""} · {SKILL_LABEL[s.status]}
                </span>
              ))}
            </div>
          )}
        </Panel>
      )}

      {data && (
        <Panel title="Consistency across stages" description="Resume vs. phone screen vs. interviews. Things to ask about, not a verdict.">
          {data.consistency.findings.length === 0 ? (
            <EmptyNote>{data.consistency.status === "insufficient_evidence" ? data.consistency.message : "No inconsistencies found."}</EmptyNote>
          ) : (
            <ul className="space-y-3">
              {data.consistency.findings.map((f, i) => (
                <li key={i} className="text-[13px] text-zinc-700">
                  <p className="font-medium">{f.topic} <span className="text-[11px] font-normal text-zinc-400">({f.severity}, {f.method === "ai" ? "AI" : "rule"})</span></p>
                  <p className="text-xs text-zinc-500">{f.source_a}: “{f.quote_a}” · {f.source_b}: “{f.quote_b}”</p>
                  {f.suggested_question && <p className="text-xs text-blue-700">Ask: {f.suggested_question}</p>}
                </li>
              ))}
            </ul>
          )}
        </Panel>
      )}

      <AssessmentsPanel applicationId={applicationId} canAnalyze={canAnalyze} />
      {canDecide && <EmailDraftsPanel applicationId={applicationId} />}
      {canDecide && <SlotFinderPanel />}
    </div>
  );
}
