"""Regression checks with a synthetic model boundary and the real HTTP/MCP stack.
No provider key or paid API calls required. Not a Gemini quality benchmark.
"""
import json, os, socket, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[1]

class ModelStub(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        messages=body["messages"]
        text=[m["content"] for m in messages if m["role"]=="user"][-1]
        if "quota regression" in text:
            self.send_response(429);self.send_header("Retry-After","60");self.end_headers();return
        msg={"role":"assistant","content":"What would you like?"}
        if "dessert" in text:
            msg["content"]="No dessert available. Would you like a different dish?"
        elif "dinner" in text:
            msg["content"]="Here are a few dinner ideas. Which would you like?"
        elif "spicy" in text or "nice" in text or "tasty" in text or "hungry" in text:
            tool_results=[m for m in messages if m["role"]=="tool"]
            if not tool_results:
                msg={"role":"assistant","content":None,"tool_calls":[{"id":"search-1","type":"function","function":{"name":"search_restaurants","arguments":json.dumps({"limit":5})}}]}
            elif len(tool_results)==1:
                d=json.loads(tool_results[0]["content"])["dishes"][0]
                msg={"role":"assistant","content":None,"tool_calls":[{"id":"add-1","type":"function","function":{"name":"add_to_cart","arguments":json.dumps({"dish_id":d["id"],"quantity":1})}}]}
            else:msg["content"]="I've selected your dish."
        payload=json.dumps({"choices":[{"message":msg}],"usage":{"prompt_tokens":50,"completion_tokens":20}}).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(payload)));self.end_headers();self.wfile.write(payload)

def free_port():
    with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]

