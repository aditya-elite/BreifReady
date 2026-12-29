import { test } from 'node:test';
import assert from 'node:assert/strict';
import { addMessage, createWorkspace, decide, mergeGenerated, syncWorkspace, undoDecision, updateItem } from '../src/lib/workspace.js';
import { currentBrief, currentScope } from '../src/lib/current.js';
import { approvedView } from '../src/lib/effective.js';
import { draftFromResponse } from '../src/lib/draft.js';
import { testsJson } from '../src/lib/exports.js';

const req = (title, extra = {}) => ({ id: 'R1', title, status: 'CONFIRMED', evidence: [{ quote: title, backend: { verified: true, matched_text: title } }], ...extra });
const response = { requirements: [req('Login')], deliverables: [{ id: 'D1', item: 'Login screen', requirement_id: 'R1', tag: 'suggested' }], questions: [], brief: { project_overview: 'Login', confirmed_scope: ['Login'], to_be_confirmed: [] } };
const specs = (text) => ({
  criteria: [{ id: 'AC1', requirement_key: 'R1', text, measurable: true, origin: 'suggested', evidence: ['Login'] }],
  tests: [{ id: 'TC1', requirement_key: 'R1', criterion_id: 'AC1', type: 'positive', scenario: text, preconditions: [], steps: ['step'], expected: text, origin: 'suggested', evidence: ['Login'] }], gaps: [],
});
const change = (ws) => {
  const next = addMessage(ws, 'Change login to email login', 'rules', [{ type: 'modification', target_key: 'R1', instruction: 'Change login to email login', confidence: 'clear', ambiguities: [] }]);
  return decide(next, next.proposals.at(-1).id, 'approved', { wording: 'Email login' });
};

test('undo after regeneration with reused IDs does not approve different specifications', () => {
  let ws = mergeGenerated(createWorkspace(response), specs('Original test'), ['R1']);
  ws = updateItem(ws, 'criteria', 'AC1', { review: 'approved' });
  ws = updateItem(ws, 'tests', 'TC1', { review: 'approved' });
  ws = change(ws);
  ws = mergeGenerated(ws, specs('New email test'), ['R1']);
  ws = undoDecision(ws, ws.proposals[0].id);
  assert.equal(ws.requirements[0].title, 'Login');
  for (const item of [...ws.criteria, ...ws.tests]) {
    assert.equal(item.review, 'pending');
    assert.equal(item.stale, true);
  }
});

test('undo without regeneration restores original review status', () => {
  let ws = mergeGenerated(createWorkspace(response), specs('Original test'), ['R1']);
  ws = updateItem(ws, 'tests', 'TC1', { review: 'approved' });
  ws = change(ws);
  ws = undoDecision(ws, ws.proposals[0].id);
  assert.equal(ws.tests[0].review, 'approved');
  assert.equal(ws.tests[0].stale, false);
});

test('regeneration keeps the criterion referenced by a preserved reviewed test', () => {
  let ws = mergeGenerated(createWorkspace(response), specs('Login test'), ['R1']);
  ws = updateItem(ws, 'tests', 'TC1', { review: 'approved' });
  ws = mergeGenerated(ws, specs('Different suggestion'), ['R1']);
  assert.ok(ws.tests.every(t => ws.criteria.some(c => c.id === t.criterionId && c.requirementKey === t.requirementKey)));
  assert.equal(ws.tests[0].review, 'approved');
  assert.equal(ws.criteria.find(c => c.id === ws.tests[0].criterionId).text, 'Login test');
});

test('reanalysis of the same title with exclusion invalidates reviews and excludes test exports', () => {
  let ws = mergeGenerated(createWorkspace(response), specs('Login test'), ['R1']);
  ws = updateItem(ws, 'tests', 'TC1', { review: 'approved' });
  const next = { ...response, requirements: [req('Login', { status: 'UNCLEAR', is_exclusion: true })] };
  ws = syncWorkspace(ws, next);
  assert.equal(ws.requirements[0].exclusion, true);
  assert.equal(ws.tests[0].stale, true);
  assert.equal(ws.tests[0].review, 'pending');
  assert.equal(JSON.parse(testsJson(ws)).tests.length, 0);
  assert.equal(currentScope(ws, next).counts.excluded, 1);
});

