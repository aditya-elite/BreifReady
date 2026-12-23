import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {draftFromResponse,toFormatDraft,verifiedDeliverable} from '../src/lib/draft.js';
import {formatBriefText,formatBriefMarkdown} from '../src/lib/format.js';
const response = JSON.parse(readFileSync(new URL('../src/data/sample.json',import.meta.url),'utf8'));
test('unedited confirmed scope has evidence references',()=>{
 const d=toFormatDraft(draftFromResponse(response));
 assert.ok(d.scope.length>0);
 assert.ok(d.scope.every(x => /\[R\d+\]$/.test(x)));
 assert.ok(d.evidence.some(x=>x.quotes.length));
});
test('edited and newly added scope are not confirmed',()=>{
 const draft=draftFromResponse(response);
 draft.scope[0].text='Invented admin product';
 draft.scope.push({id:'new',text:'New commitment'});
 const d=toFormatDraft(draft);
 assert.ok(d.proposedScope.includes('Invented admin product'));
 assert.ok(d.proposedScope.includes('New commitment'));
 assert.ok(!d.scope.join(' ').includes('Invented admin product'));
 assert.match(formatBriefText(d,response.project_type),/HUMAN PROPOSALS \(NOT VERIFIED\)/);
 assert.match(formatBriefMarkdown(d,response.project_type),/## Human proposals \(not verified\)/);
});
test('edited confirmed deliverable is suggested',()=>{
 const draft=draftFromResponse(response);
 const item=draft.deliverables.find(verifiedDeliverable);
 assert.ok(item);
 item.text='Unsupported new deliverable';
 assert.equal(verifiedDeliverable(item),false);
 assert.equal(toFormatDraft(draft).deliverables.find(i=>i.text===item.text).tag,'suggested');
});
test('modified overview is labelled',()=>{
 const draft=draftFromResponse(response);
 draft.overview='Rewritten overview';
 assert.match(toFormatDraft(draft).overview,/Human-edited draft/);
});
test('evidence is exported',()=>{
 const draft=toFormatDraft(draftFromResponse(response));
 assert.match(formatBriefText(draft,response.project_type),/SOURCE EVIDENCE/);
 assert.match(formatBriefMarkdown(draft,response.project_type),/## Source evidence/);
});
