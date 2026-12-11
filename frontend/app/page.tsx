'use client';

import { motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  Boxes,
  ChevronRight,
  Github,
  Network,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Workflow,
} from 'lucide-react';
import Link from 'next/link';

const features = [
  {
    icon: Network,
    title: 'See the whole system',
    desc: 'Turn files, functions and dependencies into a graph you can actually explore.',
  },
  {
    icon: ScanSearch,
    title: 'Trace any execution path',
    desc: 'Follow calls and imports from the entry point to the code that does the work.',
  },
  {
    icon: ShieldCheck,
    title: 'Know the blast radius',
    desc: 'Find direct and transitive dependents before a change becomes a production surprise.',
  },
];

const previewPaths: Array<[number, number, number, number]> = [
  [310, 65, 150, 165],
  [310, 65, 310, 180],
  [310, 65, 470, 165],
  [150, 165, 110, 275],
  [150, 165, 250, 275],
  [310, 180, 370, 280],
  [470, 165, 510, 275],
];

const previewNodes = [
  { x: '50%', y: 12, t: 'API ROUTER', s: 'module' },
  { x: '22%', y: 42, t: 'AUTH SERVICE', s: 'class' },
  { x: '50%', y: 48, t: 'USER SERVICE', s: 'class' },
  { x: '78%', y: 42, t: 'TOKEN STORE', s: 'module' },
  { x: '20%', y: 77, t: 'login()', s: 'function' },
  { x: '48%', y: 78, t: 'get_user()', s: 'function' },
  { x: '78%', y: 77, t: 'test_login()', s: 'test' },
];

