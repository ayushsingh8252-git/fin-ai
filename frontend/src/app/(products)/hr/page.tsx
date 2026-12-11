import Link from "next/link";
import type { Metadata } from "next";
import { ArrowRight, Radar } from "lucide-react";
import { PRODUCT_GROUPS } from "@/components/layout/products";
import Clouds from "@/components/landing/Clouds";

export const metadata: Metadata = {
  title: "For HR — Fin AI",
  description: "Every Fin AI HR module in one place.",
};

const FEATURED_HREF = "/command-center";

/** "For HR" hub: every HR module on one page, grouped exactly as the product
 * menu is (components/layout/products.ts is the single source of truth), so
 * a visitor sees the whole toolset without hunting through cards. */
export default function HrHubPage() {
  const groups = PRODUCT_GROUPS.map((g) => ({ ...g, items: g.items.filter((i) => i.href !== FEATURED_HREF) }));
  const moduleCount = PRODUCT_GROUPS.reduce((n, g) => n + g.items.length, 0);

  return (
    <main className="min-h-[calc(100vh-4rem)] overflow-x-clip">
      <section className="fin-sky -mt-[4.25rem] overflow-hidden pb-24 pt-28">
        <Clouds />
        <div className="relative mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="fin-glass max-w-3xl p-7 md:p-10">
            <span className="mb-4 inline-flex items-center gap-2 rounded-full bg-zinc-900 px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.12em] text-zinc-200 shadow-[0_8px_24px_-10px_rgba(85,54,196,0.6)]">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" /> Multi-agent hiring
            </span>
            <span className="fin-eyebrow fin-live flex">For HR · {moduleCount} modules · free to try</span>
            <h1 className="fin-title mt-3 text-[clamp(2.4rem,5.5vw,4rem)]">
              Your whole hiring desk, <em>in one place.</em>
            </h1>
            <p className="mt-4 max-w-2xl text-[16px] leading-relaxed text-zinc-700">
              Open any module to try it with real AI — or start with the Command Center and just describe what you need in
              plain words.
            </p>
            <div className="mt-6 flex flex-wrap gap-2.5">
              <Link href={FEATURED_HREF} className="fin-pill !h-12 !px-6"><Radar className="h-4 w-4" /> Open Command Center</Link>
              <Link href="/recruitment" className="fin-pill-light !h-12 !px-5">Go to Recruitment <ArrowRight className="h-4 w-4" /></Link>
            </div>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-6xl px-4 pb-16 sm:px-6 lg:px-8">
        <Link
          href={FEATURED_HREF}
          className="fin-dark group relative z-10 -mt-10 flex flex-col gap-4 p-6 transition hover:-translate-y-0.5 sm:flex-row sm:items-center"
        >
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-violet-600 text-white shadow-[0_0_30px_-6px_rgba(139,92,246,0.9)]">
            <Radar className="h-5 w-5" />
          </span>
          <span className="flex-1">
            <span className="fin-eyebrow !text-violet-300/80">Start here</span>
            <span className="mt-0.5 block font-serif text-2xl font-medium text-white">HR Command Center</span>
            <span className="block text-sm text-zinc-400">
              Type a task like &ldquo;screen these resumes for a backend role&rdquo; — the AI plans it and runs the right modules.
            </span>
          </span>
          <span className="fin-pill !bg-white !text-zinc-900">Open <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" /></span>
        </Link>

        <div className="mt-12 space-y-10">
          {groups.map((group, gi) => (
            <section key={group.title} aria-labelledby={`hr-${group.title}`}>
              <span className="fin-eyebrow">0{gi + 1} · {group.items.length} modules</span>
              <h2 id={`hr-${group.title}`} className="fin-title mt-1 text-[2rem]">{group.title}</h2>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {group.items.map(({ href, label, icon: Icon, description }) => (
                  <Link
                    key={href}
                    href={href}
                    className="fin-ai-card group flex items-start gap-3 p-4"
                  >
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-zinc-100 text-zinc-600 transition group-hover:bg-violet-600 group-hover:text-white group-hover:shadow-[0_0_24px_-6px_rgba(139,92,246,0.8)]">
                      <Icon className="h-[18px] w-[18px]" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[15px] font-semibold text-zinc-900">{label}</span>
                      <span className="block text-[13px] text-zinc-500">{description}</span>
                    </span>
                    <ArrowRight className="mt-1 h-4 w-4 shrink-0 text-zinc-300 transition group-hover:translate-x-0.5 group-hover:text-violet-600" />
                  </Link>
                ))}
              </div>
            </section>
          ))}
        </div>
      </div>
    </main>
  );
}
