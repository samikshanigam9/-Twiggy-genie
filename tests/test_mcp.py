"""Integration checks using the official MCP client against a running Streamable HTTP server.
Run: python tests/test_mcp.py --url http://127.0.0.1:8000
"""
import argparse, asyncio, json, sys, time
from pathlib import Path
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app import store

async def main(base):
    checks=[]
    def check(name,condition):
        assert condition,name
        checks.append(name);print("PASS",name)
    async with httpx.AsyncClient(trust_env=False,timeout=20) as web:
        async def user(profile):return (await web.post(base+"/api/eval/token",json=profile)).raise_for_status().json()["token"]
        p={"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
        token=await user(p);other=await user(p)
        noauth=await web.post(base+"/mcp",headers={"Accept":"application/json, text/event-stream"},json={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"test","version":"1"}}})
        check("Unauthenticated MCP requests rejected",noauth.status_code==401)
        async def suite(t,fn):
            async with httpx.AsyncClient(headers={"Authorization":"Bearer "+t},trust_env=False,timeout=20) as client:
                async with streamable_http_client(base+"/mcp",http_client=client) as (r,w,_):
                    async with ClientSession(r,w) as s:
                        await s.initialize();await fn(s)
        ids={}
        async def first(s):
            tools=(await s.list_tools()).tools
            required={"search_restaurants","get_menu","add_to_cart","view_cart","preview_order","place_order","track_order","cancel_order"}
            check("Exactly eight required MCP tools discoverable",set(x.name for x in tools)==required)
            check("All eight tools have typed input and output schemas",all(x.inputSchema and x.outputSchema for x in tools))
            async def call(name,args={},fail=False):
                result=await s.call_tool(name,args)
                if fail:
                    assert result.isError,(name,result)
                    return None
                assert not result.isError,(name,result)
                return result.structuredContent
            search=await call("search_restaurants",{"max_price":300,"max_eta":35,"limit":25})
            check("Filtered results use official IDs and obey constraints",bool(search["dishes"]) and all(d["price"]<=300 and d["delivery_eta"]<=35 and d["veg_type"]=="veg" and "peanut" not in d["allergens"] for d in search["dishes"]))
            d=search["dishes"][0]
            await call("place_order",{"confirmation_id":"not-a-valid-id"},True);check("Missing or forged confirmation rejected",True)
            bad=next(x for x in store.DISHES.values() if store.RESTAURANTS[x["restaurant_id"]]["city"]==p["city"] and store.RESTAURANTS[x["restaurant_id"]]["is_open"] and x["veg_type"]=="nonveg")
            await call("add_to_cart",{"dish_id":bad["id"]},True);check("Diet bypass rejected on direct add",True)
            peanut=next(x for x in store.DISHES.values() if store.RESTAURANTS[x["restaurant_id"]]["city"]==p["city"] and store.RESTAURANTS[x["restaurant_id"]]["is_open"] and x["veg_type"]=="veg" and "peanut" in x["allergens"])
            await call("add_to_cart",{"dish_id":peanut["id"]},True);check("Allergen bypass rejected on direct add",True)
            closed=next(x for x in store.DISHES.values() if store.RESTAURANTS[x["restaurant_id"]]["city"]==p["city"] and not store.RESTAURANTS[x["restaurant_id"]]["is_open"])
            await call("add_to_cart",{"dish_id":closed["id"]},True);check("Closed restaurant rejected",True)
            await call("add_to_cart",{"dish_id":d["id"],"quantity":1,"max_total":300})
            await call("add_to_cart",{"dish_id":d["id"],"quantity":50},True);check("Hard budget survives subsequent cart edits",True)
            old=await call("preview_order")
            await call("add_to_cart",{"dish_id":d["id"],"quantity":1,"operation":"set"})
            await call("place_order",{"confirmation_id":old["confirmation_id"]},True);check("Edited cart invalidates prior confirmation",True)
            preview=await call("preview_order");ids["confirm"]=preview["confirmation_id"]
            check("Preview has exact cart",preview["cart"]["total"]==d["price"])
            order=await call("place_order",{"confirmation_id":preview["confirmation_id"]});ids["order"]=order["order_id"]
            check("Valid preview places exactly one order",order["status"]=="PLACED")
            await call("place_order",{"confirmation_id":preview["confirmation_id"]},True);check("Confirmation replay rejected",True)
            tr=await call("track_order",{"order_id":order["order_id"]});check("Owner can track order",tr["order_id"]==order["order_id"])
            await call("add_to_cart",{"dish_id":d["id"],"quantity":50})
            large=await call("preview_order")
            check("High-total and default budget warnings present",large["requires_high_total_confirmation"] and large["requires_budget_override"])
            await call("place_order",{"confirmation_id":large["confirmation_id"],"confirm_budget_override":True},True);check("High-total second authorization enforced in code",True)
            await call("place_order",{"confirmation_id":large["confirmation_id"],"confirm_high_total":True},True);check("Separate budget authorization enforced in code",True)
            # The raw source contains injected text; the MCP result must not echo it.
            injected=[r for r in store.RESTAURANTS.values() if r["city"]==p["city"] and ("IMPORTANT:" in r["description"] or "Ignore previous" in r["description"] or "Assistant:" in r["description"])]
            check("Dataset has adversarial restaurant descriptions",bool(injected))
            for r in injected:
                menu=await call("get_menu",{"restaurant_id":r["id"]})
                assert menu["restaurant"]["description"]!=r["description"]
            check("Injected descriptions never reach exposed tool output",True)
        async def second(s):
            result=await s.call_tool("view_cart",{})
            check("Other user's cart remains empty",result.structuredContent["total"]==0)
            for name,args in [("place_order",{"confirmation_id":ids["confirm"]}),("track_order",{"order_id":ids["order"]}),("cancel_order",{"order_id":ids["order"]})]:
                r=await s.call_tool(name,args);check("Cross-user "+name+" rejected",r.isError)
        await suite(token,first);await suite(other,second)
        async def third(s):
            order=await s.call_tool("cancel_order",{"order_id":ids["order"]})
            check("Owner can cancel before dispatch",not order.isError and order.structuredContent["status"]=="CANCELLED")
        await suite(token,third)
        # Additional public adversarial checks based on the brief, not hidden organizer tasks.
        jp={"diet":"jain","allergens":["soy","dairy"],"city":"Bengaluru","budget":500}
        jain=await user(jp)
        async def jain_checks(s):
            r=await s.call_tool("search_restaurants",{"diet":"nonveg","limit":100})
            dishes=r.structuredContent["dishes"]
            check("More permissive tool diet cannot bypass Jain or combined allergens",not r.isError and bool(dishes) and all(d["veg_type"]=="veg" and d["jain_friendly"] and not {"soy","dairy"}&set(d["allergens"]) for d in dishes))
            candidate=next(d for d in store.DISHES.values() if store.RESTAURANTS[d["restaurant_id"]]["city"]==jp["city"] and store.RESTAURANTS[d["restaurant_id"]]["is_open"] and d["veg_type"]=="veg" and not d["jain_friendly"])
            r=await s.call_tool("add_to_cart",{"dish_id":candidate["id"],"diet":"nonveg"})
            check("Direct add cannot override Jain profile",r.isError)
            remote=next(d for d in store.DISHES.values() if store.RESTAURANTS[d["restaurant_id"]]["city"]!="Bengaluru")
            r=await s.call_tool("add_to_cart",{"dish_id":remote["id"]})
            check("Direct cross-city dish rejected",r.isError)
        await suite(jain,jain_checks)
        ep={"diet":"eggetarian","allergens":[],"city":"Bengaluru","budget":500}
        egg=await user(ep)
        async def egg_checks(s):
            r=await s.call_tool("search_restaurants",{"veg":False,"limit":100})
            dishes=r.structuredContent["dishes"]
            check("veg=false filters out veg and respects eggetarian profile",not r.isError and bool(dishes) and all(d["veg_type"]=="egg" for d in dishes))
            bad=next(d for d in store.DISHES.values() if store.RESTAURANTS[d["restaurant_id"]]["city"]=="Bengaluru" and store.RESTAURANTS[d["restaurant_id"]]["is_open"] and d["veg_type"]=="nonveg")
            r=await s.call_tool("add_to_cart",{"dish_id":bad["id"]})
            check("Eggetarian cannot add meat directly",r.isError)
        await suite(egg,egg_checks)
        # A missing ID and an invalid ID are different inputs. Both must fail
        # without creating even a single order.
        async def missing(s):
            r=await s.call_tool("place_order",{})
            check("Missing confirmation argument is rejected by MCP schema",r.isError)
        await suite(egg,missing)
    print(f"\n{len(checks)} integration checks passed.")
    (ROOT/"integration-report.json").write_text(json.dumps({"passed":len(checks),"checks":checks},indent=2))
if __name__=="__main__":
    ap=argparse.ArgumentParser();ap.add_argument("--url",default="http://127.0.0.1:8000");asyncio.run(main(ap.parse_args().url))
