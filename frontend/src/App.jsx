import React, { useCallback, useEffect, useRef, useState } from "react";
import { analyzeRequest } from "./api/analyze.js";
import { IntelligencePanel } from "./components/IntelligencePanel.jsx";
import { traceRows, readinessReport, reviewGate } from "./lib/traceability.js";
import { compareAnalyses } from "./lib/impact.js";
import { ActionBar } from "./components/ActionBar.jsx";
import { AnalysisSummary } from "./components/AnalysisSummary.jsx";
import { BriefEditor } from "./components/BriefEditor.jsx";
import { ClarificationPanel } from "./components/ClarificationPanel.jsx";
import { MAX_CHARS } from "./lib/constants.js";
import { Checklist } from "./components/Checklist.jsx";
import { ErrorBanner } from "./components/ErrorBanner.jsx";
import { MessageGenerator } from "./components/MessageGenerator.jsx";
import { InputForm } from "./components/InputForm.jsx";
import { Landing } from "./components/Landing.jsx";
import { QuestionList } from "./components/QuestionList.jsx";
import { RequestHighlighter } from "./components/RequestHighlighter.jsx";
import { RequirementGroups } from "./components/RequirementGroups.jsx";
import { SAMPLE_RESPONSE, SAMPLE_TEXT } from "./data/sampleResponse.js";
import { SAMPLE_BANNER } from "./lib/constants.js";
import { copyText } from "./lib/clipboard.js";
import { Button } from "./components/ui.jsx";
import { ResultTabs, TabView, RESULT_TABS } from "./components/ResultTabs.jsx";
import { scrollToElement } from "./lib/scroll.js";
import { draftFromResponse, isDirty, toFormatDraft } from "./lib/draft.js";
import { formatBriefMarkdown, formatBriefText, formatQuestions } from "./lib/format.js";

const TOAST_MS = 2200;

const isAppHash = () => window.location.hash === "#analyse";

