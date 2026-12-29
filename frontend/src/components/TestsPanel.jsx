import React, { useState, useRef } from "react";
import { Panel, Badge, Button, Spinner, inputClass } from "./ui.jsx";
import { ModeSelect } from "./ModeSelect.jsx";
import { generateTests } from "../api/workspace.js";
import { gherkin, saveFile, testPlan, testsCsv, testsJson } from "../lib/exports.js";
import { archivedTests, coverage, mergeGenerated, testableRequirements, updateItem } from "../lib/workspace.js";

const ORIGIN = { stated: ["emerald", "From stated requirement"], suggested: ["amber", "Suggested, not from the client"], ai_suggestion: ["sky", "AI-generated suggestion"] };
const STATE_TONE = { covered: "emerald", "awaiting review": "amber", untested: "rose" };
const REVIEW_TONE = { approved: "emerald", rejected: "rose", pending: "amber" };

function Marks({ item }) {
  const [tone, label] = ORIGIN[item.origin] || ORIGIN.suggested;
  return (
    <>
      <Badge tone={tone}>{label}</Badge>
      <Badge tone={REVIEW_TONE[item.review]}>{item.review}</Badge>
      {item.edited && <Badge>edited</Badge>}
      {item.stale && <Badge tone="rose">outdated: requirement changed</Badge>}
    </>
  );
}

const ReviewButtons = ({ item, onPatch }) => (
  <>
    <Button disabled={item.review === "approved"} onClick={() => onPatch({ review: "approved" })} aria-label={`Approve ${item.id}`}>Approve</Button>
    <Button variant="danger" disabled={item.review === "rejected"} onClick={() => onPatch({ review: "rejected" })} aria-label={`Reject ${item.id}`}>Reject</Button>
  </>
);

