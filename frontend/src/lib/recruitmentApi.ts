/* Typed client for the HR recruitment API (backend: api/recruitment.py).
 *
 * The rest of this app hand-rolls fetch() at every call site. Recruitment has
 * a dozen endpoints and the same error handling everywhere, so it gets one
 * module. Nothing here invents data: every value comes from the backend, and
 * errors are turned into sentences an HR user can act on rather than status
 * codes. */

import { getAuthHeaders } from "@/lib/auth";
import { getApiBaseUrl } from "@/lib/apiConfig";

export function getBase(): string {
  const api = getApiBaseUrl();
  return api ? `${api}/api/v1/recruitment` : "/api/v1/recruitment";
}

// ── Types ───────────────────────────────────────────────────────────────

export type Stage =
  | "PROCESSING" | "APPLIED" | "SCREENING" | "SHORTLISTED" | "INTERVIEW"
  | "SELECTED" | "OFFER" | "HIRED" | "REJECTED" | "WITHDRAWN";

export type UserRole = "hr_admin" | "recruiter" | "hiring_manager" | "interviewer";

export interface Me {
  id: string;
  email: string;
  name: string | null;
  role: UserRole;
  permissions: string[];
}

export interface Job {
  id: string;
  title: string;
  department: string | null;
  location: string | null;
  description: string | null;
  jd_text: string | null;
  min_experience_years: number | null;
  must_have_skills: string[];
  preferred_skills: string[];
  status: "open" | "draft" | "closed";
  created_by: string | null;
  created_at: string | null;
  pipeline: Partial<Record<Stage, number>>;
  total_candidates: number;
}

export interface JobInput {
  title: string;
  department?: string;
  location?: string;
  description?: string;
  jd_text?: string;
  min_experience_years?: number | null;
  must_have_skills?: string[];
  preferred_skills?: string[];
  status?: "open" | "draft" | "closed";
}

/** An AI-derived value together with how trustworthy it is. The UI must never
 * show `value` as an AI result unless `status` is "computed". */
export interface Score {
  value: number | null;
  status: "computed" | "degraded" | "not_computed";
  source: "llm" | "deterministic" | "derived" | null;
  reason: string | null;
}

export type AnalysisStatus = "pending" | "running" | "completed" | "partial" | "failed";

export interface CandidateBrief {
  id: string;
  name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  current_role: string | null;
  experience_text: string | null;
  experience_years: number | null;
  skills: string[];
  has_resume: boolean;
}

export interface ApplicationRow {
  id: string;
  job_id: string;
  stage: Stage;
  candidate: CandidateBrief;
  scores: { ats_score: Score; match_score: Score; skill_match_score: Score };
  recommendation: string | null;
  analysis_status: AnalysisStatus;
  analysis_error: string | null;
  created_at: string | null;
}

export type CandidateApplication = ApplicationRow;

export interface CandidatePage {
  total: number;
  page: number;
  page_size: number;
  items: ApplicationRow[];
}

export interface CandidateQuery {
  q?: string;
  stage?: Stage[];
  minMatch?: number;
  minExperience?: number;
  skills?: string[];
  sort?: "match_score" | "ats_score" | "skill_match_score" | "created_at" | "stage" | "name";
  order?: "asc" | "desc";
  page?: number;
  pageSize?: number;
}

// ── Candidate 360 ───────────────────────────────────────────────────────

export interface CandidateProfile {
  id: string;
  name: string | null;
  email: string | null;
  phone: string | null;
  location: string | null;
  current_role: string | null;
  experience_text: string | null;
  experience_years: number | null;
  skills: string[];
  education: EducationEntry[];
  /** Resume-parsed recruiter summary; null when not extracted. */
  summary: string | null;
  /** Real employers parsed from the resume, most recent first. */
  work_history: WorkHistoryEntry[];
  /** Fictional record from the demo seeder, not a real applicant. */
  is_demo: boolean;
  has_resume: boolean;
  resume_filename: string | null;
}

export interface WorkHistoryEntry {
  company: string;
  title: string | null;
  start: string | null;
  end: string | null;
  is_current: boolean;
}

export interface EducationEntry {
  institution?: string | null;
  degree?: string | null;
  years?: string | null;
}

export interface AnalysisDetail {
  ai_summary: string | null;
  ai_summary_provenance: Score;
  matched_skills: string[];
  missing_skills: string[];
  recommendation: string | null;
  analysis_status: AnalysisStatus;
  analysis_error: string | null;
}

export interface FraudScanInfo {
  id: string;
  status: string;
  result: Record<string, unknown>;
  created_at: string | null;
}

export interface ScreeningResultInfo {
  id: string;
  source: string;
  verdict: string | null;
  jd_match_score: number | null;
  strengths: string[];
  gaps: string[];
  summary: string | null;
  details: Record<string, unknown>;
  created_at: string | null;
}

