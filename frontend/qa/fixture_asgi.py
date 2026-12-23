import sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'backend'))
from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.llm.factory import get_llm_provider
from app.llm.base import LLMClient
from scripts.generate_sample import scripted_answer
class Fake(LLMClient):
    async def analyze(self,system_prompt,user_prompt,json_schema,timeout_s):
        data=scripted_answer()
        if "Budget is INR 5000" in user_prompt:
            data["requirements"].append({"id":"R20","title":"Budget is INR 5000","status":"CONFIRMED","evidence":[{"quote":"Budget is INR 5000"}],"checklist_key":"budget"})
        return data
app=create_app(Settings(llm_timeout_s=5.0))
endpoint=sys.argv[1] if len(sys.argv)>1 else '/analyze'
if endpoint not in ('/analyze','/analyze/local'): raise ValueError('Unexpected QA endpoint')
def forbidden():raise AssertionError('Local analysis must not resolve provider')
app.dependency_overrides[get_llm_provider]=forbidden if endpoint=='/analyze/local' else lambda:lambda:Fake()
payload=json.load(sys.stdin)
with TestClient(app) as client:
    response=client.post(endpoint,json=payload)
print(json.dumps({"status":response.status_code,"body":response.json()}))