function TestCase({ test, onPatch }) {
  const [editing, setEditing] = useState(false);
  return (
    <li className="rounded-lg border border-slate-200 p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2"><b>{test.id}</b><Badge tone="indigo">{test.type}</Badge><Marks item={test} /></div>
      {editing ? (
        <div className="mt-2 space-y-2">
          <label className="block">Scenario<input className={inputClass} value={test.scenario} onChange={(e) => onPatch({ scenario: e.target.value })} /></label>
          <label className="block">Steps, one per line<textarea className={inputClass} rows={3} value={test.steps.join("\n")} onChange={(e) => onPatch({ steps: e.target.value.split("\n") })} /></label>
          <label className="block">Expected result<textarea className={inputClass} rows={2} value={test.expected} onChange={(e) => onPatch({ expected: e.target.value })} /></label>
        </div>
      ) : (
        <>
          <p className="mt-2 font-medium">{test.scenario}</p>
          <details className="mt-1">
            <summary className="cursor-pointer text-indigo-800">Steps and expected result</summary>
            <p className="mt-1 text-slate-600">Before you start: {test.preconditions.join("; ")}</p>
            <ol className="list-decimal pl-5">{test.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            <p className="mt-1"><span className="font-medium">Expected:</span> {test.expected}</p>
            <p className="mt-1 text-slate-500">Criterion {test.criterionId} · Requirement {test.requirementKey} · Evidence: {test.evidence.map((q) => `“${q}”`).join(" ") || "none"}</p>
          </details>
        </>
      )}
      <label className="mt-2 block text-slate-600">Execution notes<input className={inputClass} value={test.notes || ""} maxLength={500} onChange={(e) => onPatch({ notes: e.target.value })} /></label>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <Button onClick={() => setEditing(!editing)} aria-label={`${editing ? "Finish editing" : "Edit"} ${test.id}`}>{editing ? "Done" : "Edit"}</Button>
        <ReviewButtons item={test} onPatch={onPatch} />
        <label className="ml-auto flex items-center gap-1">Result
          <select aria-label={`Result for ${test.id}`} className="rounded-lg border border-slate-300 bg-white px-2 py-1.5" value={test.run} onChange={(e) => onPatch({ run: e.target.value })}>
            <option value="not_run">Not run</option><option value="passed">Passed</option><option value="failed">Failed</option><option value="blocked">Blocked</option>
          </select>
        </label>
      </div>
      {test.runs?.length > 0 && (
        <details className="mt-2"><summary className="cursor-pointer py-1 text-slate-700">Results recorded by hand ({test.runs.length})</summary>
          <ul className="list-disc pl-5 text-slate-600">{[...test.runs].reverse().map((r, i) => <li key={i}>{new Date(r.at).toLocaleString()}: {r.run.replace("_", " ")} on requirement version {r.version}{r.notes ? ` (${r.notes})` : ""}</li>)}</ul>
        </details>
      )}
    </li>
  );
}

export function TestsPanel({ workspace, onChange, blocked }) {
  const [mode, setMode] = useState("rules");
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState("");
  const rows = coverage(workspace);
  const testable = testableRequirements(workspace);
  const covered = rows.filter((r) => r.state === "covered").length;
  const untested = rows.filter((r) => r.state === "untested").length;

  const activeKeys = new Set(testable.map((r) => r.key));
  const specs = workspace.tests.filter((t) => activeKeys.has(t.requirementKey) && t.review !== "rejected");
  const summary = [
    `${rows.filter((r) => r.criteria).length} of ${rows.length} with criteria`,
    `${rows.filter((r) => r.tests).length} with test specifications`,
    `${rows.filter((r) => r.incomplete).length} lacking a measurable condition`,
    `${specs.filter((t) => t.review === "approved").length} of ${specs.length} tests reviewed`,
    `${specs.filter((t) => t.stale).length} outdated`,
    `${specs.length - new Set(specs.map((t) => `${t.requirementKey}|${t.scenario.trim().toLowerCase()}`)).size} duplicate`,
    `${specs.filter((t) => t.run && t.run !== "not_run").length} with a recorded result`,
  ];
  const archived = archivedTests(workspace);
  const request = useRef(null);
  const running = useRef(false);
  const run = async (targets, label) => {
    if (running.current) return;
    running.current = true;
    setBusy(label); setError("");
    try {
      request.current = new AbortController();
      const result = await generateTests(targets, mode, request.current.signal);
      // Skip anything that changed while the request was running, so a late reply never overwrites newer work.
      const sent = new Map(targets.map((t) => [t.key, `${t.title}|${t.quotes.join("|")}`]));
      onChange((ws) => {
        const keys = ws.id === workspace.id ? testableRequirements(ws).filter((r) => sent.get(r.key) === `${r.title}|${r.quotes.join("|")}`).map((r) => r.key) : [];
        const mine = (list) => list.filter((x) => keys.includes(x.requirement_key));
        return keys.length ? mergeGenerated(ws, { criteria: mine(result.criteria), tests: mine(result.tests), gaps: mine(result.gaps) }, keys) : ws;
      });
    } catch (err) {
      setError(err.message);
    } finally {
      running.current = false;
      setBusy(null);
    }
  };

  return (
    <>
      <Panel id="panel-coverage" title="Acceptance criteria and tests" subtitle="Written specifications for a person to run. BriefReady does not run any tests; results are the ones you record.">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <ModeSelect value={mode} onChange={setMode} />
          {busy && <Button onClick={() => request.current?.abort()}>Cancel</Button>}
          <Button variant="primary" disabled={blocked || !!busy || !testable.length} onClick={() => run(testable, "all")}>
            {busy === "all" ? <><Spinner /> Generating…</> : workspace.criteria.length ? "Regenerate all" : "Generate criteria and tests"}
          </Button>
        </div>
        {!testable.length && <p className="mt-3 text-sm text-amber-900">Tests are built only from confirmed requirements, and there are none yet. Add the client’s clear answer on the Changes tab and approve it, or enter client answers on the Advanced tab and reanalyse.</p>}
        {error && <p role="alert" className="mt-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{error} Existing criteria and tests are unchanged.{mode === "ai" ? " You can also switch the method to built-in rules." : ""}</p>}
        {testable.length > 0 && (
          <>
            <p role="status" className="mt-3 text-sm font-medium">{covered} of {rows.length} requirements have an approved test · {untested} untested</p>
            <p className="mt-1 text-sm text-slate-600">Specification coverage (not code coverage): {summary.join(" · ")}.</p>
            {workspace.tests.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-2">
                <Button onClick={() => saveFile("briefready-tests.csv", testsCsv(workspace), "text/csv")}>CSV</Button>
                <Button onClick={() => saveFile("briefready-tests.json", testsJson(workspace), "application/json")}>JSON</Button>
                <Button onClick={() => saveFile("briefready-test-plan.md", testPlan(workspace), "text/markdown")}>Test plan</Button>
                <Button disabled={!gherkin(workspace)} onClick={() => saveFile("briefready.feature", gherkin(workspace), "text/plain")}>Gherkin</Button>
              </div>
            )}
            <div className="mt-2 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-slate-500"><tr><th className="py-1 pr-2">Requirement</th><th className="hidden pr-2 sm:table-cell">Criteria</th><th className="hidden pr-2 sm:table-cell">Tests</th><th className="hidden pr-2 sm:table-cell">Approved</th><th>Coverage</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {rows.map((r) => (
                    <tr key={r.key}>
                      <td className="py-1.5 pr-2"><b>{r.key}</b> {r.title}</td><td className="hidden sm:table-cell">{r.criteria}</td><td className="hidden sm:table-cell">{r.tests}</td><td className="hidden sm:table-cell">{r.approved}</td>
                      <td><Badge tone={STATE_TONE[r.state]}>{r.state}</Badge> {r.incomplete && <Badge tone="amber">incomplete criterion</Badge>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Panel>

      {testable.filter((r) => workspace.criteria.some((c) => c.requirementKey === r.key) || workspace.gaps.some((g) => g.requirement_key === r.key)).map((r) => (
        <Panel key={r.key} id={`panel-tests-${r.key}`} title={`${r.key} · ${r.title}`} subtitle={r.quotes.map((q) => `“${q}”`).join(" ")}
          actions={<Button disabled={blocked || !!busy} onClick={() => run([r], r.key)} aria-label={`Regenerate ${r.key}`}>{busy === r.key ? <Spinner /> : "Regenerate"}</Button>}>
          {workspace.gaps.filter((g) => g.requirement_key === r.key).map((g) => <p key={g.message} className="mb-2 rounded-lg bg-amber-50 p-2 text-sm text-amber-950">{g.kind === "not_testable" ? "Planning term" : g.kind === "coverage" ? "Not covered yet" : "Missing condition"}: {g.message}{g.question && <span className="block">Ask the client: {g.question}</span>}</p>)}
          <ul className="space-y-2">
            {workspace.criteria.filter((c) => c.requirementKey === r.key).map((c) => (
              <li key={c.id} className="rounded-lg bg-slate-50 p-3 text-sm">
                <div className="flex flex-wrap items-center gap-2"><b>{c.id}</b><Marks item={c} />{!c.measurable && <Badge tone="amber">not measurable yet</Badge>}</div>
                {c.given && !c.edited && <p className="mt-2 text-slate-600"><b>Given</b> {c.given} <b>When</b> {c.when} <b>Then</b> {c.then}</p>}
                <textarea aria-label={`Criterion ${c.id}`} className={inputClass + " mt-2"} rows={2} value={c.text} onChange={(e) => onChange((ws) => updateItem(ws, "criteria", c.id, { text: e.target.value, measurable: true }))} />
                <div className="mt-2 flex flex-wrap gap-2"><ReviewButtons item={c} onPatch={(patch) => onChange((ws) => updateItem(ws, "criteria", c.id, patch))} /></div>
              </li>
            ))}
          </ul>
          <ul className="mt-3 grid gap-2 lg:grid-cols-2 lg:items-start">
            {workspace.tests.filter((t) => t.requirementKey === r.key).map((t) => <TestCase key={t.id} test={t} onPatch={(patch) => onChange((ws) => updateItem(ws, "tests", t.id, patch))} />)}
          </ul>
        </Panel>
      ))}
      {archived.length > 0 && (
        <Panel id="panel-archive" title="Archived tests" subtitle="Kept for the record, with any results. They are not part of coverage or exports.">
          <ul className="divide-y divide-slate-100 text-sm">
            {archived.map((t, i) => <li key={`${t.id}-${i}`} className="py-2"><b>{t.id}</b> {t.scenario} <Badge>{t.review}</Badge> {t.run && t.run !== "not_run" && <Badge tone="indigo">result: {t.run}</Badge>}<span className="block text-slate-600">{t.why}.</span></li>)}
          </ul>
        </Panel>
      )}
    </>
  );
}
