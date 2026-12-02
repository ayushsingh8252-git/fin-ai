"use client";

import { useState } from "react";
import { ChevronDown, Copy, Check, Lightbulb, Target, BookOpen } from "lucide-react";
import type { PracticeCoaching as Coaching } from "./types";

function scoreColor(v: number | null) {
  if (v === null) return "text-zinc-400";
  return v >= 70 ? "text-emerald-600" : v >= 45 ? "text-amber-600" : "text-red-500";
}

function Score({ label, value, hint }: { label: string; value: number | null; hint: string }) {
  return (
    <div className="rounded-xl border border-zinc-100 bg-zinc-50/60 p-3" title={hint}>
      <p className="text-[10px] uppercase tracking-wide text-zinc-400">{label}</p>
      <p className={`mt-0.5 text-lg font-bold ${scoreColor(value)}`}>{value === null ? "—" : `${value}%`}</p>
      <p className="text-[10px] text-zinc-400 leading-snug">{hint}</p>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={() => {
        void navigator.clipboard.writeText(text).then(() => {
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1500);
        });
      }}
      className="inline-flex items-center gap-1 rounded-md border border-zinc-200 bg-white px-2 py-1 text-[11px] font-medium text-zinc-600 hover:bg-zinc-50"
    >
      {copied ? <Check className="h-3 w-3 text-emerald-600" /> : <Copy className="h-3 w-3" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

/** Students > Mock Interview coaching (services/practice_coaching.py). The
 * question and answer text shown per item is the real transcript — only the
 * feedback is model-written. */
export default function PracticeCoaching({ coaching }: { coaching: Coaching }) {
  const [open, setOpen] = useState<number | null>(0);

  return (
    <div className="mt-6 space-y-5 border-t border-zinc-100 pt-5">
      <div>
        <p className="text-[10px] font-semibold uppercase tracking-wide text-zinc-400 mb-2">Coaching scores</p>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          <Score label="Technical accuracy" value={coaching.technical_accuracy_score} hint="Correctness and depth of what you explained" />
          <Score label="Answer structure (STAR)" value={coaching.answer_structure_score} hint="Situation → Task → Action → Result" />
        </div>
        {coaching.confidence_from_wording && (
          <p className="mt-2.5 text-xs text-zinc-600">
            <span className="font-semibold text-zinc-700">Confidence (from your wording only): </span>
            {coaching.confidence_from_wording}
          </p>
        )}
      </div>

      {coaching.per_question.length > 0 && (
        <div>
          <p className="text-[10px] font-semibold uppercase tracking-wide text-zinc-400 mb-2">Question by question</p>
          <div className="divide-y divide-zinc-100 rounded-xl border border-zinc-200">
            {coaching.per_question.map((q, i) => (
              <div key={i}>
                <button
                  type="button"
                  onClick={() => setOpen(open === i ? null : i)}
                  aria-expanded={open === i}
                  className="flex w-full items-start gap-3 px-3.5 py-3 text-left hover:bg-zinc-50"
                >
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-zinc-100 text-[10px] font-bold text-zinc-600">{i + 1}</span>
                  <span className="flex-1 text-xs font-medium text-zinc-800">{q.question}</span>
                  <span className={`shrink-0 text-xs font-bold ${scoreColor(q.star_score)}`}>
                    {q.star_score === null ? "—" : `${q.star_score}%`}
                  </span>
                  <ChevronDown className={`h-4 w-4 shrink-0 text-zinc-400 transition-transform ${open === i ? "rotate-180" : ""}`} />
                </button>
                {open === i && (
                  <div className="space-y-3 px-3.5 pb-4 pl-11 text-xs">
                    <div>
                      <p className="text-[10px] font-semibold uppercase tracking-wide text-zinc-400">What you said</p>
                      <p className="mt-0.5 italic text-zinc-600">&ldquo;{q.answer}&rdquo;</p>
                    </div>
                    {q.what_worked && (
                      <p><span className="font-semibold text-emerald-700">What worked: </span><span className="text-zinc-700">{q.what_worked}</span></p>
                    )}
                    {q.what_was_missing && (
                      <p><span className="font-semibold text-amber-700">What was missing: </span><span className="text-zinc-700">{q.what_was_missing}</span></p>
                    )}
                    {q.stronger_answer && (
                      <div className="rounded-lg border border-blue-100 bg-blue-50/60 p-3">
                        <div className="mb-1 flex items-center justify-between gap-2">
                          <p className="text-[10px] font-bold uppercase tracking-wide text-blue-600">A stronger answer</p>
                          <CopyButton text={q.stronger_answer} />
                        </div>
                        <p className="leading-relaxed text-zinc-700">{q.stronger_answer}</p>
                        <p className="mt-1.5 text-[10px] text-zinc-400">Built only from what you said and your resume. Fill every [bracketed part] with your own real details — don&rsquo;t say anything you didn&rsquo;t do.</p>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {coaching.knowledge_gaps.length > 0 && (
          <div>
            <p className="mb-1.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-amber-600">
              <Target className="h-3.5 w-3.5" /> Knowledge gaps vs. the job
            </p>
            <ul className="space-y-1.5">
              {coaching.knowledge_gaps.map((g) => (
                <li key={g.skill} className="text-xs text-zinc-600">
                  <span className="font-semibold text-zinc-800">{g.skill}</span>
                  {g.evidence && <span className="text-zinc-500"> — {g.evidence}</span>}
                </li>
              ))}
            </ul>
          </div>
        )}
        {coaching.practice_next.length > 0 && (
          <div>
            <p className="mb-1.5 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wide text-blue-600">
              <BookOpen className="h-3.5 w-3.5" /> Practice these next
            </p>
            <ol className="list-decimal space-y-1 pl-4">
              {coaching.practice_next.map((q) => (
                <li key={q} className="text-xs text-zinc-700">{q}</li>
              ))}
            </ol>
          </div>
        )}
      </div>

      <p className="flex items-start gap-1.5 text-[11px] text-zinc-400">
        <Lightbulb className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        AI feedback on a practice run — use it as coaching, not as a prediction of any real hiring decision.
      </p>
    </div>
  );
}
