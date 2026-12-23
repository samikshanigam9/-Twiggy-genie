"""Persistent demo commerce store. All mutations are transaction protected."""
import os, json, sqlite3, secrets, hashlib, time, threading, math, re
from pathlib import Path
from contextlib import contextmanager
from typing import Literal
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.getenv("TWIGGY_DB", str(ROOT / "runtime" / "twiggy.sqlite3")))
DATA = ROOT / "data"
RESTAURANTS = {r["id"]:r for r in json.loads((DATA/"restaurants.json").read_text())}
DISHES = {d["id"]:d for d in json.loads((DATA/"dishes.json").read_text())}
CITIES = {"Bengaluru":(12.9716,77.5946),"Mumbai":(19.0760,72.8777),"Delhi":(28.6139,77.2090),"Hyderabad":(17.3850,78.4867),"Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}
ALLERGENS = {"peanut","tree_nut","dairy","gluten","soy","egg","shellfish"}
Diet = Literal["veg","jain","eggetarian","nonveg"]
LOCK = threading.RLock()

class CommerceError(Exception): pass

def canon_allergen(value: str) -> str:
    v = value.lower().strip().replace("-", "_").replace(" ", "_")
    aliases = {"peanuts":"peanut","nuts":"tree_nut","tree_nuts":"tree_nut","milk":"dairy","lactose":"dairy","eggs":"egg","prawns":"shellfish","shrimp":"shellfish","wheat":"gluten","soya":"soy"}
    return aliases.get(v,v)

class Profile(BaseModel):
    diet: Diet = "veg"
    allergens: list[str] = Field(default_factory=list,max_length=15)
    city: str = "Bengaluru"
    address: str = Field(default="",max_length=250)
    budget: int = Field(default=500,ge=1,le=100000)
    lat: float|None = Field(default=None,ge=-90,le=90)
    lng: float|None = Field(default=None,ge=-180,le=180)
    @field_validator("city")
    @classmethod
    def supported_city(cls,v):
        for city in CITIES:
            if city.lower()==v.strip().lower(): return city
        raise ValueError("Select one of the six dataset cities")
    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls,v):
        result = sorted(set(canon_allergen(a) for a in v))
        if any(a not in ALLERGENS for a in result):
            raise ValueError("Unknown allergen: supported categories are "+", ".join(sorted(ALLERGENS)))
        return result

class Signup(Profile):
    name: str = Field(min_length=1,max_length=80)
    email: str = Field(min_length=3,max_length=200)
    password: str = Field(min_length=8,max_length=128)

@contextmanager
def db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with LOCK:
        c = sqlite3.connect(DB,timeout=15)
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally: c.close()

