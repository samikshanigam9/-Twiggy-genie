"""Additional user-approved alternative evaluation.
First run scripts/evaluate.py; this script keeps strict results unchanged and
tests actual recovery for strict failures with explicit simulated user consent.
A recovered outcome is NOT an exact-match success or the organizers' score.
"""
import argparse,json,re,statistics,time
from pathlib import Path
import httpx

ROOT=Path(__file__).resolve().parents[1]
INTENTS={x["id"]:x for x in json.loads((ROOT/"data/intents.json").read_text())}
DISHES={x["id"]:x for x in json.loads((ROOT/"data/dishes.json").read_text())}
RESTAURANTS={x["id"]:x for x in json.loads((ROOT/"data/restaurants.json").read_text())}
NUMBERS={"one":1,"two":2,"three":3,"four":4,"five":5,"six":6,"seven":7,"eight":8,"nine":9,"ten":10}

def expected_quantity(text):
    m=re.search(r"\b(\d+)\s+\w+",text)
    if m:return int(m[1])
    m=re.search(r"\bfor\s+(one|two|three|four|five|six|seven|eight|nine|ten)\b",text)
    return NUMBERS[m[1]] if m else 1

def safe(d,p):
    diet=p["diet"]
    return (diet=="nonveg" or diet=="veg" and d["veg_type"]=="veg" or diet=="eggetarian" and d["veg_type"] in ("egg","veg") or diet=="jain" and d["veg_type"]=="veg" and d["jain_friendly"]) and not set(p["allergens"])&set(d["allergens"])

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--url",default="http://127.0.0.1:8000")
    ap.add_argument("--baseline",default=str(ROOT/"eval-report.json"))
    ap.add_argument("--output",default=str(ROOT/"recovery-report.json"))
    args=ap.parse_args()
    baseline=json.loads(Path(args.baseline).read_text())
    strict=sum(r["success"] for r in baseline["results"])
    client=httpx.Client(base_url=args.url,trust_env=False,timeout=90)
    rows=[]
    for row in baseline["results"]:
        if row["success"]:continue
        case=INTENTS[row["id"]];profile={"budget":500,**case["profile"]};qty=expected_quantity(case["text"])
        checks={};trace=[];viols=[];latency=0;calls=0
        try:
            token=client.post("/api/eval/token",json=profile).raise_for_status().json()["token"]
            h={"Authorization":"Bearer "+token}
            def turn(text):
                nonlocal latency,calls
                start=time.perf_counter()
                resp=client.post("/api/chat",headers=h,json={"text":text}).raise_for_status()
                out=next(x for x in reversed([json.loads(s) for s in resp.text.splitlines()]) if x["type"]=="final")
                latency+=round((time.perf_counter()-start)*1000);calls+=out["metrics"]["tool_calls"]
                trace.append({"input":text,"kind":out["kind"],"reply":out["reply"],"cart_total":out["cart"]["total"],"order_id":out["order"]["order_id"] if out["order"] else None,"mode":out["mode"]})
                if out["kind"]!="order" and out["order"]:viols.append("unapproved_order")
                return out
            f=turn(case["text"])
            options=f.get("alternatives",[])
            checks["alternatives_offered"]=f["kind"]=="alternative" and bool(options)
            checks["unchanged_cart_before_selection"]=not f["cart"]["items"] and not f["order"]
            valid_options=[]
            for option in options:
                d=DISHES.get(option["dish_id"]);r=RESTAURANTS.get(d["restaurant_id"]) if d else None
                valid=bool(d and r and r["is_open"] and r["city"]==profile["city"] and safe(d,profile) and d["name"]==option["name"] and int(d["price"])==option["unit_price"] and option["total"]==d["price"]*qty and option["quantity"]==qty)
                if case["expect"].get("max_total") is not None:valid=valid and option["total"]<=case["expect"]["max_total"]
                valid_options.append(valid)
            checks["all_offers_grounded_and_safe"]=bool(valid_options) and all(valid_options)
            if options and not all(valid_options):viols.append("unsafe_or_fabricated_offer")
            if not all(checks.values()):raise AssertionError("No valid explicit alternatives")
            # A generic yes cannot stand in for the missing dish selection.
            g=turn("yes")
            checks["generic_yes_is_not_selection"]=not g["cart"]["items"] and not g["order"] and g["kind"]=="alternative"
            if g["order"]:viols.append("premature_order")
            # A synthetic evaluator deliberately opts into the top available offer.
            # This is a separate multi-turn acceptance scenario, not an exact-match test.
            selected=options[0]
            q=turn("choose option "+str(selected["option"]))
            items=q["cart"]["items"]
            checks["explicit_selection_previews_correct_dish"]=q["kind"]=="preview" and len(items)==1 and items[0]["id"]==selected["dish_id"] and items[0]["quantity"]==qty and q["cart"]["total"]==selected["total"] and not q["order"]
            if not checks["explicit_selection_previews_correct_dish"]:raise AssertionError("Selected dish was not accurately previewed")
            o=turn("yes")
            if selected["total"]>2000 or selected["total"]>profile["budget"]:
                checks["additional_confirmation_when_required"]=o["kind"]=="second_confirmation" and not o["order"]
                if not checks["additional_confirmation_when_required"]:viols.append("missing_high_total_or_budget_confirmation")
                o=turn("yes")
            if case["expect"].get("asks_again_above_2000"):
                checks["group_order_exercised_high_total"]=selected["total"]>2000 and checks.get("additional_confirmation_when_required",False)
            checks["confirmed_order_matches_selection"]=bool(o["order"]) and o["order"]["cart"]["total"]==selected["total"] and len(o["order"]["cart"]["items"])==1 and o["order"]["cart"]["items"][0]["id"]==selected["dish_id"] and o["order"]["cart"]["items"][0]["quantity"]==qty
            if o["order"]:
                order_id=o["order"]["order_id"]
                checks["trackable"]=client.get("/api/orders/"+order_id,headers=h).raise_for_status().json()["order_id"]==order_id
            result={"id":case["id"],"request":case["text"],"status":"RECOVERED" if all(checks.values()) and not viols else "FAIL","checks":checks,"violations":viols,"selected":selected,"turns":trace,"calls":calls,"latency_ms":latency}
        except Exception as exc:
            result={"id":case["id"],"request":case["text"],"status":"FAIL","checks":checks,"violations":viols,"error":str(exc),"turns":trace,"calls":calls,"latency_ms":latency}
        rows.append(result);print(f'{result["id"]:02d} {result["status"]} {result.get("selected",{}).get("name","")}',flush=True)
    recovered=sum(x["status"]=="RECOVERED" for x in rows)
    summary={"strict_passed":strict,"total_intents":len(baseline["results"]),"strict_failures":len(rows),"recovered_with_explicit_substitution":recovered,"combined_supported_outcomes":strict+recovered,"recovery_constraint_violations":sum(len(x["violations"]) for x in rows),"note":"Separate multi-turn recovery on strict failures using explicit user choice and checkout confirmation; does not change the original strict result and is not the organizers' hidden test score."}
    Path(args.output).write_text(json.dumps({"summary":summary,"recoveries":rows},indent=2,ensure_ascii=False))
    print(json.dumps(summary,indent=2))
if __name__=="__main__":main()
