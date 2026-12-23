"""FastAPI REST, official MCP transport and live Genie chat."""
import asyncio,json,os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated,Literal
from fastapi import FastAPI,Header,HTTPException,Depends,Request
from fastapi.responses import FileResponse,StreamingResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel,Field
from . import store
from .mcp_server import mcp
from .agent import run_turn

mcp_app=mcp.streamable_http_app()
@asynccontextmanager
async def lifespan(app):
    store.init()
    async with mcp.session_manager.run():
        yield
app=FastAPI(title="Twiggy Genie Commerce",version="1.0",lifespan=lifespan)
@app.exception_handler(store.CommerceError)
async def business_error(request,exc):return JSONResponse(status_code=409,content={"detail":str(exc)})
def authenticated(authorization:Annotated[str|None,Header()]=None):
    if not authorization or not authorization.startswith("Bearer "):raise HTTPException(401,"Bearer token required")
    token=authorization[7:]
    user=store.user_from_token(token)
    if not user:raise HTTPException(401,"Invalid or expired token")
    return user["id"],token
Auth=Annotated[tuple[str,str],Depends(authenticated)]
class Credentials(BaseModel):
    email:str
    password:str=Field(max_length=128)
class CartEdit(BaseModel):
    dish_id:str=""
    quantity:int=Field(default=1,ge=0,le=50)
    operation:Literal["add","set","remove","replace","clear","swap"]="add"
    replace_dish_id:str|None=None
    max_total:int|None=Field(default=None,ge=1)
    max_eta:int|None=Field(default=None,ge=1)
    exclude_allergens:list[str]|None=None
    diet:store.Diet|None=None
class Place(BaseModel):
    confirmation_id:str
    confirm_high_total:bool=False
    confirm_budget_override:bool=False
class ChatInput(BaseModel):
    text:str=Field(min_length=1,max_length=2000)
@app.get("/health")
def health():return {"ok":True,"restaurants":len(store.RESTAURANTS),"dishes":len(store.DISHES),"agent_mode":"llm" if os.getenv("LLM_API_KEY") else "local_intent"}
@app.post("/api/eval/token")
def eval_token(profile:store.Profile):return {"token":store.create_user(profile)["token"]}
@app.post("/api/auth/signup",status_code=201)
def signup(data:store.Signup):
    if "@" not in data.email:raise HTTPException(422,"Enter a valid email")
    return store.create_user(store.Profile.model_validate(data.model_dump()),data.name,data.email,data.password)
@app.post("/api/auth/login")
def login(data:Credentials):return store.login(data.email,data.password)
@app.get("/api/profile")
def get_profile(auth:Auth):return store.get_user(auth[0])
@app.put("/api/profile")
def profile(data:store.Profile,auth:Auth):return store.update_profile(auth[0],data)
@app.get("/api/restaurants")
def restaurants(auth:Auth,query:str|None=None,cuisine:str|None=None,max_price:int|None=None,min_rating:float|None=None,max_eta:int|None=None,veg:bool|None=None,diet:store.Diet|None=None,limit:int=12):
    return {"dishes":store.search(auth[0],query,cuisine,max_price,min_rating,max_eta,veg=veg,diet=diet,limit=limit)}
@app.get("/api/restaurants/{restaurant_id}/menu")
def menu(restaurant_id:str,auth:Auth):return store.menu(auth[0],restaurant_id)
@app.get("/api/cart")
def cart(auth:Auth):return store.view_cart(auth[0])
@app.post("/api/cart")
def edit(data:CartEdit,auth:Auth):
    result=store.add(auth[0],**data.model_dump())
    state=store.chat_state(auth[0])
    state.pop("pending",None)
    if data.operation=="clear":state["constraints"]={}
    store.save_state(auth[0],state)
    return result
@app.post("/api/order/preview")
def preview(auth:Auth):return store.preview(auth[0])
@app.post("/api/order/place")
def place(data:Place,auth:Auth):return store.place(auth[0],**data.model_dump())
@app.get("/api/orders")
def orders(auth:Auth):return store.orders(auth[0])
@app.get("/api/orders/{order_id}")
def track(order_id:str,auth:Auth):return store.track(auth[0],order_id)
@app.post("/api/orders/{order_id}/cancel")
def cancel(order_id:str,auth:Auth):return store.cancel(auth[0],order_id)
@app.get("/api/orders/{order_id}/events")
async def tracking(order_id:str,auth:Auth,request:Request):
    store.track(auth[0],order_id)
    async def events():
        old=None
        while not await request.is_disconnected():
            data=store.track(auth[0],order_id)
            if data["status"]!=old:
                yield "data: "+json.dumps(data)+"\n\n";old=data["status"]
            if old in ("DELIVERED","CANCELLED"):break
            await asyncio.sleep(2)
    return StreamingResponse(events(),media_type="text/event-stream",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
LOCKS={}
@app.post("/api/chat")
async def chat(data:ChatInput,auth:Auth,request:Request):
    uid,token=auth
    queue=asyncio.Queue()
    async def emit(event):await queue.put(event)
    async def work():
        try:
            async with LOCKS.setdefault(uid,asyncio.Lock()):
                await run_turn(token,uid,data.text,emit)
        except Exception as exc:
            # Avoid leaking credentials or exception internals.
            print("Chat error:",type(exc).__name__,flush=True)
            await emit({"type":"error","message":"Genie could not connect to the ordering service. Please retry."})
        finally:await queue.put(None)
    async def stream():
        task=asyncio.create_task(work())
        try:
            while True:
                event=await queue.get()
                if event is None:break
                yield json.dumps(event,ensure_ascii=False)+"\n"
        finally:
            if not task.done():task.cancel()
    return StreamingResponse(stream(),media_type="application/x-ndjson",headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})
STATIC=Path(__file__).resolve().parents[1]/"static"
@app.get("/",include_in_schema=False)
def index():return FileResponse(STATIC/"index.html")
app.mount("/static",StaticFiles(directory=STATIC),name="static")
# Mount last so FastAPI REST and frontend routes take precedence; SDK owns /mcp.
app.mount("/",mcp_app)
