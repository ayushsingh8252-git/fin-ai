import Link from "next/link";
import type { Metadata } from "next";
import { ArrowRight, Radar } from "lucide-react";
import { PRODUCT_GROUPS } from "@/components/layout/products";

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
    <main className="min-h-[calc(100vh-4rem)]">
      <section className="fin-sky -mt-[4.25rem] pb-14 pt-28">
        <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
          <div className="fin-glass max-w-3xl p-7 md:p-10">
            <span className="fin-eyebrow fin-live">For HR · {moduleCount} modules · free to try</span>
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
          className="fin-card group relative z-10 -mt-6 flex flex-col gap-4 p-6 transition hover:-translate-y-0.5 sm:flex-row sm:items-center"
        >
          <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-zinc-900 text-white shadow-[inset_0_-2px_0_var(--fin-gold)]">
            <Radar className="h-5 w-5" />
          </span>
          <span className="flex-1">
            <span className="fin-eyebrow">Start here</span>
            <span className="mt-0.5 block font-serif text-2xl font-medium text-zinc-900">HR Command Center</span>
            <span className="block text-sm text-zinc-600">
              Type a task like &ldquo;screen these resumes for a backend role&rdquo; — the AI plans it and runs the right modules.
            </span>
          </span>
          <span className="fin-pill">Open <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" /></span>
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
                    className="group flex items-start gap-3 rounded-[22px] bg-white p-4 shadow-[inset_0_0_0_1px_var(--fin-line)] transition hover:-translate-y-0.5 hover:shadow-[inset_0_0_0_1px_var(--fin-line-2),var(--fin-shadow)]"
                  >
                    <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-zinc-100 text-zinc-600 transition group-hover:bg-zinc-900 group-hover:text-white">
                      <Icon className="h-[18px] w-[18px]" />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block text-[15px] font-semibold text-zinc-900">{label}</span>
                      <span className="block text-[13px] text-zinc-500">{description}</span>
                    </span>
                    <ArrowRight className="mt-1 h-4 w-4 shrink-0 text-zinc-300 transition group-hover:translate-x-0.5 group-hover:text-zinc-700" />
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