export interface ScreeningInfo {
  session_id: string;
  session_status: string;
  results: ScreeningResultInfo[];
}

export type InterviewMode = "ai_screening" | "telephonic" | "human";

export interface InterviewInfo {
  id: string;
  mode: InterviewMode | string;
  status: string; // scheduled | dialing | in_progress | completed | failed
  status_detail: string | null;
  scheduled_at: string | null;
  duration_minutes: number | null;
  interviewer_email: string | null;
  meet_link: string | null;
  calendar_event_id: string | null;
  calendar_html_link: string | null;
  candidate_link: string | null;
  screening_session_id: string | null;
  call_record_id: string | null;
  completed_at: string | null;
  created_at: string | null;
  has_report: boolean;
}

/** What actually happened for one external step of scheduling. */
export interface ScheduleStep {
  status: "created" | "sent" | "placed" | "queued" | "failed" | "skipped" | string;
  error?: string;
  detail?: string;
  html_link?: string | null;
  meet_url?: string | null;
  http_status?: number;
}

export interface ScheduleInterviewResponse {
  interview: InterviewInfo;
  steps: { calendar?: ScheduleStep; email?: ScheduleStep; call?: ScheduleStep };
}

export interface InterviewTurn {
  role: "interviewer" | "candidate" | string;
  text: string;
}

export interface InterviewReport {
  interview: InterviewInfo;
  candidate: { id: string; name: string | null; email: string | null } | null;
  job: { id: string; title: string; department: string | null } | null;
  report_available: boolean;
  evaluation: {
    summary: string | null;
    recommendation: string | null;
    overall_score: number | null;
    communication_score: number | null;
    relevance_score: number | null;
    confidence_score: number | null;
    strengths: string[];
    areas_for_improvement: string[];
    matched_skills: string[];
    missing_skills: string[];
    key_takeaway: string | null;
    suggested_next_step: string | null;
    generated_at: string | null;
  } | null;
  transcript: InterviewTurn[];
  transcript_verified: boolean | null;
  session: {
    status: string | null;
    started_at: string | null;
    completed_at: string | null;
    duration_sec: number | null;
    error: string | null;
  } | null;
  client_reported: {
    integrity_score: number | null;
    proctor_flags_count: number | null;
    time_taken_sec: number | null;
  } | null;
}

export interface ActivityEvent {
  id: string;
  event_type: string;
  summary: string;
  actor_type: string;
  actor_user_id: string | null;
  payload: Record<string, unknown>;
  created_at: string | null;
}

export interface JobBrief {
  id: string;
  title: string;
  department: string | null;
  location: string | null;
  status: string;
}

export interface Application360 {
  application: {
    id: string;
    job_id: string;
    stage: Stage;
    scores: { ats_score: Score; match_score: Score; skill_match_score: Score };
    analysis: AnalysisDetail;
    score_provenance: Record<string, unknown>;
    created_at: string | null;
  };
  candidate: CandidateProfile;
  job: JobBrief | null;
  fraud: FraudScanInfo | null;
  screening: ScreeningInfo | null;
  interviews: InterviewInfo[];
  offers?: OfferInfo[];
  whatsapp_messages?: WhatsAppMessageItem[];
  telephonic_calls?: TelephonicCallItem[];
  activity: ActivityEvent[];
}

export interface WhatsAppMessageItem {
  id: string;
  wamid?: string | null;
  direction: "outbound" | "inbound" | string;
  to_number: string;
  from_number?: string | null;
  message_type?: string;
  body: string;
  status: "queued" | "sent" | "delivered" | "read" | "failed" | string;
  error_message?: string | null;
  is_configured?: boolean;
  created_at: string | null;
}

export interface TelephonicCallItem {
  id: string;
  to_number: string;
  candidate_name: string;
  role_title: string;
  status: "queued" | "in-progress" | "completed" | "failed" | string;
  duration_sec?: number | null;
  communication_score?: number | null;
  relevance_score?: number | null;
  confidence_score?: number | null;
  evaluation_summary?: string | null;
  transcript: Array<{ role: "agent" | "candidate" | string; text: string }>;
  is_configured?: boolean;
  created_at: string | null;
}

export interface OfferInfo {
  id: string;
  application_id: string;
  status: "draft" | "sent" | "accepted" | "rejected" | "rescinded";
  salary: number | null;
  currency: string;
  equity: string | null;
  role_title: string | null;
  start_date: string | null;
  expiry_date: string | null;
  notes: string | null;
  created_at: string | null;
}

export interface InboxItem {
  id: string;
  category: "high_match" | "screening_ready" | "fraud_alert" | string;
  priority: "urgent" | "high" | "medium" | "low";
  title: string;
  description: string;
  application_id: string;
  job_id: string;
  candidate_name: string;
  job_title: string;
  created_at: string | null;
}

