import type { Metadata } from "next";
import { Inter, Instrument_Serif } from "next/font/google";
import "./globals.css";
import AIAssistantWidget from "@/components/ai-assistant/AIAssistantWidget";
import CookieConsent from "@/components/CookieConsent";
import { AUTH_GATE_ENABLED, AuthProvider } from "@/contexts/AuthContext";
import AuthHeaderBar from "@/components/auth/AuthHeaderBar";

const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  weight: ["300", "400", "500", "600", "700", "800", "900"],
});

// Display serif for the landing page's editorial headlines (Tailwind `font-serif`).
const displaySerif = Instrument_Serif({
  variable: "--font-display-serif",
  subsets: ["latin"],
  weight: "400",
  style: ["normal", "italic"],
});

export const metadata: Metadata = {
  title: "AgenticFlow AI — Enterprise AI Agent Orchestration Platform",
  description:
    "AgenticFlow AI automates enterprise policy extraction, orchestrates autonomous multi-agent reasoning, indexes document vectors with hybrid RAG, and executes deterministic actions across your organization.",
  openGraph: {
    title: "AgenticFlow AI — Enterprise AI Agent Orchestration Platform",
    description:
      "Automate complex enterprise workflows with autonomous AI agents. Hybrid RAG, voice biometrics, fraud detection, and multi-agent orchestration — all in one platform.",
    siteName: "AgenticFlow AI",
  },
  twitter: {
    card: "summary_large_image",
    title: "AgenticFlow AI — Enterprise AI Agent Orchestration Platform",
    description: "Autonomous multi-agent reasoning and enterprise orchestration by AgenticFlow AI.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`${inter.variable} ${displaySerif.variable} antialiased`} data-scroll-behavior="smooth">
      <body className="min-h-screen bg-white text-zinc-900 selection:bg-blue-500/20 font-[var(--font-inter)]">
        <AuthProvider>
          {AUTH_GATE_ENABLED && <AuthHeaderBar />}
          {children}
          <AIAssistantWidget />
          <CookieConsent />
        </AuthProvider>
      </body>
    </html>
  );
}
