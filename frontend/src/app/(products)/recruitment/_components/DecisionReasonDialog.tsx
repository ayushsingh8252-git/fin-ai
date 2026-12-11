"use client";

import { useCallback, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { REJECT_REASONS, type Stage } from "@/lib/recruitmentApi";

export interface DecisionReason {
  code: string;
  note: string;
}

/** Asks the recruiter why they are rejecting a candidate. The backend
 *  requires a reason code for every rejection (roadmap #27), so the
 *  decision history says why, not only what. Usage:
 *    const { ask, dialog } = useDecisionReason();
 *    const reason = await ask("REJECTED"); if (!reason) return;  // cancelled
 *    ...render {dialog} somewhere in the tree. */
export function useDecisionReason() {
  const [open, setOpen] = useState<{ stage: Stage; count: number } | null>(null);
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const resolver = useRef<((r: DecisionReason | null) => void) | null>(null);

  const ask = useCallback((stage: Stage, count = 1): Promise<DecisionReason | null> => {
    if (stage !== "REJECTED") return Promise.resolve({ code: "", note: "" });
    setCode("");
    setNote("");
    setOpen({ stage, count });
    return new Promise((resolve) => {
      resolver.current = resolve;
    });
  }, []);

  const close = (value: DecisionReason | null) => {
    setOpen(null);
    resolver.current?.(value);
    resolver.current = null;
  };

  const dialog = open ? (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/40 p-4" role="dialog" aria-modal="true">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (code) close({ code, note: note.trim() });
        }}
        className="w-full max-w-md space-y-4 rounded-xl border border-zinc-200 bg-white p-5 shadow-xl"
      >
        <div>
          <h2 className="text-sm font-semibold text-zinc-900">
            Why are you rejecting {open.count > 1 ? `${open.count} candidates` : "this candidate"}?
          </h2>
          <p className="mt-0.5 text-xs text-zinc-500">Saved in the decision history with the scores at this moment.</p>
        </div>
        <div className="grid grid-cols-1 gap-1.5">
          {REJECT_REASONS.map((r) => (
            <label key={r.code} className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-[13px] text-zinc-700 hover:bg-zinc-50">
              <input type="radio" name="reason" value={r.code} checked={code === r.code} onChange={() => setCode(r.code)} />
              {r.label}
            </label>
          ))}
        </div>
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={500}
          placeholder={code === "other" ? "Required: describe the reason" : "Optional note"}
          className="h-20 w-full rounded-md border border-zinc-200 p-2 text-[13px] focus:border-blue-500 focus:outline-none"
        />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="outline" onClick={() => close(null)} className="h-8 text-xs">Cancel</Button>
          <Button type="submit" disabled={!code || (code === "other" && !note.trim())} className="h-8 bg-rose-600 text-xs text-white hover:bg-rose-700">
            Reject
          </Button>
        </div>
      </form>
    </div>
  ) : null;

  return { ask, dialog };
}