export interface InboxResponse {
  total_count: number;
  urgent_count: number;
  items: InboxItem[];
}

export interface WorkflowTemplate {
  id: string;
  name: string;
  description: string;
  icon: string;
  default_params: Record<string, unknown>;
  steps: Array<{ name: string; action: string }>;
}

export interface WorkflowRunItem {
  id: string;
  job_id: string | null;
  workflow_type: string;
  title: string;
  status: "queued" | "running" | "awaiting_approval" | "completed" | "failed" | "cancelled";
  total_steps: number;
  completed_steps: number;
  current_step_name: string | null;
  summary: string | null;
  parameters: Record<string, unknown>;
  results: Record<string, unknown>;
  error: string | null;
  created_at: string | null;
  updated_at: string | null;
  steps: Array<{
    id: string;
    step_index: number;
    name: string;
    action: string;
    status: string;
    error: string | null;
    started_at: string | null;
    completed_at: string | null;
  }>;
}

export interface FraudScanResponse {
  id: string;
  status: string;
  result: Record<string, unknown>;
  created_at: string | null;
}

export interface ScreeningInviteResponse {
  session_id: string;
  interview_link: string;
  email_sent: boolean;
  message: string;
}

export interface BulkStageResponse {
  results: Array<{
    application_id: string;
    status: "ok" | "error";
    error?: string;
  }>;
}


export type UploadStatus = "queued" | "processing" | "parsed" | "duplicate" | "failed";

export interface UploadRow {
  id: string;
  filename: string;
  status: UploadStatus;
  error: string | null;
  candidate_id: string | null;
  application_id: string | null;
  attempts: number;
  retryable: boolean;
}

export interface UploadResponse {
  batch_id: string;
  accepted: number;
  rejected: { filename: string; reason: string }[];
  uploads: UploadRow[];
}

export interface BatchStatus {
  batch_id: string;
  job_id: string;
  total: number;
  counts: Record<UploadStatus, number>;
  done: boolean;
  oldest_queued_at: string | null;
  uploads: UploadRow[];
}

// ── Errors ──────────────────────────────────────────────────────────────

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/** FastAPI returns `detail` as a string for our own errors and as a list of
 * {loc,msg} objects for request-validation failures. */
function detailToText(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : null))
      .filter(Boolean);
    return parts.length ? parts.join(" ") : null;
  }
  return null;
}

function friendlyStatus(status: number, detail: string | null): string {
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 403) return detail || "Your role does not have access to this.";
  if (status === 404) return detail || "We couldn't find that. It may have been removed, or you may not have access.";
  if (status === 413) return detail || "That upload is too large.";
  if (status === 429) return "You're doing that too quickly. Wait a moment and try again.";
  if (status >= 500) return "Something went wrong on our side. Your data is safe. Please try again.";
  return detail || "That didn't work. Please try again.";
}

/** Message safe to show an HR user for any thrown value. */
export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof DOMException && err.name === "AbortError") return "The request took too long. Please try again.";
  return "We couldn't reach the server. Check your connection and try again. Nothing was lost.";
}

async function parseError(res: Response): Promise<ApiError> {
  let detail: string | null = null;
  try {
    detail = detailToText((await res.json())?.detail);
  } catch {
    /* body was not JSON */
  }
  return new ApiError(friendlyStatus(res.status, detail), res.status);
}

// ── Transport ───────────────────────────────────────────────────────────

const REQUEST_TIMEOUT_MS = 30_000;

