import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {analyzeRequest} from "../src/api/analyze.js";
const sample=JSON.parse(readFileSync(new URL("../src/data/sample.json",import.meta.url)));
const args={text:"Build a website.",baseUrl:"http://localhost"};
const reply=mode=>({ok:true,json:async()=>({...sample,analysis_mode:mode})});
test("local mode explicitly selects its own endpoint",async()=>{
  const result=await analyzeRequest({...args,analysisMode:"local_rules",fetchImpl:async(url,init)=>{
    assert.equal(url,"http://localhost/analyze/local");
    assert.equal(JSON.parse(init.body).text,args.text);
    return reply("local_rules");
  }});
  assert.equal(result.analysis_mode,"local_rules");
});
test("a provider-mode request cannot silently become a local response",async()=>{
  await assert.rejects(analyzeRequest({...args,fetchImpl:async(url)=>{
    assert.equal(url,"http://localhost/analyze");
    return reply("local_rules");
  }}),{kind:"invalid_model_output"});
});
test("local mode refuses unlabelled or provider responses",async()=>{
  for (const mode of [undefined,"provider","scripted_sample"])
    await assert.rejects(analyzeRequest({...args,analysisMode:"local_rules",fetchImpl:async()=>reply(mode)}),{kind:"invalid_model_output"});
});
test("local omissions must match the exact submitted UTF-16 source",async()=>{
  const text="Build a website. 🚀 Meeting tomorrow.";
  const start=text.indexOf("🚀");
  const entry={start,end:text.length,matched_text:text.slice(start),reason:"unsupported_pattern"};
  const fetchImpl=async()=>({ok:true,json:async()=>({...sample,analysis_mode:"local_rules",local_omissions:[entry]})});
  assert.equal((await analyzeRequest({...args,text,analysisMode:"local_rules",fetchImpl})).local_omissions[0].matched_text,entry.matched_text);
  entry.start++;
  await assert.rejects(analyzeRequest({...args,text,analysisMode:"local_rules",fetchImpl}),{kind:"invalid_model_output"});
});