export default function Home() {
  return (
    <main className="relative min-h-screen overflow-hidden">
      <div className="grid-bg pointer-events-none absolute inset-0" />
      <div className="glow-orb pointer-events-none absolute -top-48 left-1/2 h-[650px] w-[900px] -translate-x-1/2" />

      <nav className="relative z-10 mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-5 sm:px-6 sm:py-6">
        <Link href="/" className="flex shrink-0 items-center gap-2.5 sm:gap-3">
          <div className="rounded-xl border border-teal-300/20 bg-teal-300/10 p-2 text-teal-200">
            <Workflow size={20} aria-hidden="true" />
          </div>
          <span className="text-base font-extrabold tracking-tight sm:text-lg">
            codegraph<span className="text-teal-300">.ai</span>
          </span>
        </Link>
        <div className="hidden items-center gap-8 text-sm text-slate-400 md:flex">
          <a href="#how" className="hover:text-white">
            How it works
          </a>
          <a href="#features" className="hover:text-white">
            Capabilities
          </a>
          <a href="https://github.com" target="_blank" rel="noreferrer" className="hover:text-white">
            GitHub
          </a>
        </div>
        <Link
          href="/workspace"
          className="shrink-0 whitespace-nowrap rounded-full border border-teal-300/30 bg-teal-300/10 px-3.5 py-2 text-xs font-semibold text-teal-100 transition hover:bg-teal-300/20 sm:px-5 sm:py-2.5 sm:text-sm"
        >
          Open workspace <ArrowRight className="ml-1.5 inline" size={14} aria-hidden="true" />
        </Link>
      </nav>

      <section className="relative z-10 mx-auto grid max-w-7xl items-center gap-10 px-4 pb-20 pt-12 sm:gap-12 sm:px-6 sm:pb-24 sm:pt-16 lg:grid-cols-[1.02fr_.98fr] lg:pt-24">
        <div className="min-w-0">
          <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-teal-300/20 bg-teal-300/[.07] px-3 py-1.5 text-xs text-teal-200">
            <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-teal-300" /> Repository intelligence, reimagined
          </div>
          <h1 className="max-w-3xl text-5xl font-extrabold leading-[1.08] tracking-[-.055em] sm:text-6xl lg:text-[76px]">
            Your codebase has a story. <span className="gradient-text">See how it connects.</span>
          </h1>
          <p className="mt-7 max-w-xl text-lg leading-8 text-slate-400">
            Explore the hidden architecture behind any repository. Trace calls, map dependencies and understand what a
            change could break — before you ship it.
          </p>
          <div className="mt-9 flex flex-wrap gap-3">
            <Link
              href="/workspace"
              className="rounded-full bg-teal-300 px-6 py-3.5 text-sm font-bold text-slate-950 shadow-[0_0_35px_rgba(45,212,191,.18)] transition hover:-translate-y-0.5 hover:bg-teal-200"
            >
              Explore the workspace <ArrowRight className="ml-2 inline" size={16} aria-hidden="true" />
            </Link>
            <a
              href="#how"
              className="rounded-full border border-white/10 bg-white/[.04] px-6 py-3.5 text-sm font-semibold text-slate-200 hover:bg-white/[.08]"
            >
              See how it works
            </a>
          </div>
          <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-2 text-xs text-slate-400 sm:mt-10 sm:gap-x-6">
            <span className="flex items-center gap-2">
              <Github size={14} aria-hidden="true" /> GitHub repositories
            </span>
            <span className="flex items-center gap-2">
              <ShieldCheck size={14} aria-hidden="true" /> Read-only analysis
            </span>
            <span className="flex items-center gap-2">
              <Sparkles size={14} aria-hidden="true" /> Evidence-first AI
            </span>
          </div>
        </div>

        <motion.div
          initial={{ opacity: 0, y: 24, scale: 0.98 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.8, ease: 'easeOut' }}
          className="relative min-w-0"
        >
          <div className="absolute -inset-8 rounded-[40px] bg-gradient-to-br from-teal-400/10 via-blue-500/10 to-transparent blur-2xl" />
          <div className="glass relative overflow-hidden rounded-3xl p-4 shadow-2xl">
            <div className="flex items-center justify-between gap-2 border-b border-white/[.07] px-2 pb-3">
              <div className="flex min-w-0 items-center gap-2">
                <div className="h-2 w-2 shrink-0 rounded-full bg-rose-400" />
                <div className="h-2 w-2 shrink-0 rounded-full bg-amber-300" />
                <div className="h-2 w-2 shrink-0 rounded-full bg-teal-300" />
                <span className="mono ml-2 truncate text-[10px] text-slate-400">repository / architecture.graph</span>
              </div>
              <span className="shrink-0 whitespace-nowrap rounded-full bg-teal-300/10 px-2.5 py-1 text-[9px] font-semibold text-teal-200">
                LIVE PREVIEW
              </span>
            </div>
            <div className="relative mt-3 h-[300px] overflow-hidden rounded-2xl bg-[#0a1220] sm:h-[340px]">
              <div className="grid-bg absolute inset-0 opacity-60" />
              <svg viewBox="0 0 620 340" className="absolute inset-0 h-full w-full" aria-hidden="true">
                <defs>
                  <linearGradient id="edge" x1="0" x2="1">
                    <stop stopColor="#5eead4" />
                    <stop offset="1" stopColor="#60a5fa" />
                  </linearGradient>
                </defs>
                {previewPaths.map((p, i) => (
                  <motion.path
                    key={i}
                    d={`M${p[0]} ${p[1]} Q${(p[0] + p[2]) / 2 + (i % 2 ? 22 : -22)} ${(p[1] + p[3]) / 2} ${p[2]} ${p[3]}`}
                    fill="none"
                    stroke="url(#edge)"
                    strokeOpacity=".6"
                    strokeWidth="1.4"
                    strokeDasharray="4 5"
                    initial={{ opacity: 0, strokeDashoffset: 36 }}
                    animate={{ opacity: 1, strokeDashoffset: 0 }}
                    transition={{ duration: 1.2, delay: i * 0.12 }}
                  />
                ))}
              </svg>
              {previewNodes.map((n, i) => (
                <motion.div
                  key={n.t}
                  initial={{ opacity: 0, scale: 0.7 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={{ delay: 0.25 + i * 0.1, type: 'spring', stiffness: 160 }}
                  style={{ left: n.x, top: `${n.y}%`, transform: 'translate(-50%,-50%)' }}
                  className="absolute"
                >
                  <div className="rounded-lg border border-teal-300/25 bg-[#122238]/95 px-2 py-1.5 shadow-[0_8px_24px_rgba(0,0,0,.35)] sm:rounded-xl sm:px-3 sm:py-2">
                    <div className="whitespace-nowrap text-[8.5px] font-bold tracking-wide text-slate-100 sm:text-[10px]">
                      {n.t}
                    </div>
                    <div className="mono mt-0.5 text-[7.5px] uppercase tracking-widest text-teal-300/75 sm:mt-1 sm:text-[8px]">
                      {n.s}
                    </div>
                  </div>
                </motion.div>
              ))}
              <div className="absolute left-3 top-3 hidden items-center gap-2 rounded-xl border border-teal-300/20 bg-[#101d2c]/95 px-3 py-2 shadow-xl sm:flex">
                <Activity size={13} className="text-teal-300" aria-hidden="true" />
                <div>
                  <div className="text-[10px] font-semibold text-teal-100">Dependency found</div>
                  <div className="text-[9px] text-slate-400">7 downstream references</div>
                </div>
              </div>
            </div>
            <div className="grid grid-cols-3 gap-2 pt-3">
              {[
                ['128', 'Symbols'],
                ['246', 'Relationships'],
                ['12', 'Modules'],
              ].map(([v, l]) => (
                <div key={l} className="rounded-xl bg-white/[.035] p-3">
                  <div className="text-lg font-bold text-slate-100">{v}</div>
                  <div className="text-[10px] text-slate-400">{l}</div>
                </div>
              ))}
            </div>
          </div>
        </motion.div>
      </section>

      <section id="features" className="relative z-10 border-y border-white/[.06] bg-white/[.015] py-20">
        <div className="mx-auto max-w-7xl px-6">
          <div className="max-w-xl">
            <p className="mono text-[11px] uppercase tracking-[.24em] text-teal-300">Beyond code search</p>
            <h2 className="mt-4 text-3xl font-bold tracking-tight sm:text-4xl">
              From scattered files to <span className="gradient-text">connected understanding.</span>
            </h2>
          </div>
          <div className="mt-12 grid gap-4 md:grid-cols-3">
            {features.map((f) => (
              <motion.div whileHover={{ y: -5 }} key={f.title} className="glass rounded-2xl p-6">
                <div className="mb-8 inline-flex rounded-xl border border-teal-300/20 bg-teal-300/10 p-3 text-teal-200">
                  <f.icon size={21} aria-hidden="true" />
                </div>
                <h3 className="text-lg font-bold">{f.title}</h3>
                <p className="mt-3 text-sm leading-6 text-slate-400">{f.desc}</p>
                <Link
                  href="/workspace"
                  className="mt-8 inline-flex items-center gap-2 text-xs font-semibold text-teal-200 hover:text-teal-100"
                >
                  Explore capability <ChevronRight size={14} aria-hidden="true" />
                </Link>
              </motion.div>
            ))}
          </div>
        </div>
      </section>

      <section id="how" className="relative z-10 mx-auto max-w-7xl px-6 py-24">
        <div className="grid gap-12 md:grid-cols-[.8fr_1.2fr]">
          <div>
            <p className="mono text-[11px] uppercase tracking-[.24em] text-teal-300">A clearer mental model</p>
            <h2 className="mt-4 text-4xl font-bold tracking-tight">
              Three steps to <span className="gradient-text">codebase clarity.</span>
            </h2>
            <p className="mt-5 leading-7 text-slate-400">
              A graph-guided workflow that makes the structure of a repository visible, searchable and explainable.
            </p>
          </div>
          <div className="space-y-4">
            {[
              {
                n: '01',
                t: 'Connect a repository',
                d: 'Start with a public GitHub URL. CodeGraph reads source files without executing repository code.',
              },
              {
                n: '02',
                t: 'Build the knowledge graph',
                d: 'Parser adapters extract symbols, imports, calls and source locations into connected entities.',
              },
              {
                n: '03',
                t: 'Explore, ask and assess impact',
                d: 'Navigate relationships, trace paths and inspect change-impact candidates with evidence.',
              },
            ].map((x) => (
              <div key={x.n} className="glass flex gap-5 rounded-2xl p-5">
                <span className="mono pt-1 text-sm text-teal-300">{x.n}</span>
                <div>
                  <h3 className="font-bold">{x.t}</h3>
                  <p className="mt-2 text-sm leading-6 text-slate-400">{x.d}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <footer className="border-t border-white/[.06] px-6 py-8">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 text-xs text-slate-500">
          <span>© 2026 CodeGraph AI · Built for curious engineers.</span>
          <span className="flex items-center gap-2">
            <Boxes size={14} aria-hidden="true" /> Graph first. Evidence always.
          </span>
        </div>
      </footer>
    </main>
  );
}