async function request<T>(path: string, init: RequestInit = {}, timeoutMs = REQUEST_TIMEOUT_MS): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${getBase()}${path}`, {
      ...init,
      signal: init.signal ?? controller.signal,
      headers: {
        ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...getAuthHeaders(),
        ...init.headers,
      },
    });
    if (!res.ok) throw await parseError(res);
    return (await res.json()) as T;
  } finally {
    window.clearTimeout(timer);
  }
}

function qs(params: Record<string, string | number | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

// ── Endpoints ───────────────────────────────────────────────────────────

export const getMe = () => request<Me>("/me");

export const listJobs = () => request<{ jobs: Job[] }>("/jobs").then((r) => r.jobs);
export const getJob = (jobId: string) => request<Job>(`/jobs/${jobId}`);
export const createJob = (body: JobInput) =>
  request<Job>("/jobs", { method: "POST", body: JSON.stringify(body) });
export const updateJob = (jobId: string, body: Partial<JobInput>) =>
  request<Job>(`/jobs/${jobId}`, { method: "PATCH", body: JSON.stringify(body) });
export const deleteJob = (jobId: string) =>
  request<{ status: string; message: string }>(`/jobs/${jobId}`, { method: "DELETE" });

export function listCandidates(jobId: string, q: CandidateQuery = {}, signal?: AbortSignal) {
  return request<CandidatePage>(
    `/jobs/${jobId}/candidates${qs({
      q: q.q,
      stage: q.stage?.join(","),
      min_match: q.minMatch,
      min_experience: q.minExperience,
      skills: q.skills?.join(","),
      sort: q.sort,
      order: q.order,
      page: q.page,
      page_size: q.pageSize !== undefined ? Math.min(100, Math.max(1, q.pageSize)) : undefined,
    })}`,
    { signal },
  );
}

// Must match services/recruitment_service.REJECT_REASON_CODES; the backend
// refuses a rejection without one of these (roadmap #27).
export const REJECT_REASONS: { code: string; label: string }[] = [
  { code: "skills_gap", label: "Missing required skills" },
  { code: "experience_gap", label: "Not enough relevant experience" },
  { code: "failed_assessment", label: "Assessment below the bar" },
  { code: "failed_interview", label: "Interview below the bar" },
  { code: "communication", label: "Communication not at the level needed" },
  { code: "fraud_concern", label: "Document or identity concern" },
  { code: "salary_mismatch", label: "Salary expectations do not match" },
  { code: "location_mismatch", label: "Location or work-mode mismatch" },
  { code: "position_filled", label: "Position filled or closed" },
  { code: "candidate_unresponsive", label: "Candidate did not respond" },
  { code: "other", label: "Other (see note)" },
];

export const setStage = (applicationId: string, stage: Stage, reason?: string, reasonCode?: string) =>
  request<ApplicationRow>(`/applications/${applicationId}/stage`, {
    method: "POST",
    body: JSON.stringify({ stage, reason: reason || null, reason_code: reasonCode || null }),
  });

export const getApplication360 = (applicationId: string) =>
  request<Application360>(`/applications/${applicationId}/360`);

export const getApplicationActivity = (applicationId: string, limit = 100) =>
  request<{ items: ActivityEvent[] }>(`/applications/${applicationId}/activity?limit=${limit}`);

export const triggerFraudScan = (applicationId: string) =>
  request<FraudScanResponse>(`/applications/${applicationId}/fraud`, { method: "POST" });

export const sendScreeningInvite = (applicationId: string, jdText?: string) =>
  request<ScreeningInviteResponse>(`/applications/${applicationId}/screening-invite`, {
    method: "POST",
    body: JSON.stringify({ jd_text: jdText || null }),
  });

export const bulkSetStage = (applicationIds: string[], stage: Stage, reason?: string, reasonCode?: string) =>
  request<BulkStageResponse>(`/bulk/stage`, {
    method: "POST",
    body: JSON.stringify({ application_ids: applicationIds, stage, reason: reason || null, reason_code: reasonCode || null }),
  });

// ── P1: hiring loop ───────────────────────────────────────────────────

export interface GeneratedJD {
  title: string;
  summary: string;
  responsibilities: string[];
  must_have_skills: string[];
  preferred_skills: string[];
  min_experience_years: number | null;
  qualifications: string[];
  jd_text: string;
}

export const generateJobDescription = (body: {
  title: string; notes?: string; department?: string; location?: string; seniority?: string; must_have_skills?: string[];
}) => request<GeneratedJD>(`/jobs/generate-jd`, { method: "POST", body: JSON.stringify(body) }, 90_000);

export interface RankedCandidate {
  application_id: string;
  candidate_id: string | null;
  candidate_name: string | null;
  stage: Stage;
  composite_score: number | null;
  coverage: string;
  signals: { resume_match: number | null; interview: number | null; assessment: number | null };
  fraud_flagged: boolean;
  fraud_verdict: string | null;
  explanation: string[];
  rank: number | null;
}

export interface JobRanking {
  job_id: string;
  weights: { resume_match: number; interview: number; assessment: number };
  ranked: RankedCandidate[];
  unscored: number;
}

export const getJobRanking = (jobId: string) => request<JobRanking>(`/jobs/${jobId}/ranking`);

export const setRankingWeights = (jobId: string, w: { resume_match: number; interview: number; assessment: number }) =>
  request<{ job_id: string; weights: JobRanking["weights"] }>(`/jobs/${jobId}/ranking-weights`, {
    method: "PUT", body: JSON.stringify(w),
  });

export interface SkillCheck {
  skill: string; claimed: boolean; required: boolean;
  status: "verified" | "contradicted" | "unverified" | "not_claimed";
  evidence_for: string[]; evidence_against: string[];
}

export interface ConsistencyFinding {
  topic: string; source_a: string; quote_a: string; source_b: string; quote_b: string;
  severity: string; suggested_question: string; method: "rule" | "ai";
}

export interface DecisionSummary {
  application_id: string;
  /** Company hiring rules given to the AI as context (roadmap #24). */
  policy_refs?: { id: string; text: string; document: string | null; page: number | null }[];
  generated_by: "ai" | "rules" | "none";
  headline: string;
  strengths: { point: string; evidence: string[] }[];
  gaps: { point: string; evidence: string[] }[];
  risks: { point: string; evidence: string[] }[];
  open_questions: string[];
  recommendation: "Advance" | "Hold for more evidence" | "Do not advance" | null;
  recommendation_reason: string | null;
  evidence: { id: string; source: string; text: string }[];
  ranking: RankedCandidate;
  skill_verification: {
    sources_checked: string[]; has_evidence: boolean; counts: Record<string, number>;
    required_verified: string; skills: SkillCheck[];
  };
  consistency: { status: string; message?: string; findings: ConsistencyFinding[]; consistent_points: string[] };
}

export const getDecisionSummary = (applicationId: string) =>
  request<DecisionSummary>(`/applications/${applicationId}/decision-summary`, {}, 120_000);

export interface AssessmentItem {
  id: string;
  application_id: string;
  status: "sent" | "submitted" | "evaluated";
  assignment: { title?: string; duration?: string; requirements?: string[]; submission?: string };
  kind: "github" | "code" | null;
  language: string | null;
  repo_url: string | null;
  score: number | null;
  submit_link?: string;
  evaluation: {
    overall_score: number | null;
    signals_used: string[];
    test_verified: boolean;
    execution?: { status: string; reason?: string; passed?: number; total?: number };
    static_analysis?: { status: string; max_cyclomatic_complexity?: number; score?: number | null };
    review?: { summary?: string; issues: string[]; complexity?: { time?: string; space?: string } };
  } | null;
  submitted_at: string | null;
  evaluated_at: string | null;
  created_at: string | null;
}

export const listAssessments = (applicationId: string) =>
  request<{ items: AssessmentItem[] }>(`/applications/${applicationId}/assessments`);

export const createAssessment = (applicationId: string, sendEmail = true) =>
  request<AssessmentItem & { emailed: boolean }>(`/applications/${applicationId}/assessments`, {
    method: "POST", body: JSON.stringify({ send_email: sendEmail }),
  }, 90_000);

export const recordAssessmentSubmission = (assessmentId: string, kind: "github" | "code", content: string) =>
  request<AssessmentItem>(`/assessments/${assessmentId}/submission`, {
    method: "POST", body: JSON.stringify({ kind, content }),
  }, 60_000);

export const evaluateAssessment = (assessmentId: string) =>
  request<AssessmentItem>(`/assessments/${assessmentId}/evaluate`, { method: "POST" }, 120_000);

export const scheduleInterview = (
  applicationId: string,
  payload: {
    scheduled_at: string;
    mode: InterviewMode;
    duration_minutes?: number;
    interviewer_email?: string;
    notes?: string;
    add_to_calendar?: boolean;
    send_invite_email?: boolean;
  },
) =>
  request<ScheduleInterviewResponse>(`/applications/${applicationId}/interviews`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const getInterviewReport = (applicationId: string, interviewId: string) =>
  request<InterviewReport>(`/applications/${applicationId}/interviews/${interviewId}/report`);

export const createOffer = (
  applicationId: string,
  payload: {
    salary?: number;
    currency?: string;
    equity?: string;
    role_title?: string;
    start_date?: string;
    expiry_date?: string;
    notes?: string;
  },
) =>
  request<OfferInfo>(`/applications/${applicationId}/offers`, {
    method: "POST",
    body: JSON.stringify(payload),
  });

export const getOffers = (applicationId: string) =>
  request<{ items: OfferInfo[] }>(`/applications/${applicationId}/offers`);

export const updateOffer = (offerId: string, payload: { status: string; notes?: string }) =>
  request<OfferInfo>(`/offers/${offerId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

export const sendWhatsAppMessage = (applicationId: string, message: string, templateName?: string) =>
  request<WhatsAppMessageItem>(`/applications/${applicationId}/whatsapp`, {
    method: "POST",
    body: JSON.stringify({ message, template_name: templateName || null }),
  });

export const getWhatsAppMessages = (applicationId: string) =>
  request<{ items: WhatsAppMessageItem[] }>(`/applications/${applicationId}/whatsapp`);

export const triggerTelephonicCall = (applicationId: string, objective = "screening", customNotes?: string) =>
  request<TelephonicCallItem>(`/applications/${applicationId}/telephonic`, {
    method: "POST",
    body: JSON.stringify({ objective, custom_notes: customNotes || null }),
  });

export const getTelephonicCalls = (applicationId: string) =>
  request<{ items: TelephonicCallItem[] }>(`/applications/${applicationId}/telephonic`);

export const getInbox = () => request<InboxResponse>(`/inbox`);

export const getWorkflowTemplates = () =>
  request<{ templates: WorkflowTemplate[] }>(`/workflows/templates`);

export const getWorkflowRuns = (jobId?: string) =>
  request<{ runs: WorkflowRunItem[] }>(jobId ? `/workflows/runs?job_id=${jobId}` : `/workflows/runs`);

export const approveWorkflowRun = (runId: string, approved: boolean, note?: string) =>
  request<WorkflowRunItem>(`/workflows/runs/${runId}/approve`, {
    method: "POST",
    body: JSON.stringify({ approved, note: note || null }),
  });

export const resumeWorkflowRun = (runId: string) =>
  request<WorkflowRunItem>(`/workflows/runs/${runId}/resume`, { method: "POST" });

export const triggerWorkflowRun = (templateId: string, jobId?: string, parameters?: Record<string, unknown>) =>
  request<WorkflowRunItem>(`/workflows/runs`, {
    method: "POST",
    body: JSON.stringify({ template_id: templateId, job_id: jobId || null, parameters: parameters || {} }),
  });

export interface BackgroundVerificationResponse {
  candidate_id: string;
  application_id: string;
  company_name: string;
  claimed_role: string | null;
  employment: {
    from_resume: boolean;
    title: string | null;
    start: string | null;
    end: string | null;
    is_current: boolean;
  };
  legitimacy: {
    verdict: "likely_legitimate" | "likely_not_legitimate" | "uncertain" | "unknown" | string;
    score: number;
    positive_signals?: number;
    negative_signals?: number;
    evidence?: Array<{ title: string; url: string; snippet: string; signal: string }>;
    note?: string;
  };
  hr_contacts: Array<{
    name: string;
    title: string;
    linkedin_url: string;
    confidence: number;
    source_snippet?: string;
  }>;
  hr_contact_number?: {
    number: string | null;
    source_url: string | null;
    note?: string;
  };
  warnings?: string[] | null;
  personalized_email: {
    subject: string;
    body: string;
    recipient_name: string;
    recipient_title: string;
    recipient_url?: string | null;
    sender_name: string;
    sender_email: string | null;
  };
}

export const triggerBackgroundVerification = (
  applicationId: string,
  payload?: { company_name?: string; candidate_role?: string }
) =>
  request<BackgroundVerificationResponse>(
    `/applications/${applicationId}/background-verify`,
    {
      method: "POST",
      body: JSON.stringify(payload || {}),
    },
    90_000
  );

export const extractEmploymentHistory = (applicationId: string) =>
  request<{ summary: string | null; work_history: WorkHistoryEntry[]; education: EducationEntry[] }>(
    `/applications/${applicationId}/employment-history`,
    { method: "POST" },
    90_000
  );

export const getBatch = (batchId: string) => request<BatchStatus>(`/batches/${batchId}`);
export const retryUpload = (uploadId: string) => request<UploadRow>(`/uploads/${uploadId}/retry`, { method: "POST" });

/** Uploads one chunk of resumes. Uses XHR rather than fetch because fetch
 * cannot report upload progress, and the progress bar must reflect bytes
 * that were actually sent. Pass the previous response's batch_id to add to
 * the same batch. */
export function uploadResumes(
  jobId: string,
  files: File[],
  batchId: string | null,
  onProgress: (sentBytes: number, totalBytes: number) => void,
  signal?: AbortSignal,
): Promise<UploadResponse> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f, f.name));
    if (batchId) form.append("batch_id", batchId);

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${getBase()}/jobs/${jobId}/resumes`);
    for (const [k, v] of Object.entries(getAuthHeaders())) xhr.setRequestHeader(k, v);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(e.loaded, e.total);
    };
    xhr.onload = () => {
      let body: unknown = null;
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* non-JSON error page from a proxy */
      }
      if (xhr.status >= 200 && xhr.status < 300) return resolve(body as UploadResponse);
      const detail = detailToText((body as { detail?: unknown } | null)?.detail);
      reject(new ApiError(friendlyStatus(xhr.status, detail), xhr.status));
    };
    xhr.onerror = () => reject(new Error("network"));
    xhr.ontimeout = () => reject(new Error("network"));
    xhr.timeout = 5 * 60_000;
    signal?.addEventListener("abort", () => {
      xhr.abort();
      reject(new DOMException("Aborted", "AbortError"));
    });
    xhr.send(form);
  });
}

/** Opens a candidate's resume. The file endpoint is authorized per candidate,
 * so it needs the Authorization header, which a plain <a href> cannot send:
 * fetch it as a blob and open that. */
export async function openResume(candidateId: string): Promise<void> {
  const res = await fetch(`${getBase()}/candidates/${candidateId}/resume`, { headers: getAuthHeaders() });
  if (!res.ok) throw await parseError(res);
  const url = URL.createObjectURL(await res.blob());
  window.open(url, "_blank", "noopener");
  window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export async function seedDemoPipeline(): Promise<{ message: string; jobs_count: number; candidates_count: number }> {
  const res = await fetch(`${getBase()}/seed-demo`, {
    method: "POST",
    headers: { Accept: "application/json", ...getAuthHeaders() },
  });
  if (!res.ok) throw await parseError(res);
  return res.json();
}

// ── Demo Fallback Objects ─────────────────────────────────────────────────

// ── Recruitment Analytics ──────────────────────────────────────────────
// Backend: api/recruitment_analytics.py. Nothing here is fabricated: every
// field either carries a real number or an explicit has_data/
// baseline_configured flag the UI must check before rendering a value —
// see AnalyticsPage's formatters, which render "No data available" /
// "Baseline not configured" instead of a bare 0 or null.

export type AnalyticsDays = 7 | 30 | 90;

export interface CountChange {
  current: number;
  previous: number;
  pct_change: number | null;
  has_prior_period_data: boolean;
}

export interface ReturningUsers {
  returning: number;
  new: number;
  current_active: number;
  rate_pct: number | null;
}

export interface ExecutionsByAgent {
  agent: string;
  successful: number;
  failed: number;
}

export interface AiExecutions {
  has_data: boolean;
  total_executions: number;
  successful: number;
  failed: number;
  success_rate_pct: number | null;
  failure_rate_pct: number | null;
  by_agent: ExecutionsByAgent[];
}

export interface DocumentsProcessed {
  has_data: boolean;
  uploaded: number;
  processed: number;
  failed: number;
  in_progress: number;
}

export interface LatencyByAgent {
  label: string;
  sample_count: number;
  avg_seconds: number;
  p50_seconds: number;
}

export type LatencySummary =
  | { has_data: false }
  | {
      has_data: true;
      sample_count: number;
      avg_seconds: number;
      p50_seconds: number;
      p95_seconds: number;
      by_agent: LatencyByAgent[];
    };

export interface InterviewsCompleted {
  has_data: boolean;
  completed: number;
}

export type AiCost =
  | { has_data: false; reason: "no_executions" | "not_yet_instrumented" | "unpriced" }
  | { has_data: true; total_cost_usd: number; executions_with_cost: number; cost_per_execution_usd: number };

export type TimeSaved =
  | { baseline_configured: false }
  | {
      baseline_configured: true;
      sample_count: number;
      manual_baseline_minutes_avg: number;
      agenticflow_minutes_avg: number;
      time_saved_minutes_total: number;
      pct_reduction: number | null;
    };

export interface AnalyticsOverview {
  period_days: number;
  registered_users: number;
  monthly_active_users: CountChange;
  weekly_active_users: CountChange;
  returning_users: ReturningUsers;
  ai_executions: AiExecutions;
  documents_processed: DocumentsProcessed;
  latency: LatencySummary;
  interviews_completed: InterviewsCompleted;
  ai_cost: AiCost;
  time_saved: TimeSaved;
}

export interface AnalyticsTrends {
  period_days: number;
  active_users: { date: string; active_users: number }[];
  executions: { date: string; successful: number; failed: number }[];
}

export interface AnalyticsBreakdown {
  period_days: number;
  by_agent: ExecutionsByAgent[];
  documents: DocumentsProcessed;
  interviews: InterviewsCompleted;
}

export interface RecentActivityItem {
  id: string;
  time: string | null;
  user: string;
  user_email: string | null;
  actor_type: "hr" | "ai" | "system" | string;
  activity: string;
  workflow: string;
  status: string | null;
}

export interface FunnelStage {
  stage: string;
  reached: number;
  currently_in: number;
  conversion_from_previous: number | null;
  avg_days_in_stage: number | null;
  completed_waits: number;
  avg_open_days: number | null;
}

export interface HiringFunnel {
  period_days: number;
  job_id: string | null;
  has_data: boolean;
  total_applications: number;
  current_stage_counts: Record<string, number>;
  stages: FunnelStage[];
  bottleneck: { stage: string; avg_days: number; waiting_now: number } | null;
  rejected: number;
  withdrawn: number;
}

export const getHiringFunnel = (days: number = 90, jobId?: string) =>
  request<HiringFunnel>(`/analytics/funnel${qs({ days, job_id: jobId })}`);

export const getAnalyticsOverview = (days: AnalyticsDays = 30) =>
  request<AnalyticsOverview>(`/analytics/overview${qs({ days })}`);

export const getAnalyticsTrends = (days: AnalyticsDays = 30) =>
  request<AnalyticsTrends>(`/analytics/trends${qs({ days })}`);

export const getAnalyticsBreakdown = (days: AnalyticsDays = 30) =>
  request<AnalyticsBreakdown>(`/analytics/breakdown${qs({ days })}`);

export const getRecentActivity = (limit = 50) =>
  request<{ items: RecentActivityItem[] }>(`/analytics/activity${qs({ limit })}`);

/** "Active Users Now" — TTL/heartbeat presence (services/presence.py), not a
 * persistent connection or a claim about a real WebSocket "online" status.
 * `active_users` is null and `has_data` is false when Redis is unreachable;
 * render that as "unavailable", never as a fabricated 0. */
export interface ActiveUsersNow {
  has_data: boolean;
  active_users: number | null;
  window_seconds: number;
}

export const getActiveUsersNow = () =>
  request<ActiveUsersNow>(`/analytics/active-now`);

/** Tells the backend this signed-in user currently has Recruitment open.
 * Fire-and-forget from the caller's perspective — see
 * RecruitmentShell.tsx's heartbeat interval. */
export const sendPresenceHeartbeat = () =>
  request<{ success: boolean }>(`/analytics/presence/heartbeat`, { method: "POST" });



// ─── P2: intelligence layer (backend/app/api/recruitment_intel.py) ───────

export interface SignalCalibration {
  signal: "resume_match" | "interview" | "assessment";
  decisions: number;
  advanced: number;
  rejected: number;
  status: "computed" | "insufficient_data";
  reason?: string;
  auc?: number;
  agreement_rate?: number;
  avg_advanced?: number;
  avg_rejected?: number;
}

export interface JobCalibration {
  job_id: string;
  decisions: number;
  advanced: number;
  rejected: number;
  signals: Record<string, SignalCalibration>;
  current_weights: { resume_match: number; interview: number; assessment: number };
  suggestion: { weights: { resume_match: number; interview: number; assessment: number } | null; reason: string } | null;
  overrides: { application_id: string; kind: string; match_score: number; to: string; reason_code: string | null; decided_at: string | null }[];
  reject_reasons: Record<string, number>;
}

export const getJobCalibration = (jobId: string) => request<JobCalibration>(`/jobs/${jobId}/calibration`);

export interface RecruiterPreference { id: string; text: string; job_id: string | null; created_at: string | null }

export const listMyPreferences = (jobId?: string) =>
  request<{ preferences: RecruiterPreference[] }>(`/me/preferences${qs({ job_id: jobId })}`);
export const addMyPreference = (text: string, jobId?: string) =>
  request<RecruiterPreference>(`/me/preferences`, { method: "POST", body: JSON.stringify({ text, job_id: jobId || null }) });
export const deleteMyPreference = (id: string) =>
  request<{ deleted: string }>(`/me/preferences/${id}`, { method: "DELETE" });

export interface CopilotAnswer {
  scope: "candidate" | "job" | "pipeline";
  question: string;
  answer: string | null;
  citations: string[];
  grounded: boolean;
  follow_ups: string[];
  generated_by: "ai" | "none";
  context: { id: string; source: string; text: string }[];
  policy_refs: { id: string; text: string; document: string | null; page: number | null }[];
  used_recruiter_preferences: boolean;
  error?: string;
}

export const askCopilot = (question: string, scope: { jobId?: string; applicationId?: string }) =>
  request<CopilotAnswer>(`/copilot`, {
    method: "POST",
    body: JSON.stringify({ question, job_id: scope.jobId || null, application_id: scope.applicationId || null }),
  }, 90_000);

export type EmailDraftKind = "next_round" | "rejection" | "follow_up" | "offer_note" | "custom";

export interface EmailDraft {
  id: string;
  application_id: string;
  kind: EmailDraftKind;
  to_email: string | null;
  subject: string;
  body: string;
  status: "draft" | "sent" | "failed" | "discarded";
  error: string | null;
  created_by: string | null;
  approved_by: string | null;
  sent_at: string | null;
  created_at: string | null;
}

export const listEmailDrafts = (applicationId: string) =>
  request<{ drafts: EmailDraft[]; kinds: EmailDraftKind[] }>(`/applications/${applicationId}/email-drafts`);
export const createEmailDraft = (applicationId: string, kind: EmailDraftKind, instructions?: string) =>
  request<EmailDraft>(`/applications/${applicationId}/email-drafts`, {
    method: "POST", body: JSON.stringify({ kind, instructions: instructions || null }),
  }, 90_000);
export const editEmailDraft = (id: string, patch: { subject?: string; body?: string }) =>
  request<EmailDraft>(`/email-drafts/${id}`, { method: "PUT", body: JSON.stringify(patch) });
export const sendEmailDraft = (id: string) => request<EmailDraft>(`/email-drafts/${id}/send`, { method: "POST" });
export const discardEmailDraft = (id: string) => request<EmailDraft>(`/email-drafts/${id}/discard`, { method: "POST" });

export interface OpenSlots {
  status: "ok" | "partial" | "not_connected" | "error";
  reason?: string;
  slots: { start: string; end: string }[];
  checked?: string[];
  unchecked?: string[];
  note?: string | null;
}

export const findInterviewSlots = (emails: string[], opts: { days?: number; duration?: number } = {}) =>
  request<OpenSlots>(`/interview-slots${qs({
    emails: emails.join(","), days: opts.days, duration: opts.duration,
    tz_offset: -new Date().getTimezoneOffset(),
  })}`, {}, 60_000);