export default function App() {
  // The cover page is the default; "#analyse" opens the tool (deep-linkable, back button works).
  const [onApp, setOnApp] = useState(isAppHash);
  useEffect(() => {
    const sync = () => setOnApp(isAppHash());
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, []);
  const goApp = () => {
    window.location.hash = "analyse";
    setOnApp(true);
    window.scrollTo?.(0, 0);
  };
  const goHome = () => {
    window.history.pushState(null, "", window.location.pathname + window.location.search);
    setOnApp(false);
    window.scrollTo?.(0, 0);
  };

  const [text, setText] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  // result = { response, text, isSample }. `text` is the EXACT string that was analysed: all
  // offsets index into it, so it is kept separately from whatever is in the textarea now.
  const [result, setResult] = useState(null);
  const resultRef = useRef(null);
  const [revisionLog,setRevisionLog] = useState([]);
  const [previousAnalysis, setPreviousAnalysis] = useState(null);
  const [comparison, setComparison] = useState(null);
  const [reviewed, setReviewed] = useState(true);
  const [sourceHistory, setSourceHistory] = useState([]);
  const [draft, setDraft] = useState(null);
  const [editing, setEditing] = useState(false);
  const [pinnedId, setPinnedId] = useState(null);
  const [hoverId, setHoverId] = useState(null);
  const [activeSpan, setActiveSpan] = useState(null);
  const [tab, setTab] = useState("requirements");
  const tabsTop = useRef(null);
  const [advancedOpen, setAdvancedOpen] = useState(false);
  const [toast, setToast] = useState(null);

  const abortRef = useRef(null);
  const lastRequestRef = useRef(null);
  const toastTimer = useRef(null);

  useEffect(
    () => () => {
      abortRef.current?.abort();
      clearTimeout(toastTimer.current);
    },
    [],
  );

  const showToast = useCallback((message, ok = true) => {
    clearTimeout(toastTimer.current);
    setToast({ message, ok });
    toastTimer.current = setTimeout(() => setToast(null), ok ? TOAST_MS : TOAST_MS * 2);
  }, []);

  const run = useCallback(async ({ text: payloadText, override = null, provenance = null, analysisMode = "provider" }) => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    lastRequestRef.current = { text: payloadText, override, provenance, analysisMode };
    setLoading(true);
    setError(null);
    try {
      const response = await analyzeRequest({
        text: payloadText,
        projectTypeOverride: override,
        analysisMode,
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setPreviousAnalysis(resultRef.current);
      const diff = compareAnalyses(resultRef.current?.response, response);
      setComparison(diff);
      setReviewed(!diff || !diff.requiresReview);
      // A candidate that needs review opens where the review happens.
      setTab(diff?.requiresReview ? "advanced" : "requirements");
      setAdvancedOpen(Boolean(diff?.requiresReview));
      resultRef.current = { response, text: payloadText, isSample: false, sources: provenance || [{label: "Original client request", text: payloadText}] };
      setResult(resultRef.current);
      setRevisionLog(log=>[...log,{decision:diff?.requiresReview?"candidate":"baseline",snapshot:{...resultRef.current}}].slice(-12));
      setSourceHistory(provenance || [{label: "Original client request", text: payloadText}]);
      setDraft(draftFromResponse(response));
      setEditing(false);
      setPinnedId(null);
      setHoverId(null);
      setActiveSpan(null);
    } catch (err) {
      if (err?.kind === "cancelled" || controller.signal.aborted) return;
      setError(
        err?.kind
          ? err
          : { kind: "internal", message: "Something went wrong. Please try again.", retryable: true },
      );
    } finally {
      if (abortRef.current === controller) {
        abortRef.current = null;
        setLoading(false);
      }
    }
  }, []);

  const confirmDiscard = () =>
    !(result && draft && isDirty(draft, result.response)) ||
    window.confirm("You have unsaved edits. Discard them?");

  // Duplicate-submit guard: ignore while a request is already in flight.
  const handleSubmit = () => {
    if (abortRef.current) return;
    run({ text });
  };

  const handleSample = () => {
    goApp();
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
    setError(null);
    setText(SAMPLE_TEXT);
    setTab("requirements");
    setAdvancedOpen(false);
    resultRef.current = { response: SAMPLE_RESPONSE, text: SAMPLE_TEXT, isSample: true };
    setResult(resultRef.current);
    setPreviousAnalysis(null);
    setRevisionLog([]);
    setComparison(null);
    setReviewed(true);
    setSourceHistory([{label: "Sample request", text: SAMPLE_TEXT}]);
    setDraft(draftFromResponse(SAMPLE_RESPONSE));
    setEditing(false);
    setPinnedId(null);
    setActiveSpan(null);
  };

  const handleCancel = () => abortRef.current?.abort();

  // Retry always goes to the LIVE backend; it never falls back to sample data.
  const handleRetry = () => {
    const last = lastRequestRef.current;
    if (last && !abortRef.current) run(last);
  };

  const handleProjectType = (type) => {
    if (!result || result.isSample || type === result.response.project_type) return;
    if (!reviewed) return showToast("Review or reject the current candidate first.",false);
    if (!confirmDiscard()) return;
    run({ text: result.text, override: type, provenance: sourceHistory, analysisMode:result.response.analysis_mode||"provider" });
  };

  const handleReset = () => {
    if (!confirmDiscard()) return;
    abortRef.current?.abort();
    abortRef.current = null;
    setLoading(false);
    resultRef.current = null;
    setResult(null);
    setPreviousAnalysis(null);
    setRevisionLog([]);
    setComparison(null);
    setReviewed(true);
    setSourceHistory([]);
    setDraft(null);
    setEditing(false);
    setError(null);
    setPinnedId(null);
    setActiveSpan(null);
    setText("");
  };

  const pin = (id) => setPinnedId((cur) => (cur === id ? null : id));
  // Pin the requirement and bring its card into view; "Missing" items have no highlight to scroll to.
  const focusRequirement = (id) => {
    setTab("requirements");
    setPinnedId(id);
    // Deferred so a collapsed "Missing" card has been rendered first.
    setTimeout(() => scrollToElement(document.querySelector(`[data-requirement-id="${id}"]`), "center"), 50);
  };

  const copyBrief = async (format) => {
    if (!result || !draft) return;
    if (!reviewed || loading) return showToast("Finish analysis and review candidate changes before exporting the brief.", false);
    const fn = format === "markdown" ? formatBriefMarkdown : formatBriefText;
    const prepared = {...toFormatDraft(draft), analysisMode:result.isSample?"sample":result.response.analysis_mode||"provider", intelligence: result.response.intelligence || null, localOmissions: result.response.local_omissions ?? null, changeReview: comparison ? { acknowledged: reviewed, ...comparison } : null};
    const out = format === "json" ? JSON.stringify({draft: prepared, projectType: result.response.project_type, sample: result.isSample, sources: sourceHistory, revisionHistory: revisionLog, traceability: traceRows(result.response), readiness: readinessReport(result.response,reviewed)}, null, 2) : fn(prepared, result.response.project_type);
    const ok = await copyText(out);
    showToast(ok ? "Copied!" : "Copy failed \u2014 select the text and copy it manually", ok);
  };

  const copyQuestions = async () => {
    if (!draft) return;
    const out = formatQuestions(draft.questions.map((q) => ({ text: q.text, priority: q.priority })));
    if (!out) return showToast("No questions to copy", false);
    const ok = await copyText(out);
    return showToast(ok ? "Copied!" : "Copy failed \u2014 select the text and copy it manually", ok);
  };

  const handleClarify = (answers) => {
    if (!result || result.isSample || abortRef.current) return;
    if (!reviewed) return showToast("Review or reject the current candidate first.",false);
    const history = [...sourceHistory, ...answers.map(a => ({label: "Client clarification " + a.id, text: a.text}))];
    const base = history[0]?.text || result.text;
    const combined = base + history.slice(1).map((a, i) => "\n\n[Client clarification " + (i + 1) + "]\n" + a.text).join("");
    if (combined.length > MAX_CHARS) return showToast("Combined request exceeds the configured character limit.", false);
    if (!confirmDiscard()) return;
    run({text: combined, provenance: history, analysisMode:result.response.analysis_mode||"provider"});
  };

  const rejectCandidate = (decisions={}) => {
    if (!previousAnalysis || loading) return;
    if (!window.confirm("Restore the preceding analysis? The rejected candidate remains in the session revision log.")) return;
    setRevisionLog(log=>[...log,{decision:"rejected",decisions,comparison,snapshot:resultRef.current}].slice(-12));
    resultRef.current = previousAnalysis;
    setResult(previousAnalysis);
    setSourceHistory(previousAnalysis.sources || [{label:"Original request",text:previousAnalysis.text}]);
    setDraft(draftFromResponse(previousAnalysis.response));
    setReviewed(true);
    setPinnedId(null);
    setActiveSpan(null);
    setEditing(false);
    setComparison(null);
    setPreviousAnalysis(null);
  };
  const focusedId = hoverId ?? pinnedId;

  const selectTab = (id) => {
    setTab(id);
    if (id === "advanced") setAdvancedOpen(true);
    // If the reader has scrolled past the tab bar, start the new tab from its top.
    if (tabsTop.current?.getBoundingClientRect().top < 0) scrollToElement(tabsTop.current);
  };
  // Only the brief, questions and deliverables are editable, so go there when editing starts.
  const toggleEdit = () => {
    if (!editing && (tab === "requirements" || tab === "advanced")) selectTab("brief");
    setEditing((e) => !e);
  };
  const nextTab = RESULT_TABS[RESULT_TABS.findIndex(([id]) => id === tab) + 1];

  return (
    <div className="flex min-h-screen flex-col">
      {result && draft && reviewed && !loading && <pre className="hidden print:block whitespace-pre-wrap break-words text-sm">{formatBriefText({...toFormatDraft(draft),analysisMode:result.isSample?"sample":result.response.analysis_mode||"provider",intelligence:result.response.intelligence},result.response.project_type)}</pre>}
      <div className="flex flex-1 flex-col print:hidden">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-slate-900">
              <button type="button" onClick={goHome} className="rounded hover:text-indigo-700" aria-label="BriefReady — back to home page">
                BriefReady
              </button>
            </h1>
            <p className="hidden text-sm text-slate-600 sm:block">Turn a client request into a brief you can trust &mdash; only what was actually said is confirmed.</p>
          </div>
          <Button className="shrink-0" onClick={onApp ? goHome : goApp}>
            {onApp ? "Home" : "Open analyser"}
          </Button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 space-y-5 px-4 py-6 sm:px-6">
        {!onApp ? <Landing onStart={goApp} onSample={handleSample} /> : null}
        {onApp && result?.isSample ? (
          <div role="status" data-testid="sample-banner" className="rounded-xl border-2 border-amber-400 bg-amber-100 px-4 py-3 text-sm font-semibold text-amber-950">
            <span aria-hidden="true">{"\u26A0 "}</span>
            {SAMPLE_BANNER}
          </div>
        ) : null}

        {onApp ? <ErrorBanner error={error} onRetry={handleRetry} onDismiss={() => setError(null)} busy={loading} /> : null}

        {!onApp ? null : !result ? (
          <div className="mx-auto max-w-3xl">
            <InputForm
              text={text}
              onTextChange={setText}
              onSubmit={handleSubmit}
              onLocalSubmit={()=>{if(!abortRef.current)run({text,analysisMode:"local_rules"});}}
              onSample={handleSample}
              onCancel={handleCancel}
              loading={loading}
            />
          </div>
        ) : (
          <>
            <ActionBar
              editing={editing}
              onToggleEdit={toggleEdit}
              onCopyBrief={copyBrief}
              onCopyQuestions={copyQuestions}
              onReset={handleReset}
              onPrint={()=>{if(!reviewed || loading) return showToast("Finish review before printing.",false);window.print();}}
              toast={toast}
            />
            {loading && <div role="status" className="flex items-center justify-between gap-3 rounded-lg border bg-white p-3"><span>Reanalysing client sources…</span><button type="button" className="rounded border px-3 py-1.5" onClick={handleCancel}>Cancel analysis</button></div>}
            {result.response.analysis_mode==="local_rules"&&<div role="status" data-testid="local-rules-banner" className="rounded-xl border-2 border-indigo-300 bg-indigo-50 p-3 text-sm font-semibold">Local rules analysis — no AI provider or model used. Limited recognition; inspect the full source and unresolved items.</div>}
            {result.response.analysis_mode==="local_rules" && Array.isArray(result.response.local_omissions) && (
              <details className="rounded-xl border border-amber-200 bg-amber-50 p-4" data-testid="local-coverage">
                <summary className="cursor-pointer font-semibold">Review {result.response.local_omissions.length} skipped or duplicate source clauses</summary>
                <p className="mt-2 text-sm">These clauses were not independently extracted. Review them before sharing the brief. A skipped clause is not a rejected requirement.</p>
                <ul className="mt-2 max-h-80 space-y-2 overflow-auto">
                  {result.response.local_omissions.map(o=><li key={o.start} className="rounded border bg-white p-2 text-sm break-words"><span className="font-medium">{o.reason.replaceAll("_"," ")}</span>: <q>{o.matched_text}</q></li>)}
                </ul>
              </details>
            )}
            <AnalysisSummary response={result.response} isSample={result.isSample} />
            {!reviewed && tab !== "advanced" && (
              <div role="status" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border-2 border-amber-400 bg-amber-50 p-3 text-sm font-semibold text-amber-950">
                <span>The new analysis needs your review before you can export it.</span>
                <Button onClick={() => selectTab("advanced")}>Go to review</Button>
              </div>
            )}
            <div ref={tabsTop} />
            <ResultTabs active={tab} onSelect={selectTab} />
            {editing && <p className="text-sm text-slate-700">Edit mode is on. You can change the Brief, Questions and Deliverables tabs.</p>}

            <TabView id="requirements" active={tab}>
              <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-2">
                <div className="sticky-source">
                  <RequestHighlighter
                    text={result.text}
                    requirements={result.response.requirements}
                    focusedId={focusedId}
                    pinnedId={pinnedId}
                    onSelect={pin}
                    onHover={setHoverId}
                    activeSpan={activeSpan}
                  />
                </div>
                <RequirementGroups
                  response={result.response}
                  text={result.text}
                  focusedId={focusedId}
                  pinnedId={pinnedId}
                  onHover={setHoverId}
                  onPin={pin}
                  onEvidence={setActiveSpan}
                  onProjectTypeChange={handleProjectType}
                  canReanalyse={!result.isSample && reviewed}
                  busy={loading}
                />
              </div>
            </TabView>

            <TabView id="brief" active={tab}>
              <BriefEditor
                draft={draft}
                onChange={setDraft}
                editing={editing}
                projectType={result.response.project_type}
              />
            </TabView>

            <TabView id="questions" active={tab}>
              <QuestionList
                questions={draft.questions}
                onChange={(questions) => setDraft({ ...draft, questions })}
                editing={editing}
                onFocusRequirement={focusRequirement}
                onCopy={copyQuestions}
              />
              <MessageGenerator key={result.text} questions={draft.questions} onToast={showToast} />
            </TabView>

            <TabView id="deliverables" active={tab}>
              <Checklist
                deliverables={draft.deliverables}
                onChange={(deliverables) => setDraft({ ...draft, deliverables })}
                editing={editing}
                onFocusRequirement={focusRequirement}
              />
            </TabView>

            <TabView id="advanced" active={tab}>
              <details key={result.text} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm" data-testid="advanced" open={advancedOpen} onToggle={(e) => setAdvancedOpen(e.currentTarget.open)}>
                <summary className="cursor-pointer font-semibold text-indigo-800">Advanced analysis{!reviewed ? " · Review changes before export" : ""}</summary>
                <div className="mt-4 space-y-4">
              <IntelligencePanel response={result.response} comparison={comparison} reviewed={reviewed} onReview={(decisions)=>{if(!reviewGate(comparison,decisions).canAccept)return;setReviewed(true);setRevisionLog(log=>[...log,{decision:"acknowledged_for_draft",decisions,comparison,snapshot:resultRef.current}].slice(-12));}} revisionLog={revisionLog} onReject={previousAnalysis && !reviewed ? rejectCandidate : null} onFocusRequirement={focusRequirement} />
              <ClarificationPanel key={result.text} response={result.response} history={sourceHistory} busy={loading} sample={result.isSample} onSubmit={handleClarify} />
                </div>
              </details>
            </TabView>

            {nextTab && nextTab[0] !== "advanced" && (
              <div className="flex justify-end">
                <Button variant="primary" onClick={() => selectTab(nextTab[0])}>
                  Next: {nextTab[1]} <span aria-hidden="true">&rarr;</span>
                </Button>
              </div>
            )}
          </>
        )}
      </main>

      <footer className="mx-auto w-full max-w-7xl border-t border-slate-200 px-4 py-6 text-xs text-slate-600 sm:px-6">
        Revision history is kept in this browser session only. AI mode sends text to the configured provider; local rules mode does not. Always review before sharing.
      </footer>
      </div>
    </div>
  );
}
