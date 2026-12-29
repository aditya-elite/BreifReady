"""No network, no provider: concurrent httpx requests through actual FastAPI ASGI.
Concurrency is in flight tasks in one event loop, NOT multi-worker HTTP load."""
import asyncio,json,time,statistics,math,platform,resource,os
import httpx
from app.main import create_app
from app.config import Settings
from app.llm.factory import get_llm_provider
SOURCE=["Build a website. Add a contact form. Budget is INR 5000.", "Create an API. Response time must be below 200 ms. Response time must be at least 2 seconds.", "Build a website. Add a contact form. "+("We have a meeting planned; "*120)]
async def run():
 app=create_app(Settings(rate_limit_per_minute=500,rate_limit_per_day=500,allowed_origins=[]))
 def forbidden(): raise AssertionError("no provider during local benchmark")
 app.dependency_overrides[get_llm_provider]=forbidden
 stages=[]
 async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://local.test") as client:
  await client.post("/analyze/local",json={"text":SOURCE[0]})
  for concurrency in (1,4,8,16):
   sem=asyncio.Semaphore(concurrency)
   async def call(i):
    async with sem:
     start=time.perf_counter();r=await client.post("/analyze/local",json={"text":SOURCE[i%len(SOURCE)]})
     return (1000*(time.perf_counter()-start),r.status_code,r.json().get("analysis_mode"))
   wall=time.perf_counter();cpu=time.process_time()
   rows=await asyncio.gather(*(call(i) for i in range(24)))
   elapsed=time.perf_counter()-wall;times=sorted(r[0] for r in rows)
   quant=lambda q:round(times[math.ceil(q*len(times))-1],3)
   stages.append(dict(concurrency=concurrency,requests=len(rows),success=sum(r[1]==200 and r[2]=="local_rules" for r in rows),status_counts={str(s):sum(r[1]==s for r in rows) for s in set(r[1] for r in rows)},p50_ms=quant(.5),p95_ms=quant(.95),p99_ms=quant(.99),mean_ms=round(statistics.mean(times),3),requests_per_second=round(len(rows)/elapsed,2),wall_seconds=round(elapsed,3),process_cpu_seconds=round(time.process_time()-cpu,3),process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
 print(json.dumps(dict(mode="in-process ASGI, one process, local rules only; excludes TCP/UI/provider; 24 per stage, small mixed synthetic requests; RSS cumulative across stages",platform=platform.platform(),python=platform.python_version(),logical_cpu_count=os.cpu_count(),stages=stages),indent=2))
if __name__=="__main__":asyncio.run(run())
