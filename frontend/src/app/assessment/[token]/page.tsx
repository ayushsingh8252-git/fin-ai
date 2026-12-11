"use client";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { CheckCircle2, Loader2 } from "lucide-react";
import { getApiBaseUrl } from "@/lib/apiConfig";

interface PublicAssessment {
  role_title: string | null;
  title: string | null;
  duration: string | null;
  requirements: string[];
  submission: string | null;
  status: "open" | "submitted";
}

/** Candidate-facing take-home assessment page. No sign-in: the link's
 *  token is the credential (backend api/assessments_public.py). */
export default function AssessmentPage() {
  const { token } = useParams<{ token: string }>();
  const [data, setData] = useState<PublicAssessment | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState<"github" | "code">("github");
  const [content, setContent] = useState("");
  const [sending, setSending] = useState(false);
  const [done, setDone] = useState(false);

  useEffect(() => {
    fetch(`${getApiBaseUrl()}/api/v1/assessments/public/${token}`)
      .then(async (r) => (r.ok ? r.json() : Promise.reject((await r.json().catch(() => ({}))).detail || "This link is not valid.")))
      .then(setData)
      .catch((e) => setError(String(e)));
  }, [token]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSending(true);
    setError(null);
    try {
      const r = await fetch(`${getApiBaseUrl()}/api/v1/assessments/public/${token}/submit`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, content: content.trim() }),
      });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail || "Submission failed.");
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSending(false);
    }
  };

  return (
    <main className="mx-auto max-w-2xl space-y-6 px-4 py-12">
      {!data && !error && <Loader2 className="h-5 w-5 animate-spin text-blue-600" />}
      {error && !data && <p className="text-sm text-rose-600">{error}</p>}
      {data && (
        <>
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-zinc-500">{data.role_title}</p>
            <h1 className="mt-1 text-2xl font-semibold text-zinc-900">{data.title || "Technical assessment"}</h1>
            {data.duration && <p className="mt-1 text-sm text-zinc-500">Time allowed: {data.duration}</p>}
          </div>
          <section className="rounded-lg border border-zinc-200 bg-white p-5">
            <h2 className="mb-2 text-sm font-semibold text-zinc-900">What to build</h2>
            <ul className="list-disc space-y-1 pl-5 text-sm text-zinc-700">
              {data.requirements.map((r, i) => <li key={i}>{r}</li>)}
            </ul>
          </section>
          {done || data.status === "submitted" ? (
            <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
              <CheckCircle2 className="h-4 w-4" /> Your submission was received. The hiring team will be in touch.
            </div>
          ) : (
            <form onSubmit={submit} className="space-y-3 rounded-lg border border-zinc-200 bg-white p-5">
              <div className="flex gap-4 text-sm">
                <label className="flex items-center gap-1.5"><input type="radio" checked={kind === "github"} onChange={() => setKind("github")} /> Public GitHub repository</label>
                <label className="flex items-center gap-1.5"><input type="radio" checked={kind === "code"} onChange={() => setKind("code")} /> Paste code</label>
              </div>
              {kind === "github" ? (
                <input value={content} onChange={(e) => setContent(e.target.value)} placeholder="https://github.com/you/your-repo"
                  className="h-10 w-full rounded-md border border-zinc-200 px-3 text-sm focus:border-blue-500 focus:outline-none" />
              ) : (
                <textarea value={content} onChange={(e) => setContent(e.target.value)} placeholder="Paste your solution here"
                  className="h-64 w-full rounded-md border border-zinc-200 p-3 font-mono text-xs focus:border-blue-500 focus:outline-none" />
              )}
              {error && <p className="text-sm text-rose-600">{error}</p>}
              <button type="submit" disabled={!content.trim() || sending}
                className="inline-flex h-10 items-center rounded-md bg-blue-600 px-4 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50">
                {sending && <Loader2 className="mr-1.5 h-4 w-4 animate-spin" />}Submit (one time only)
              </button>
            </form>
          )}
        </>
      )}
    </main>
  );
}
