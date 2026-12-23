import test from "node:test";
import assert from "node:assert/strict";
import {graphNeighborhood} from "../src/lib/graph.js";
const graph={nodes:[{id:"R1",label:"Login",kind:"requirement"},{id:"R2",label:"Dashboard",kind:"requirement"},{id:"Q1",label:"Access?",kind:"question"},{id:"D1",label:"Dashboard build",kind:"deliverable"}],edges:[{source:"R2",target:"R1",relation:"depends_on"},{source:"Q1",target:"R1",relation:"clarifies"},{source:"D1",target:"R2",relation:"implements"}]};
test("graph includes neighbors, no dangling edges",()=>{const r=graphNeighborhood(graph,"R1");assert.deepEqual(r.nodes.map(n=>n.id),["R1","R2","Q1"]);assert.equal(r.edges.length,2);});
test("search and bounds do not produce dangling links",()=>{const r=graphNeighborhood(graph,null,"Access",2);assert.equal(r.active,"Q1");assert.ok(r.edges.every(e=>r.nodes.some(n=>n.id===e.source)&&r.nodes.some(n=>n.id===e.target)));});

import {dependencyCycles} from "../src/lib/graph.js";
test("cycle detection identifies only cyclic dependency nodes",()=>{
  const x={edges:[{source:"R1",target:"R2",relation:"depends_on"},{source:"R2",target:"R1",relation:"depends_on"},{source:"R3",target:"R1",relation:"depends_on"}]};
  assert.deepEqual(dependencyCycles(x),["R1","R2"]);
});
