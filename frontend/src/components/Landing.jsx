import React from "react";
import { Badge, Button } from "./ui.jsx";

const STEPS = [
  { n: "1", title: "Paste the request", body: "Drop in the client\u2019s message exactly as it arrived \u2014 email, chat, or a rough note." },
  { n: "2", title: "We check every quote", body: "Each requirement must point to the client\u2019s own words. Code verifies the quote; anything it can\u2019t find is demoted." },
  { n: "3", title: "Get a brief you can trust", body: "Confirmed scope, a clear \u201cTo be confirmed\u201d list, deliverables, and questions to send back." },
];

const PRINCIPLES = [
  { icon: "M5 13l4 4L19 7", title: "Assumptions never become facts", body: "Only what the client explicitly said can appear in Confirmed scope." },
  { icon: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zm5-2 4 4", title: "Evidence you can see", body: "Every confirmed item is highlighted in the original text, character for character." },
  { icon: "M6 11h12v9H6zM9 11V8a3 3 0 0 1 6 0v3", title: "Nothing is stored", body: "No accounts, no database. Requests are analysed once and never logged." },
];

export function Landing({ onStart, onSample }) {
  return (
    <div>
      <section aria-labelledby="hero-title" className="hero relative overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-700 via-indigo-600 to-violet-600 px-5 py-10 text-white shadow-lg sm:px-12 sm:py-16">
        <div aria-hidden="true" className="pointer-events-none absolute -right-24 -top-24 h-72 w-72 rounded-full bg-white/10 blur-2xl" />
        <div className="relative mx-auto max-w-3xl text-center">
          <p className="mb-4 inline-block rounded-full bg-white/15 px-3 py-1 text-sm font-medium">
            Project clarification for freelancers &amp; small teams
          </p>
          <h2 id="hero-title" className="text-3xl font-extrabold leading-tight tracking-tight [text-wrap:balance] sm:text-5xl">
            Know exactly what the client asked for &mdash; before you start.
          </h2>
          <p className="mx-auto mt-5 max-w-2xl text-base text-indigo-100 [text-wrap:balance] sm:text-lg">
            BriefReady turns a vague client request into a verified brief. What was said is confirmed.
            What wasn&rsquo;t is clearly marked, so you can ask instead of guess.
          </p>
          <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
            <Button onClick={onStart} className="!bg-white !px-6 !py-3 !text-base !font-semibold !text-indigo-700 hover:!bg-indigo-50">
              Start analysing
            </Button>
            <Button onClick={onSample} className="!border-white/60 !bg-transparent !px-6 !py-3 !text-base !text-white hover:!bg-white/10">
              See a sample
            </Button>
          </div>
        </div>
      </section>

      <section aria-labelledby="example-title" className="mx-auto mt-10 max-w-3xl rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 id="example-title" className="text-sm font-semibold uppercase tracking-wide text-slate-600">
          What it looks like
        </h2>
        <p className="mt-3 text-lg leading-8 text-slate-900">
          <mark className="rounded-sm border-b-2 border-emerald-600 bg-emerald-100 px-0.5">Build a </mark>
          <mark className="rounded-sm border-b-2 border-dashed border-amber-600 bg-amber-100 px-0.5">modern</mark>
          <mark className="rounded-sm border-b-2 border-emerald-600 bg-emerald-100 px-0.5"> website</mark> with{" "}
          <mark className="rounded-sm border-b-2 border-emerald-600 bg-emerald-100 px-0.5">login functionality</mark>. Complete it{" "}
          <mark className="rounded-sm border-b-2 border-dashed border-amber-600 bg-amber-100 px-0.5">ASAP</mark>.
        </p>
        <ul className="mt-4 flex flex-wrap gap-2" aria-label="Example outcome">
          <li><Badge tone="emerald" icon={"\u2713"}>Confirmed: website, login</Badge></li>
          <li><Badge tone="amber" icon="?">Unclear: &ldquo;modern&rdquo;, &ldquo;ASAP&rdquo;</Badge></li>
          <li><Badge tone="slate" icon={"\u2205"}>Missing: number of pages, budget&hellip;</Badge></li>
        </ul>
      </section>

      <section aria-labelledby="how-title" className="mx-auto mt-12 max-w-5xl">
        <h2 id="how-title" className="text-center text-2xl font-bold text-slate-900">How it works</h2>
        <ol className="mt-6 grid gap-4 sm:grid-cols-3">
          {STEPS.map((s) => (
            <li key={s.n} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <span aria-hidden="true" className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-100 text-sm font-bold text-indigo-700">{s.n}</span>
              <h3 className="mt-3 font-semibold text-slate-900">{s.title}</h3>
              <p className="mt-1 text-sm text-slate-600">{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section aria-labelledby="trust-title" className="mx-auto mt-12 max-w-5xl">
        <h2 id="trust-title" className="text-center text-2xl font-bold text-slate-900">Built to be trusted</h2>
        <ul className="mt-6 grid gap-4 sm:grid-cols-3">
          {PRINCIPLES.map((p) => (
            <li key={p.title} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <span aria-hidden="true" className="flex h-8 w-8 items-center justify-center rounded-full bg-indigo-100 text-indigo-700">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className="h-4 w-4"><path d={p.icon} /></svg>
              </span>
              <h3 className="mt-2 font-semibold text-slate-900">{p.title}</h3>
              <p className="mt-1 text-sm text-slate-600">{p.body}</p>
            </li>
          ))}
        </ul>
      </section>

      <section className="mx-auto mt-12 max-w-3xl text-center">
        <Button variant="primary" onClick={onStart} className="!px-8 !py-3 !text-base">
          Start analysing
        </Button>
        <p className="mt-4 text-sm text-slate-600">
          Output is a draft for human review &mdash; not a contract or a client-approved agreement.
        </p>
      </section>
    </div>
  );
}
