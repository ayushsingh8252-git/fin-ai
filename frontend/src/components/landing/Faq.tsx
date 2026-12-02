import { Plus } from "lucide-react";

const QA = [
  ["Is Fin AI free?", "Yes. Everything is open for testing — no credit card, and the Students tools need no sign-in at all."],
  ["What happens to my resume?", "It's used to build your report and kept for 7 days so your report link keeps working, then deleted automatically."],
  ["Does the tailored resume add things I haven't done?", "No. Every line is checked against your original resume — skills, employers or numbers that aren't in it are removed before you see the result."],
  ["Are the recruiter emails verified?", "No — they're labelled \"Guessed\". People come from public LinkedIn search results, so check a profile before you write. Published company addresses are shown with their source."],
  ["Can HR teams use it too?", "Yes. The For HR workspace has recruitment, AI screening calls and video interviews, document fraud checks, policy Q&A and the Command Center."],
];

export default function Faq() {
  return (
    <div className="mx-auto mt-10 max-w-3xl rounded-[22px] bg-white px-6 shadow-[inset_0_0_0_1px_var(--fin-line)]">
      {QA.map(([q, a], i) => (
        <details key={q} className={`group ${i > 0 ? "border-t border-zinc-200/70" : ""}`}>
          <summary className="flex min-h-[60px] cursor-pointer list-none items-center justify-between gap-3 py-3 text-[15px] font-medium text-zinc-900 [&::-webkit-details-marker]:hidden">
            {q}
            <Plus className="h-5 w-5 shrink-0 text-zinc-400 transition-transform group-open:rotate-45" />
          </summary>
          <p className="pb-5 text-[15px] leading-relaxed text-zinc-600">{a}</p>
        </details>
      ))}
    </div>
  );
}
