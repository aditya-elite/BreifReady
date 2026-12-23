"""Local-only React diagnostic smoke + real FastAPI route + scripted provider.
Not Vite production build. Requires diagnostic web folder created by diagnostic-build.cjs.
"""
import os,sys,time,threading
from pathlib import Path
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parents[1]/'backend'))
from app.main import create_app
from app.config import Settings
from app.llm.factory import get_llm_provider
from app.llm.base import LLMClient
from scripts.generate_sample import scripted_answer,SAMPLE_TEXT
import uvicorn
from playwright.sync_api import sync_playwright
class Fake(LLMClient):
    async def analyze(self,system_prompt,user_prompt,json_schema,timeout_s):
        data=scripted_answer()
        if "Budget is INR 5000" in user_prompt:
            data["requirements"].append({"id":"R20","title":"Budget is INR 5000","status":"CONFIRMED","evidence":[{"quote":"Budget is INR 5000"}],"checklist_key":"budget"})
        return data
app=create_app(Settings(allowed_origins=["http://127.0.0.1:8765"],llm_timeout_s=5.0))
app.dependency_overrides[get_llm_provider]=lambda:lambda:Fake()
server=uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=8766,log_level="error"))
threading.Thread(target=server.run,daemon=True).start()
class Handler(SimpleHTTPRequestHandler):
    extensions_map={**SimpleHTTPRequestHandler.extensions_map,".jsx":"text/javascript",".mjs":"text/javascript",".js":"text/javascript"}
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT/'web'),**kwargs)
    def log_message(self,*args):pass
httpd=ThreadingHTTPServer(("127.0.0.1",8765),Handler)
threading.Thread(target=httpd.serve_forever,daemon=True).start()
time.sleep(.4)
errors=[]
def ok(condition,label):
    assert condition,label
    print("PASS",label,flush=True)
with sync_playwright() as p:
    browser=p.chromium.launch(executable_path=os.getenv("PLAYWRIGHT_CHROMIUM_EXECUTABLE") or None,headless=True,args=["--no-sandbox"])
    context=browser.new_context(viewport={"width":1400,"height":900},accept_downloads=True,permissions=["clipboard-read","clipboard-write"])
    page=context.new_page()
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto("http://127.0.0.1:8765/#analyse")
    for width in (390,1400):
        page.set_viewport_size({"width":width,"height":844})
        page.reload()
        page.get_by_role("button",name="Load Sample Request").click()
        advanced=page.get_by_test_id("advanced")
        ok(not advanced.evaluate("el=>el.open"),"advanced starts closed")
        advanced.locator("summary").first.click()
        page.get_by_role("heading",name="Requirements intelligence").wait_for()
        page.locator('button[aria-label^="Show in request"]').first.click()
        page.locator('[data-active="true"]').first.wait_for()
        baseline=page.locator('[data-requirement-id]').all_text_contents()
        original=page.get_by_test_id("request-text").text_content()
        page.get_by_role("button",name="Edit mode").click()
        page.get_by_role("textbox",name="Project overview",exact=True).fill("Reviewed locally")
        page.get_by_role("button",name="Done editing").click()
        ok(baseline==page.locator('[data-requirement-id]').all_text_contents() and original==page.get_by_test_id("request-text").text_content(),"edit leaves evidence and statuses intact")
        page.get_by_role("button",name="Copy message",exact=True).click()
        page.wait_for_function("async()=>await navigator.clipboard.readText()===document.querySelector('#client-message').value")
        ok(page.evaluate("document.documentElement.scrollWidth <= innerWidth"),f"no page overflow at {width}")
        if width==390:page.on("dialog",lambda dialog: dialog.accept())
    page.get_by_role("button",name="Traceability",exact=True).click()
    ok(page.get_by_role("table").is_visible(),"traceability matrix rendered")
    with page.expect_download() as dl: page.get_by_role("button",name="Export visible rows (CSV)").click()
    ok(dl.value.suggested_filename=="briefready-traceability.csv","CSV export downloads")
    page.get_by_role("button",name="Dependencies",exact=True).click()
    ok(page.locator('svg[aria-label="Dependency neighborhood diagram"]').is_visible(),"dependency graph renders")
    page.get_by_role("button",name="Analyse another request").click()
    page.locator("textarea").first.fill(SAMPLE_TEXT)
    with page.expect_response(lambda r:r.url.endswith("/analyze") and r.request.method=="POST") as response:
        page.get_by_role("button",name="Analyse Request").click()
    ok(response.value.status==200,"actual local FastAPI /analyze returns 200 with scripted provider")
    page.get_by_test_id("advanced").locator("summary").first.click()
    page.get_by_role("heading",name="Requirements intelligence").wait_for()
    ok(page.get_by_test_id("sample-banner").count()==0,"live-style request distinct from cached sample (provider scripted in test)")
    page.get_by_role("button",name="Enter client answers").click()
    page.get_by_placeholder("Client's exact answer").first.fill("Budget is INR 5000")
    with page.expect_response(lambda r:r.url.endswith("/analyze") and r.request.method=="POST") as response:
        page.get_by_role("button",name="Reanalyse with 1 client answer(s)").click()
    ok(response.value.status==200,"clarification reanalysis calls backend")
    page.get_by_test_id("advanced").locator("summary").first.click()
    page.get_by_role("button",name="Review changes",exact=True).click()
    apply=page.get_by_role("button",name="Apply reviewed candidate for draft export")
    ok(apply.is_disabled(),"candidate export gate initially blocked")
    for select in page.locator('select[aria-label^="Review "]').all():select.select_option("accept")
    ok(apply.is_enabled(),"all review decisions unlock candidate application")
    apply.click()
    page.get_by_role("button",name="Copy brief").click()
    page.get_by_role("menuitem",name="Structured JSON (with evidence)").click()
    ok("traceability" in page.evaluate("navigator.clipboard.readText()"),"structured clipboard export after review")
    page.set_viewport_size({"width":390,"height":844})
    page.get_by_role("button",name="Traceability",exact=True).click()
    ok(page.get_by_role("table").is_visible(),"mobile matrix remains accessible")
    ok(page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),"no page-level mobile horizontal overflow")
    ok(not errors,"no uncaught page errors")
    browser.close()
httpd.shutdown();server.should_exit=True
