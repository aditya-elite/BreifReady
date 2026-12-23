import test from "node:test";
import assert from "node:assert/strict";
import {compareAnalyses} from "../src/lib/impact.js";
const req=(id,title,status="CONFIRMED")=>({id,title,status,evidence:[]});
test("IDs are local, not identity",()=>{
 const a={requirements:[req("R1","Website"),req("R2","Login")]};
 const b={requirements:[req("R2","Website"),req("R1","Login")]};
 assert.equal(compareAnalyses(a,b).changes.length,0);
});
test("impact follows inferred dependencies and explicit deliverables",()=>{
 const a={requirements:[req("R1","Login"),req("R2","Dashboard")]};
 const b={requirements:[req("R1","Login","UNCLEAR"),req("R2","Dashboard")],intelligence:{nodes:[{id:"R1"},{id:"R2"},{id:"D1"}],edges:[{source:"R2",target:"R1",relation:"depends_on"},{source:"D1",target:"R2",relation:"implements"}]}};
 assert.deepEqual(compareAnalyses(a,b).currentImpacts.map(x=>x.id),["R2","D1"]);
});
test("renamed requirements require manual matching",()=>{
 assert.equal(compareAnalyses({requirements:[req("R1","Website")]},{requirements:[req("R1","Web portal")]}).changes.length,2);
});

test("deliverable and question changes require review even when scope does not change",()=>{
 const a={requirements:[req("R1","Website")],deliverables:[{item:"Website",tag:"confirmed",requirement_id:"R1"}]};
 const b={...a,deliverables:[{item:"New design",tag:"suggested",requirement_id:"R1"}]};
 const diff=compareAnalyses(a,b);
 assert.equal(diff.changes.length,0);
 assert.equal(diff.requiresReview,true);
 assert.deepEqual(diff.sectionChanges,["deliverables"]);
});

test("changed numeric bounds and inferred links require review independently of requirement IDs",()=>{
 const a={requirements:[req("R1","Budget"),req("R2","Payment")],intelligence:{constraints:[{requirement_id:"R1",metric:"budget",comparator:"le",canonical_value:"5000",canonical_unit:"INR"}],edges:[]}};
 const b={requirements:[req("R2","Budget"),req("R1","Payment")],intelligence:{constraints:[{requirement_id:"R2",metric:"budget",comparator:"le",canonical_value:"6000",canonical_unit:"INR"}],edges:[{source:"R1",target:"R2",relation:"depends_on",inferred:true}]}};
 const d=compareAnalyses(a,b);assert.equal(d.changes.length,0);assert.deepEqual(d.sectionChanges,["constraints","dependencies"]);assert.equal(d.requiresReview,true);
});
