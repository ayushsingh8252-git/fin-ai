"use client";

/** Recruiter copilot (roadmap #13) + "my preferences" (recruiter memory, #23).
 * Scope follows the page: a candidate page asks about that candidate, a job
 * page about that job, anywhere else about the whole pipeline. Answers cite
 * numbered context items; hover a [C#] to see what it refers to. */
import { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import { Bot, Loader2, Send, Trash2, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  addMyPreference, askCopilot, deleteMyPreference, errorMessage, listMyPreferences,
  type CopilotAnswer, type RecruiterPreference,
} from "@/lib/recruitmentApi";
import { useRecruitment } from "./RecruitmentShell";

type Turn = { q: string; a: CopilotAnswer | null; error?: string };

const SCOPE_LABEL = { candidate: "this candidate", job: "this job", pipeline: "your whole pipeline" } as const;

function CitedText({ text, ctx }: { text: string; ctx: CopilotAnswer["context"] }) {
  const parts = text.split(/(\[C\d+\])/g);
  return (
    <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-zinc-800">
      {parts.map((p, i) => {
        const m = p.match(/^\[(C\d+)\]$/);
        if (!m) return <span key={i}>{p}</span>;
        const item = ctx.find((c) => c.id === m[1]);
        return (
          <span key={i} title={item ? `${item.source}: ${item.text}` : "Not in the context"}
            className="mx-0.5 cursor-help rounded bg-blue-50 px-1 text-[11px] font-medium text-blue-700">{m[1]}</span>
        );
      })}
    </p>
  );
}

function Preferences({ jobId }: { jobId?: string }) {
  const [items, setItems] = useState<RecruiterPreference[] | null>(null);
  const [text, setText] = useState("");
  const [forJob, setForJob] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    listMyPreferences(jobId)
      .then((r) => { if (!cancelled) setItems(r.preferences); })
      .catch((e) => { if (!cancelled) setError(errorMessage(e)); });
    return () => { cancelled = true; };
  }, [jobId]);

  const add = async () => {
    if (!text.trim()) return;
    try {
      const p = await addMyPreference(text.trim(), forJob ? jobId : undefined);
      setItems((cur) => [p, ...(cur || [])]);
      setText("");
      setError(null);
    } catch (e) { setError(errorMessage(e)); }
  };
  const remove = async (id: string) => {
    try {
      await deleteMyPreference(id);
      setItems((cur) => (cur || []).filter((p) => p.id !== id));
    } catch (e) { setError(errorMessage(e)); }
  };

  return (
    <div className="space-y-2 p-4">
      <p className="text-xs text-zinc-500">
        Things the copilot and AI email drafts should keep in mind. Only you see these, and they are never used to score candidates.
      </p>
      {error && <p className="text-xs text-rose-600">{error}</p>}
      <textarea value={text} onChange={(e) => setText(e.target.value)} maxLength={500} rows={2}
        placeholder="e.g. Prefer people who have shipped production ML"
        className="w-full rounded-md border border-zinc-200 p-2 text-[13px] focus:border-zinc-900 focus:outline-none" />
      <div className="flex items-center justify-between">
        {jobId ? (
          <label className="flex items-center gap-1.5 text-xs text-zinc-600">
            <input type="checkbox" checked={forJob} onChange={(e) => setForJob(e.target.checked)} /> Only for this job
          </label>
        ) : <span />}
        <Button size="sm" className="h-7 bg-zinc-900 text-xs text-white hover:bg-zinc-800" onClick={add} disabled={!text.trim()}>Save</Button>
      </div>
      <ul className="space-y-1.5 pt-1">
        {items === null && !error && <li className="text-xs text-zinc-400">Loading…</li>}
        {items?.length === 0 && <li className="text-xs text-zinc-400">No preferences saved yet.</li>}
        {items?.map((p) => (
          <li key={p.id} className="flex items-start justify-between gap-2 rounded-md border border-zinc-100 bg-zinc-50 px-2 py-1.5 text-[13px] text-zinc-700">
            <span>{p.text}{p.job_id && <span className="ml-1 text-[11px] text-zinc-400">(this job)</span>}</span>
            <button type="button" onClick={() => remove(p.id)} aria-label="Delete preference" className="text-zinc-400 hover:text-rose-600">
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function CopilotDrawer() {
  const { can } = useRecruitment();
  const params = useParams<{ jobId?: string; appId?: string }>();
  const jobId = params?.jobId;
  const appId = params?.appId && can("analyze") ? params.appId : undefined;
  const scope = appId ? "candidate" : jobId ? "job" : "pipeline";

  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<"ask" | "prefs">("ask");
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth" }); }, [turns]);

  if (!can("view")) return null;

  const ask = async (q: string) => {
    const text = q.trim();
    if (!text || busy) return;
    setQuestion("");
    setBusy(true);
    setTurns((t) => [...t, { q: text, a: null }]);
    try {
      const a = await askCopilot(text, { jobId, applicationId: appId });
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, a } : x)));
    } catch (e) {
      setTurns((t) => t.map((x, i) => (i === t.length - 1 ? { ...x, error: errorMessage(e) } : x)));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {!open && (
        <button type="button" onClick={() => setOpen(true)}
          className="fixed bottom-5 right-5 z-40 flex items-center gap-2 rounded-full bg-zinc-900 px-4 py-2.5 text-[13px] font-medium text-white shadow-lg hover:bg-zinc-800">
          <Bot className="h-4 w-4" /> Ask copilot
        </button>
      )}
      {open && (
        <aside className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-zinc-200 bg-white shadow-2xl" aria-label="Recruiting copilot">
          <div className="flex items-center justify-between border-b border-zinc-200 px-4 py-3">
            <div>
              <p className="text-sm font-semibold text-zinc-900">Recruiting copilot</p>
              <p className="text-[11px] text-zinc-500">Answers about {SCOPE_LABEL[scope]}, from your data. It recommends; you decide.</p>
            </div>
            <button type="button" onClick={() => setOpen(false)} aria-label="Close copilot" className="text-zinc-400 hover:text-zinc-900">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="flex gap-4 border-b border-zinc-100 px-4 text-[13px]">
            {(["ask", "prefs"] as const).map((t) => (
              <button key={t} type="button" onClick={() => setTab(t)}
                className={cn("border-b-2 py-2", tab === t ? "border-zinc-900 font-medium text-zinc-900" : "border-transparent text-zinc-500")}>
                {t === "ask" ? "Ask" : "My preferences"}
              </button>
            ))}
          </div>

          {tab === "prefs" ? <div className="flex-1 overflow-y-auto"><Preferences jobId={jobId} /></div> : (
            <>
              <div className="flex-1 space-y-4 overflow-y-auto p-4">
                {turns.length === 0 && (
                  <div className="space-y-2">
                    <p className="text-xs text-zinc-500">Try:</p>
                    {(scope === "candidate"
                      ? ["What are the biggest risks with this candidate?", "Which required skills are still unverified?"]
                      : scope === "job"
                        ? ["Who should I interview first, and why?", "Where are candidates getting stuck?"]
                        : ["Which job needs attention this week?", "How is the hiring funnel looking?"]
                    ).map((s) => (
                      <button key={s} type="button" onClick={() => ask(s)}
                        className="block w-full rounded-md border border-zinc-200 px-3 py-2 text-left text-[13px] text-zinc-700 hover:bg-zinc-50">{s}</button>
                    ))}
                  </div>
                )}
                {turns.map((t, i) => (
                  <div key={i} className="space-y-2">
                    <p className="ml-auto w-fit max-w-[85%] rounded-lg bg-zinc-900 px-3 py-2 text-[13px] text-white">{t.q}</p>
                    {!t.a && !t.error && <p className="flex items-center gap-1.5 text-xs text-zinc-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Reading your data…</p>}
                    {t.error && <p className="text-xs text-rose-600">{t.error}</p>}
                    {t.a && (
                      <div className="space-y-2 rounded-lg border border-zinc-200 p-3">
                        {t.a.answer ? <CitedText text={t.a.answer} ctx={t.a.context} /> : <p className="text-[13px] text-amber-700">{t.a.error}</p>}
                        {t.a.answer && !t.a.grounded && (
                          <p className="text-[11px] text-amber-700">This answer cites no recorded data. Treat it with care.</p>
                        )}
                        {t.a.follow_ups.length > 0 && (
                          <div className="flex flex-wrap gap-1.5">
                            {t.a.follow_ups.map((f) => (
                              <button key={f} type="button" onClick={() => ask(f)}
                                className="rounded-full border border-zinc-200 px-2 py-0.5 text-[11px] text-zinc-600 hover:bg-zinc-50">{f}</button>
                            ))}
                          </div>
                        )}
                        <details className="text-[11px] text-zinc-500">
                          <summary className="cursor-pointer">Data used ({t.a.context.length}{t.a.policy_refs.length ? ` + ${t.a.policy_refs.length} policy` : ""}{t.a.used_recruiter_preferences ? " + your preferences" : ""})</summary>
                          <ul className="mt-1 space-y-0.5">
                            {t.a.context.map((c) => <li key={c.id}><b>{c.id}</b> [{c.source}] {c.text}</li>)}
                            {t.a.policy_refs.map((p) => <li key={p.id}><b>{p.id}</b> [policy{p.document ? `: ${p.document}${p.page ? ` p.${p.page}` : ""}` : ""}] {p.text}</li>)}
                          </ul>
                        </details>
                      </div>
                    )}
                  </div>
                ))}
                <div ref={endRef} />
              </div>
              <form className="flex gap-2 border-t border-zinc-200 p-3" onSubmit={(e) => { e.preventDefault(); ask(question); }}>
                <input value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000}
                  placeholder={`Ask about ${SCOPE_LABEL[scope]}…`}
                  className="h-9 flex-1 rounded-md border border-zinc-200 px-3 text-[13px] focus:border-zinc-900 focus:outline-none" />
                <Button type="submit" disabled={busy || question.trim().length < 2} className="h-9 bg-zinc-900 px-3 text-white hover:bg-zinc-800" aria-label="Ask">
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
                </Button>
              </form>
            </>
          )}
        </aside>
      )}
    </>
  );
}