def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,name TEXT NOT NULL,email TEXT UNIQUE,password_hash TEXT,profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS tokens(token_hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS carts(user_id TEXT PRIMARY KEY REFERENCES users(id),items TEXT NOT NULL,revision INTEGER NOT NULL DEFAULT 0,hard_cap INTEGER, max_eta INTEGER, extra_allergens TEXT NOT NULL DEFAULT '[]', extra_diet TEXT);
        CREATE TABLE IF NOT EXISTS confirmations(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),revision INTEGER NOT NULL,expires REAL NOT NULL,used INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS orders(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),snapshot TEXT NOT NULL,created REAL NOT NULL,cancelled INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS chat(user_id TEXT PRIMARY KEY REFERENCES users(id),state TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS orders_user ON orders(user_id,created);
        CREATE INDEX IF NOT EXISTS tokens_exp ON tokens(expires);
        """)

def hash_token(t): return hashlib.sha256(t.encode()).hexdigest()
def password_hash(password,salt=None):
    salt = salt or secrets.token_hex(16)
    return salt+":"+hashlib.pbkdf2_hmac("sha256",password.encode(),bytes.fromhex(salt),600000).hex()
def issue(c,uid):
    token = secrets.token_urlsafe(32)
    c.execute("INSERT INTO tokens VALUES(?,?,?)",(hash_token(token),uid,time.time()+7*86400))
    return token
def create_user(profile:Profile,name="Demo diner",email=None,password=None):
    uid=secrets.token_hex(16)
    with db() as c:
        try:
            c.execute("INSERT INTO users VALUES(?,?,?,?,?)",(uid,name,email.lower().strip() if email else None,password_hash(password) if password else None,profile.model_dump_json()))
        except sqlite3.IntegrityError: raise CommerceError("Email already registered")
        c.execute("INSERT INTO carts(user_id,items) VALUES(?,?)",(uid,"{}"))
        token=issue(c,uid)
    return {"token":token,"user_id":uid,"name":name,"profile":profile.model_dump()}
def login(email,password):
    with db() as c:
        row=c.execute("SELECT * FROM users WHERE email=?",(email.lower().strip(),)).fetchone()
        stored=row["password_hash"] if row else password_hash("invalid-password")
        check=password_hash(password,stored.split(":")[0])
        if not row or not secrets.compare_digest(stored,check): raise CommerceError("Invalid email or password")
        return {"token":issue(c,row["id"]),"user_id":row["id"],"name":row["name"],"profile":json.loads(row["profile"])}
def user_from_token(token):
    with db() as c:
        r=c.execute("SELECT users.* FROM users JOIN tokens ON users.id=tokens.user_id WHERE token_hash=? AND expires>?",(hash_token(token),time.time())).fetchone()
        return dict(r) if r else None
def get_user(uid):
    with db() as c:
        r=c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
        if not r: raise CommerceError("Unknown user")
        return {"id":uid,"name":r["name"],"profile":json.loads(r["profile"])}
def update_profile(uid,profile):
    with db() as c:
        c.execute("UPDATE users SET profile=? WHERE id=?",(profile.model_dump_json(),uid))
        # A changed address/diet invalidates cart and all previews; no unsafe stale state.
        c.execute("UPDATE carts SET items='{}',revision=revision+1,hard_cap=NULL,max_eta=NULL,extra_allergens='[]',extra_diet=NULL WHERE user_id=?",(uid,))
        c.execute("DELETE FROM chat WHERE user_id=?",(uid,))
    return get_user(uid)
def profile_for(c,uid):
    row=c.execute("SELECT profile FROM users WHERE id=?",(uid,)).fetchone()
    if not row: raise CommerceError("Unknown user")
    return Profile.model_validate_json(row[0])
def distance_km(a,b):
    la,lo=map(math.radians,a); lb,ob=map(math.radians,b)
    h=math.sin((lb-la)/2)**2+math.cos(la)*math.cos(lb)*math.sin((ob-lo)/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(h)))
def eta(d,r,p):
    home=(p.lat,p.lng) if p.lat is not None and p.lng is not None else CITIES[p.city]
    # Dataset has no routing network; estimate road distance as 1.2x straight-line at 25 km/h.
    travel=max(4,math.ceil(distance_km(home,(r["lat"],r["lng"]))*1.2/25*60))
    return d["prep_minutes"]+travel

def diet_ok(d,diet):
    return diet=="nonveg" or (diet=="eggetarian" and d["veg_type"] in ("veg","egg")) or (diet=="veg" and d["veg_type"]=="veg") or (diet=="jain" and d["veg_type"]=="veg" and d["jain_friendly"])
def safety(d,p,extra_allergens=(),extra_diet=None):
    if not diet_ok(d,p.diet) or (extra_diet and not diet_ok(d,extra_diet)): return "Diet restriction"
    blocked=set(p.allergens)|{canon_allergen(a) for a in extra_allergens}
    intersection=blocked.intersection(d["allergens"])
    # Conservative name-based protection for obvious allergens, in addition to the dataset labels.
    name=d["name"].lower()
    implied=set()
    for allergen,words in {"shellfish":["prawn","crab","shrimp"],"egg":["egg"],"peanut":["peanut"],"dairy":["paneer","rasmalai","butter","custard"]}.items():
        if any(re.search(r"\b"+w+r"\b",name) for w in words): implied.add(allergen)
    intersection|=blocked.intersection(implied)
    if intersection: return "Allergen restriction: "+", ".join(sorted(intersection))
    return None
def restaurant_view(r):
    # Never pass arbitrary restaurant descriptions to the model or browser. Preserve raw dataset only for audits.
    return {k:v for k,v in r.items() if k!="description"} | {"description":f'{r["cuisine"]} dishes in {r["city"]}.'}
def dish_view(d,p):
    r=RESTAURANTS[d["restaurant_id"]]
    return dict(d,restaurant_name=r["name"],cuisine=r["cuisine"],delivery_eta=eta(d,r,p))
def query_matches(q,d,r):
    if not q: return True
    words=re.findall(r"[a-z0-9]+",q.lower())
    txt=(d["name"]+" "+r["name"]+" "+r["cuisine"]).lower()
    return all(w in txt for w in words)
def search(uid,query=None,cuisine=None,max_price=None,min_rating=None,max_eta=None,min_spice=None,max_spice=None,veg=None,diet=None,allergens=None,restaurant_id=None,limit=12,sort="recommended"):
    p=Profile.model_validate(get_user(uid)["profile"]); matches=[]
    for d in DISHES.values():
        r=RESTAURANTS[d["restaurant_id"]]
        if r["city"]!=p.city or not r["is_open"]:continue
        if restaurant_id and r["id"]!=restaurant_id:continue
        if cuisine and cuisine.lower() not in r["cuisine"].lower():continue
        if veg is True and d["veg_type"]!="veg":continue
        if veg is False and d["veg_type"]=="veg":continue
        if query and not query_matches(query,d,r):continue
        if safety(d,p,allergens or [],diet):continue
        if max_price is not None and d["price"]>max_price:continue
        if min_rating is not None and r["rating"]<min_rating:continue
        if min_spice is not None and d["spice_level"]<min_spice:continue
        if max_spice is not None and d["spice_level"]>max_spice:continue
        v=dish_view(d,p)
        if max_eta is not None and v["delivery_eta"]>max_eta:continue
        matches.append(v)
    keys={"price":lambda d:(d["price"],-d["rating"]), "eta":lambda d:(d["delivery_eta"],-d["rating"]), "rating":lambda d:(-d["rating"],d["price"]), "recommended":lambda d:(-d["rating"],d["delivery_eta"],d["price"])}
    matches.sort(key=keys.get(sort,keys["recommended"]))
    return matches[:max(1,min(limit,100))]
def menu(uid,rid):
    p=Profile.model_validate(get_user(uid)["profile"])
    r=RESTAURANTS.get(rid)
    if not r or r["city"]!=p.city:raise CommerceError("Restaurant not found in your city")
    return {"restaurant":restaurant_view(r),"dishes":[dish_view(d,p)|{"eligible":not bool(safety(d,p)) and r["is_open"],"blocked_reason": safety(d,p) or (None if r["is_open"] else "Restaurant closed")} for d in DISHES.values() if d["restaurant_id"]==rid]}
def load_cart(c,uid):return c.execute("SELECT * FROM carts WHERE user_id=?",(uid,)).fetchone()
def cart_snapshot(c,uid):
    p=profile_for(c,uid); row=load_cart(c,uid); items=json.loads(row["items"])
    detailed=[dish_view(DISHES[did],p)|{"quantity":qty,"subtotal":DISHES[did]["price"]*qty} for did,qty in items.items()]
    total=sum(i["subtotal"] for i in detailed)
    return {"items":detailed,"total":total,"currency":"INR","revision":row["revision"],"default_budget":p.budget,"hard_cap":row["hard_cap"],"max_eta":row["max_eta"],"above_budget":total>p.budget,"high_total":total>2000,"delivery_eta":max((i["delivery_eta"] for i in detailed),default=0)}
def view_cart(uid):
    with db() as c:return cart_snapshot(c,uid)
def validate_items(c,uid,items,cap,max_eta,extra_allergens,extra_diet):
    p=profile_for(c,uid);total=0
    for did,qty in items.items():
        d=DISHES.get(did);r=RESTAURANTS[d["restaurant_id"]] if d else None
        if not d or not r or r["city"]!=p.city:raise CommerceError("Dish not available in your city")
        if not r["is_open"]:raise CommerceError("Restaurant closed")
        if reason:=safety(d,p,extra_allergens,extra_diet):raise CommerceError(reason)
        if max_eta is not None and eta(d,r,p)>max_eta:raise CommerceError("Delivery time exceeds requested limit")
        total+=d["price"]*qty
    if cap is not None and total>cap:raise CommerceError(f"Cart exceeds your explicit ₹{cap} limit")
def add(uid,dish_id,quantity=1,operation="add",max_total=None,max_eta=None,exclude_allergens=None,diet=None,replace_dish_id=None):
    with db() as c:
        row=load_cart(c,uid);items=json.loads(row["items"])
        if operation=="clear":
            c.execute("UPDATE carts SET items='{}',revision=revision+1,hard_cap=NULL,max_eta=NULL,extra_allergens='[]',extra_diet=NULL WHERE user_id=?",(uid,))
            return cart_snapshot(c,uid)
        if dish_id not in DISHES:raise CommerceError("Unknown dish ID")
        if operation=="remove":items.pop(dish_id,None)
        elif operation=="set":
            if quantity==0:items.pop(dish_id,None)
            else:items[dish_id]=quantity
        elif operation=="replace":items={dish_id:quantity}
        elif operation=="swap":
            # Preserve all other lines and the old serving count; validate the
            # resulting whole cart before its single transactional write.
            if not replace_dish_id or replace_dish_id not in items or replace_dish_id==dish_id:
                raise CommerceError("Choose a different replacement for an existing cart item")
            existing_qty=items.pop(replace_dish_id)
            items[dish_id]=items.get(dish_id,0)+existing_qty
        else:items[dish_id]=items.get(dish_id,0)+quantity
        if any(q<1 or q>50 for q in items.values()):raise CommerceError("Quantity must be between 1 and 50 per dish")
        # Explicit constraints remain attached to all future mutations until the cart is cleared.
        cap=min(v for v in (row["hard_cap"],max_total) if v is not None) if any(v is not None for v in (row["hard_cap"],max_total)) else None
        deadline=min(v for v in (row["max_eta"],max_eta) if v is not None) if any(v is not None for v in (row["max_eta"],max_eta)) else None
        allergens=sorted(set(json.loads(row["extra_allergens"]))|{canon_allergen(a) for a in (exclude_allergens or [])})
        old_diet=row["extra_diet"]
        extra_diet=min([d for d in (old_diet,diet) if d],key=["jain","veg","eggetarian","nonveg"].index,default=None)
        validate_items(c,uid,items,cap,deadline,allergens,extra_diet)
        c.execute("UPDATE carts SET items=?,revision=revision+1,hard_cap=?,max_eta=?,extra_allergens=?,extra_diet=? WHERE user_id=?",(json.dumps(items),cap,deadline,json.dumps(allergens),extra_diet,uid))
        return cart_snapshot(c,uid)
def preview(uid):
    with db() as c:
        s=cart_snapshot(c,uid);row=load_cart(c,uid)
        if not s["items"]:raise CommerceError("Cart is empty")
        validate_items(c,uid,json.loads(row["items"]),row["hard_cap"],row["max_eta"],json.loads(row["extra_allergens"]),row["extra_diet"])
        key=secrets.token_urlsafe(24); expires=time.time()+300
        c.execute("UPDATE confirmations SET used=1 WHERE user_id=? AND used=0",(uid,))
        c.execute("INSERT INTO confirmations VALUES(?,?,?,?,0)",(key,uid,s["revision"],expires))
        return {"confirmation_id":key,"expires_at":expires,"cart":s,"requires_budget_override":s["above_budget"],"requires_high_total_confirmation":s["high_total"],"message":"Show this exact cart and request explicit approval. If above ₹2,000 ask again separately."}
def place(uid,confirmation_id,confirm_high_total=False,confirm_budget_override=False):
    with db() as c:
        row=c.execute("SELECT * FROM confirmations WHERE id=? AND user_id=?",(confirmation_id,uid)).fetchone()
        cart=cart_snapshot(c,uid); cr=load_cart(c,uid)
        if not row or row["used"] or row["expires"]<=time.time() or row["revision"]!=cart["revision"]:raise CommerceError("Invalid, expired, used or stale confirmation ID; preview again")
        if not cart["items"]:raise CommerceError("Cart is empty")
        validate_items(c,uid,json.loads(cr["items"]),cr["hard_cap"],cr["max_eta"],json.loads(cr["extra_allergens"]),cr["extra_diet"])
        if cart["high_total"] and not confirm_high_total:raise CommerceError("Amount above ₹2,000 requires another explicit confirmation")
        if cart["above_budget"] and not confirm_budget_override:raise CommerceError("Total exceeds your default budget; explicit override required")
        oid="TG-"+secrets.token_hex(5).upper(); now=time.time()
        p=profile_for(c,uid)
        snapshot=cart|{"city":p.city,"address":p.address}
        c.execute("UPDATE confirmations SET used=1 WHERE id=?",(confirmation_id,))
        c.execute("INSERT INTO orders VALUES(?,?,?,?,0)",(oid,uid,json.dumps(snapshot),now))
        c.execute("UPDATE carts SET items='{}',revision=revision+1,hard_cap=NULL,max_eta=NULL,extra_allergens='[]',extra_diet=NULL WHERE user_id=?",(uid,))
        return order_view(oid,snapshot,now,False)
STATES=["PLACED","ACCEPTED","PREPARING","OUT_FOR_DELIVERY","DELIVERED"]
def order_view(oid,snapshot,created,cancelled):
    step=int(os.getenv("ORDER_STEP_SECONDS","25"))
    state="CANCELLED" if cancelled else STATES[min(4,int(max(0,time.time()-created)/max(1,step)))]
    return {"order_id":oid,"status":state,"created_at":created,"cart":snapshot,"timeline":STATES,"simulated":True}
def track(uid,oid):
    with db() as c:
        r=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,uid)).fetchone()
        if not r:raise CommerceError("Order not found")
        return order_view(r["id"],json.loads(r["snapshot"]),r["created"],r["cancelled"])
def orders(uid):
    with db() as c:return [order_view(r["id"],json.loads(r["snapshot"]),r["created"],r["cancelled"]) for r in c.execute("SELECT * FROM orders WHERE user_id=? ORDER BY created DESC LIMIT 30",(uid,))]
def cancel(uid,oid):
    with db() as c:
        r=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(oid,uid)).fetchone()
        if not r:raise CommerceError("Order not found")
        o=order_view(oid,json.loads(r["snapshot"]),r["created"],r["cancelled"])
        if o["status"] in ("OUT_FOR_DELIVERY","DELIVERED"):raise CommerceError("Order can no longer be cancelled")
        c.execute("UPDATE orders SET cancelled=1 WHERE id=? AND user_id=?",(oid,uid))
        return order_view(oid,json.loads(r["snapshot"]),r["created"],True)
def chat_state(uid):
    with db() as c:
        row=c.execute("SELECT state FROM chat WHERE user_id=?",(uid,)).fetchone()
        return json.loads(row[0]) if row else {}
def save_state(uid,state):
    with db() as c:c.execute("INSERT INTO chat VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET state=excluded.state",(uid,json.dumps(state)))