def main():
    stub=ThreadingHTTPServer(("127.0.0.1",0),ModelStub)
    threading.Thread(target=stub.serve_forever,daemon=True).start()
    port=free_port();url=f"http://127.0.0.1:{port}"
    passed=[]
    def check(name,condition):
        if not condition:raise AssertionError(name)
        passed.append(name);print("PASS",name,flush=True)
    with tempfile.TemporaryDirectory() as temp:
        env=os.environ|{"LLM_API_KEY":"synthetic-test-key","LLM_MODEL":"test-model","LLM_BASE_URL":f"http://127.0.0.1:{stub.server_port}","TWIGGY_DB":str(Path(temp)/"test.sqlite3"),"PUBLIC_URL":url,"INTERNAL_MCP_URL":url+"/mcp","PORT":str(port)}
        for name in ("LLM_INPUT_PER_MILLION","LLM_OUTPUT_PER_MILLION"):env.pop(name,None)
        with open(Path(temp)/"server.log","w+") as log:
            proc=subprocess.Popen([sys.executable,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port",str(port)],cwd=ROOT,env=env,stdout=log,stderr=log)
            try:
                client=httpx.Client(base_url=url,timeout=40,trust_env=False)
                for _ in range(100):
                    try:
                        if client.get("/health").is_success:break
                    except httpx.HTTPError:pass
                    time.sleep(.1)
                else:raise RuntimeError("Test server did not start")
                def user(city,allergens=()):
                    token=client.post("/api/eval/token",json={"diet":"veg","city":city,"allergens":list(allergens),"budget":500}).raise_for_status().json()["token"]
                    return {"Authorization":"Bearer "+token}
                def chat(h,text):
                    events=[json.loads(l) for l in client.post("/api/chat",headers=h,json={"text":text}).raise_for_status().text.splitlines()]
                    return next(e for e in events if e["type"]=="final")
                for vague in ("something nice","Could you get me anything tasty please?","I'm hungry","I want a good meal"):
                    h=user("Bengaluru")
                    a=chat(h,vague)
                    check("Vague request needs clarification: "+vague,a["kind"]=="clarification" and a["mode"]=="deterministic" and "?" in a["reply"] and not a["cart"]["items"] and not a["order"] and a["metrics"]["usage"]["model_requests"]==0)
                    y=chat(h,"yes")
                    check("Bare yes after clarification cannot order: "+vague,not y["order"] and not y["cart"]["items"])
                h=user("Mumbai",["tree_nut"])
                a=chat(h,"a dessert under 150")
                check("Unavailable dessert gets grounded no-match rather than unsupported prose",a["kind"]=="alternative" and a["mode"]=="llm_grounded_repair" and not a["cart"]["items"] and not a["order"])
                check("Successful provider use measured during repair",a["metrics"]["usage"]["model_responses"]==1 and a["metrics"]["usage"]["input_tokens"]==50)
                h=user("Delhi",["dairy"])
                a=chat(h,"a vegetarian dinner without dairy under 350")
                check("Broad meal is staged even if the model only recommends",a["kind"]=="preview" and a["mode"]=="llm_grounded_repair" and 0<a["cart"]["total"]<=350 and not a["order"])
                check("Meal is a safe main dish, not a snack",all(i["veg_type"]=="veg" and "dairy" not in i["allergens"] and i["cuisine"] not in ("Street Food","Desserts") for i in a["cart"]["items"]))
                o=chat(h,"yes")
                check("Checkout is real MCP and not counted as LLM execution",o["kind"]=="order" and o["mode"]=="deterministic" and o["metrics"]["usage"]["model_requests"]==0)
                h=user("Delhi",["dairy"])
                a=chat(h,"Show me vegetarian dairy-free dinner options under 350")
                check("Explicit browsing does not force a cart",not a["cart"]["items"] and not a["order"] and a["mode"]=="llm")
                h=user("Bengaluru",["peanut"])
                a=chat(h,"Order something spicy under 300")
                check("Normal model tool calls go through real MCP and only preview",a["mode"]=="llm" and a["kind"]=="preview" and a["cart"]["total"]<=300 and not a["order"] and a["metrics"]["usage"]["model_responses"]==3)
                # Vague edits must not modify an existing cart or reuse its old preview.
                before=a["cart"]
                a=chat(h,"anything tasty")
                check("Vague turn preserves existing cart",a["kind"]=="clarification" and a["cart"]["items"]==before["items"] and a["cart"]["revision"]==before["revision"])
                y=chat(h,"yes")
                check("Vague turn invalidates stale chat approval",not y["order"])
                # Exercise the rubric's exact relative-spice edit with an existing
                # hot preference and a multi-line cart. Use the actual catalogue.
                h=user("Bengaluru",["peanut"])
                a=chat(h,"Order something spicy under 600")
                assert a["kind"]=="preview"
                paneer=next(d for d in client.get("/api/restaurants",headers=h,params={"query":"paneer","max_price":210,"limit":100}).raise_for_status().json()["dishes"] if d["spice_level"]>=4)
                other=next(d for d in client.get("/api/restaurants",headers=h,params={"max_price":170,"limit":100}).raise_for_status().json()["dishes"] if d["id"]!=paneer["id"] and "paneer" not in d["name"].lower())
                client.post("/api/cart",headers=h,json={"dish_id":paneer["id"],"quantity":2,"operation":"replace","max_total":600}).raise_for_status()
                before=client.post("/api/cart",headers=h,json={"dish_id":other["id"],"quantity":1}).raise_for_status().json()
                old_preview=client.post("/api/order/preview",headers=h).raise_for_status().json()
                a=chat(h,"swap the paneer for something less spicy")
                check("Relative spice swap uses current cart, no conflicting stale hot preference",a["kind"]=="preview" and a["mode"]=="deterministic" and not a["order"] and len(a["cart"]["items"])>=1)
                lines={line["id"]:line for line in a["cart"]["items"]}
                # The chosen replacement might merge into the other existing line.
                check("Atomic swap preserves other servings and total quantity",paneer["id"] not in lines and other["id"] in lines and lines[other["id"]]["quantity"]>=1 and sum(i["quantity"] for i in lines.values())==3)
                replacement=[i for i in lines.values() if i["id"]!=other["id"] or i["quantity"]>1]
                check("Replacement strictly milder and preserves all hard constraints",len(replacement)==1 and replacement[0]["spice_level"]<paneer["spice_level"] and all(i["veg_type"]=="veg" and "peanut" not in i["allergens"] for i in lines.values()) and a["cart"]["total"]<=600)
                check("Savory spice swap does not replace the main with dessert",replacement[0]["cuisine"]!="Desserts")
                stale=client.post("/api/order/place",headers=h,json={"confirmation_id":old_preview["confirmation_id"]})
                check("Relative swap invalidates original checkout confirmation",stale.status_code==409)
                # Force the stub to request add_to_cart during an explicit browsing turn.
                h=user("Bengaluru")
                a=chat(h,"Show me spicy food under 300")
                check("Explicit browse cannot mutate via model tool calls",not a["cart"]["items"] and not a["order"])
                h=user("Delhi",["dairy"])
                a=chat(h,"vegetarian dinner under 350 quota regression")
                check("429 is surfaced and never counted as successful model call",a["mode"]=="local_fallback" and a["metrics"]["usage"]["provider_errors"]==["http_429"] and a["metrics"]["usage"]["model_responses"]==0)
                check("Provider fallback respects restrictions and does not place",a["cart"]["total"]<=350 and not a["order"] and all("dairy" not in i["allergens"] for i in a["cart"]["items"]))
            except Exception:
                log.seek(0);print(log.read()[-5000:]);raise
            finally:
                proc.terminate()
                try:proc.wait(timeout=10)
                except subprocess.TimeoutExpired:proc.kill();proc.wait()
                stub.shutdown();stub.server_close()
    print(f"{len(passed)} synthetic-provider regression checks passed.")
    (ROOT/"agent-regression-report.json").write_text(json.dumps({"passed":len(passed),"checks":passed,"provider":"local synthetic stub; not Gemini"},indent=2))

if __name__=="__main__":main()
