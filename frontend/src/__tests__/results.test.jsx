import React from "react";
import {it,expect} from "vitest";
import {render,screen,within} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../App.jsx";
import {SAMPLE_RESPONSE as sample} from "../data/sampleResponse.js";

async function load(){
  window.location.hash="#analyse";
  const user=userEvent.setup();
  render(<App/>);
  await user.click(screen.getByRole("button",{name:"Load Sample Request"}));
  return user;
}
it("opens and closes advanced results on click",async()=>{
  const user=await load();
  const details=screen.getByTestId("advanced");
  expect(details.open).toBe(false);
  await user.click(details.querySelector("summary"));
  expect(details.open).toBe(true);
  await user.click(details.querySelector("summary"));
  expect(details.open).toBe(false);
});
it("reveals missing items without truncating copied output",async()=>{
  const user=await load();
  const group=within(document.querySelector("#group-missing").parentElement);
  const toggle=group.getByRole("button",{name:/Show \d+ more/});
  const count=sample.requirements.filter(r=>r.status==="MISSING").length;
  expect(toggle).toHaveAttribute("aria-expanded","false");
  expect(group.getAllByRole("listitem")).toHaveLength(5);
  await user.click(toggle);
  expect(group.getAllByRole("listitem")).toHaveLength(count);
  await user.click(toggle);
  await user.click(screen.getByRole("button",{name:"Copy brief"}));
  await user.click(screen.getByRole("menuitem",{name:"Plain text"}));
  const brief=await navigator.clipboard.readText();
  for(const item of sample.brief.to_be_confirmed) expect(brief).toContain(item);
  await user.click(screen.getAllByRole("button",{name:"Copy questions"})[0]);
  const questions=await navigator.clipboard.readText();
  for(const q of sample.questions) expect(questions).toContain(q.text);
});
