"use client";

import { useEffect, useState } from "react";
import { getApiBaseUrl } from "@/lib/apiConfig";
import type { ReportMeta, Sections } from "./types";

const API_URL = getApiBaseUrl();

/** Loads a report and follows its Server-Sent Events stream until every
 * section has arrived. Sections already saved arrive first (replayed), so a
 * page refresh mid-run picks up where it left off. The caller remounts its
 * component per report (key={reportId}), so state starts fresh for each one. */
export function useReportStream(reportId: string) {
  const [meta, setMeta] = useState<ReportMeta | null>(null);
  const [sections, setSections] = useState<Sections>({});
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    let source: EventSource | null = null;

    (async () => {
      try {
        const res = await fetch(`${API_URL}/api/v1/students/reports/${reportId}`);
        const data = await res.json().catch(() => ({}));
        if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Couldn't load this report.");
        if (cancelled) return;
        setMeta(data as ReportMeta);
        setSections((data as ReportMeta).sections || {});
      } catch (e) {
        if (!cancelled) setError(e instanceof Error ? e.message : "Couldn't load this report.");
        return;
      }

      source = new EventSource(`${API_URL}/api/v1/students/reports/${reportId}/stream`);
      source.addEventListener("section", (evt) => {
        try {
          const { name, data } = JSON.parse((evt as MessageEvent).data) as { name: keyof Sections; data: unknown };
          setSections((prev) => ({ ...prev, [name]: data }));
        } catch {}
      });
      source.addEventListener("done", () => {
        setDone(true);
        source?.close();
      });
      // EventSource reconnects by itself after a dropped connection; the
      // server replays saved sections, so nothing is lost.
      source.onerror = () => {
        if (source?.readyState === EventSource.CLOSED && !cancelled) setError("Lost connection to the report. Refresh to continue.");
      };
    })();

    return () => {
      cancelled = true;
      source?.close();
    };
  }, [reportId]);

  return { meta, sections, setSections, done, error };
}

export async function createReport(form: {
  resume: File;
  roleTitle: string;
  jdText: string;
  companyName: string;
  companyUrl: string;
}): Promise<string> {
  const body = new FormData();
  body.append("resume", form.resume);
  body.append("role_title", form.roleTitle);
  body.append("jd_text", form.jdText);
  body.append("company_name", form.companyName);
  body.append("company_url", form.companyUrl);
  const res = await fetch(`${API_URL}/api/v1/students/reports`, { method: "POST", body });
  const data = await res.json().catch(() => ({}));
  if (res.status === 429) throw new Error(typeof data.detail === "string" ? data.detail : "You've hit the free limit for now — try again later.");
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Couldn't start the report.");
  return (data as { id: string }).id;
}

export const resumeDownloadUrl = (reportId: string, version: number, fmt: "pdf" | "docx") =>
  `${API_URL}/api/v1/students/reports/${reportId}/resume/${version}.${fmt}`;

export async function newResumeVersion(reportId: string) {
  const res = await fetch(`${API_URL}/api/v1/students/reports/${reportId}/resume-versions`, { method: "POST" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Couldn't create a new version.");
  return data;
}
