export interface Coverage {
  matched: string[];
  missing: string[];
  percent: number | null;
}

export type SectionError = { error: string };

export interface KeywordsSection {
  must_have: string[];
  nice_to_have: string[];
  coverage: { must_have?: Coverage; nice_to_have?: Coverage };
}

export interface ReviewSection {
  fit_score: number | null;
  fit_reasons: string[];
  summary: string;
  pros: { point: string; quote: string }[];
  cons: { point: string; quote: string; fix: string }[];
  red_flags: { issue: string; quote: string }[];
  top_actions: string[];
  keywords: { must_have: Coverage; nice_to_have: Coverage };
  ats_checks: { label: string; ok: boolean; detail?: string }[];
  ats_score: number | null;
}

export interface Bullet {
  text: string;
  verified_source?: boolean;
}

export interface ResumeContent {
  name: string;
  contact_line: string;
  headline: string;
  summary: string;
  skills: { group: string; items: string[] }[];
  experience: { title: string; company: string; dates: string; location: string; bullets: Bullet[] }[];
  projects: { name: string; tech: string; bullets: Bullet[] }[];
  education: { degree: string; school: string; dates: string; details: string }[];
  certifications: string[];
  achievements: Bullet[];
}

export interface TailoredSection {
  version: number;
  versions: number[];
  content: ResumeContent;
  integrity: {
    bullets_kept: number;
    bullets_removed: number;
    removed_examples: string[];
    skills_removed: string[];
    entries_removed: string[];
  };
  coverage_before: Coverage;
  coverage_after: Coverage;
}

export interface QuestionsSection {
  questions: {
    question: string;
    category: string;
    source: { title: string; url: string } | null;
    why_they_ask: string;
    answer_outline: string[];
  }[];
  sources: { title: string; url: string }[];
  seen_online_count: number;
}

export interface ResourcesSection {
  gaps: {
    skill: string;
    required: boolean;
    quick_win: boolean;
    time_estimate: string;
    resources: { title: string; url: string; kind: string; cost: string; why: string }[];
    resume_line_after: string;
  }[];
  note?: string;
}

export interface CompanySection {
  available: boolean;
  reason?: string;
  name?: string;
  domain?: string | null;
  overview?: string;
  products?: string[];
  facts?: Record<string, string | number>;
  departments?: { name: string; count: number }[];
  technologies?: string[];
  recent_developments?: { point: string; url: string; title: string; date?: string | null }[];
  talking_points?: string[];
  openings?: { title: string; url: string }[];
}

export interface Contact {
  name: string;
  title: string;
  kind: "hr" | "hiring_manager";
  linkedin_url: string;
  confidence: "high" | "medium" | "low";
  evidence: string;
  email: { best_guess: string; alternatives: string[]; status: "guessed"; basis: string } | null;
}

export interface ContactsSection {
  available: boolean;
  reason?: string;
  company?: string;
  domain?: string | null;
  domain_accepts_mail?: boolean | null;
  company_phone?: string | null;
  company_linkedin?: string | null;
  published_emails?: { email: string; source_url: string; source_title: string }[];
  contacts?: Contact[];
  notes?: string[];
}

export interface OutreachSection {
  emails: { style: string; label: string; subject: string; body: string }[];
  linkedin: { style: string; label: string; text: string; chars: number; fits_short_limit: boolean }[];
  placeholder: string;
}

export interface Sections {
  hr_contacts?: ContactsSection | SectionError;
  outreach?: OutreachSection | SectionError;
  keywords?: KeywordsSection | SectionError;
  resume_review?: ReviewSection | SectionError;
  tailored_resume?: TailoredSection | SectionError;
  interview_questions?: QuestionsSection | SectionError;
  resources?: ResourcesSection | SectionError;
  company_intel?: CompanySection | SectionError;
}

export interface ReportMeta {
  id: string;
  status: string;
  role_title: string;
  company_name: string | null;
  company_url: string | null;
  resume_filename: string | null;
  expires_at: string | null;
  sections: Sections;
}

export const isError = (s: unknown): s is SectionError =>
  typeof s === "object" && s !== null && "error" in s;