test('reapproved outdated test cannot inherit a previous passing result', () => {
  let ws = mergeGenerated(createWorkspace(response), specs('Login test'), ['R1']);
  ws = updateItem(ws, 'tests', 'TC1', { run: 'passed' });
  ws = change(ws);
  ws = updateItem(ws, 'tests', 'TC1', { review: 'approved' });
  assert.equal(ws.tests[0].run, 'not_run');
  assert.equal(ws.tests[0].version, ws.requirements[0].versions.length);
  assert.equal(ws.tests[0].runs[0].run, 'passed');
});

test('approved scope change never promotes a suggested deliverable', () => {
  const ws = change(createWorkspace(response));
  const doc = approvedView(draftFromResponse(response), ws).draft;
  assert.equal(doc.deliverables[0].tag, 'suggested');
  assert.match(doc.deliverables[0].text, /not yet agreed/);
  assert.match(currentBrief(currentScope(ws, response)), /not yet agreed/);
});

test('an already cancelled AI workspace request never reaches the provider', async () => {
  const { generateTests } = await import('../src/api/workspace.js');
  const controller = new AbortController();
  controller.abort();
  const original = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = async () => { calls++; throw new Error('unexpected network call'); };
  try {
    await assert.rejects(generateTests([], 'ai', controller.signal), /Cancelled/);
    assert.equal(calls, 0);
  } finally {
    globalThis.fetch = original;
  }
});

test('current intelligence replaces old titles, never copies old offsets to approved follow-up text, and flags original dependencies', async () => {
  const {currentAnalysis,currentTraceCsv} = await import('../src/lib/currentAnalysis.js');
  const original = {
    ...response, requirements:[req('Login'),{...req('Dashboard'),id:'R2'}],
    intelligence:{requirements:[],constraints:[{id:'C1',requirement_id:'R1',metric:'limit',quote:'Login'}],
      edges:[{source:'R2',target:'R1',relation:'depends_on',inferred:true}]},
  };
  const ws = change(mergeGenerated(createWorkspace(original),specs('Login check'),['R1']));
  const actual = currentAnalysis(ws,original);
  const changed = actual.rows.find(r=>r.key==='R1');
  assert.equal(changed.title,'Email login');
  assert.ok(changed.evidence.every(e=>e.start===null&&e.end===null));
  assert.equal(changed.evidence[0].source,'reviewer_approved_client_quote');
  assert.equal(actual.constraints.length,0);
  assert.equal(actual.graph.edges.length,0);
  assert.equal(actual.reviewLinks[0].target,'R1');
  assert.equal(changed.testRecords[0].stale,true);
  assert.match(currentTraceCsv(actual.rows),/Email login/);
  assert.match(currentTraceCsv(actual.rows),/reviewer_approved_client_quote/);
  assert.equal(original.requirements[0].title,'Login');
});

test('removed requirement disappears from current trace and graph; undo restores original edge', async () => {
  const {currentAnalysis} = await import('../src/lib/currentAnalysis.js');
  const baseline={...response,requirements:[req('Login'),{...req('Dashboard'),id:'R2'}],
    intelligence:{requirements:[],constraints:[],edges:[{source:'R2',target:'R1',relation:'depends_on',inferred:true}]}};
  let ws=addMessage(createWorkspace(baseline),'remove login','rules',[{type:'removal',target_key:'R1',instruction:'remove login',confidence:'clear',ambiguities:[]}]);
  ws=decide(ws,ws.proposals[0].id,'approved');
  let view=currentAnalysis(ws,baseline);
  assert.deepEqual(view.rows.map(r=>r.key),['R2']);
  assert.deepEqual(view.graph.nodes.map(n=>n.id),['R2']);
  assert.equal(view.reviewLinks[0].reason,'Prerequisite removed or no longer applicable');
  ws=undoDecision(ws,ws.proposals[0].id);
  view=currentAnalysis(ws,baseline);
  assert.equal(view.graph.edges.length,1);
  assert.equal(view.reviewLinks.length,0);
});

test('undecided change never appears in current intelligence', async () => {
  const {currentAnalysis}=await import('../src/lib/currentAnalysis.js');
  const ws=addMessage(createWorkspace(response),'add chat','rules',[{type:'addition',target_key:null,instruction:'add chat',confidence:'clear',ambiguities:[]}]);
  assert.equal(currentAnalysis(ws,response).rows.length,1);
  assert.equal(currentAnalysis(ws,response).scope.counts.pending,1);
});
