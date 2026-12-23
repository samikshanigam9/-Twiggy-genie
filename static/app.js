"use strict";
const $=id=>document.getElementById(id);
const state={token:localStorage.getItem("twiggy_token")||"",profile:null,cart:null,loading:false,trace:true,speech:false,authMode:"login",tracking:null,lastOrder:null,traceGroup:null,demo:localStorage.getItem("twiggy_demo")!=="false"};
const money=n=>"₹"+Number(n||0).toLocaleString("en-IN");
const diets={veg:"Vegetarian",jain:"Jain",eggetarian:"Eggetarian",nonveg:"Non-vegetarian"};
const allergens=["peanut","tree_nut","dairy","gluten","soy","egg","shellfish"];
const pretty=s=>s.replaceAll("_"," ").replace(/\b\w/g,x=>x.toUpperCase());
function toast(msg){$("toast").textContent=msg;$("toast").classList.add("show");clearTimeout(toast.t);toast.t=setTimeout(()=>$("toast").classList.remove("show"),3200)}
async function api(path,options={}){
 const headers={"Content-Type":"application/json",...(state.token?{"Authorization":"Bearer "+state.token}:{}),...(options.headers||{})};
 const res=await fetch(path,{...options,headers});
 if(!res.ok){let message="Request failed";try{const d=await res.json();message=typeof d.detail==="string"?d.detail:"Please check the input";}catch{}throw new Error(message)}
 return await res.json();
}
function setToken(token,demo=true){state.token=token;state.demo=demo;localStorage.setItem("twiggy_token",token);localStorage.setItem("twiggy_demo",String(demo))}
function el(tag,cls,txt){const e=document.createElement(tag);if(cls)e.className=cls;if(txt!==undefined)e.textContent=txt;return e}
function food(cuisine){return {"South Indian":"🥞","North Indian":"🥘","Chinese":"🍜","Healthy":"🥗","Biryani":"🍚","Street Food":"🌯","Desserts":"🍮","Seafood":"🍤"}[cuisine]||"🍛"}
function styleFood(cuisine){return {"South Indian":"south","North Indian":"spicy","Chinese":"chinese","Healthy":"healthy","Biryani":"biryani","Street Food":"spicy","Desserts":"dessert","Seafood":"chinese"}[cuisine]||"biryani"}
function fmtText(target,text){const chunks=String(text).split(/(\*\*[^*]+\*\*)/g);for(const c of chunks){if(c.startsWith("**")&&c.endsWith("**"))target.append(el("strong","",c.slice(2,-2)));else target.append(document.createTextNode(c))}}
function scrollChat(){$("messages").scrollTop=$("messages").scrollHeight}
function message(role,text,kind,alternatives=[]){
 const m=el("div","message "+role);if(role==="assistant")m.append(el("span","mini-avatar","✳"));
 const bubble=el("div","bubble");fmtText(bubble,text);m.append(bubble);$("messages").append(m);
 if(kind==="alternative"&&alternatives.length){const actions=el("div","response-actions");for(const a of alternatives){const b=el("button","","Choose "+a.option+" · "+a.name+" · "+money(a.total));b.onclick=()=>send("choose option "+a.option);actions.append(b)}bubble.append(actions)}
 if(kind==="preview"||kind==="second_confirmation"){const actions=el("div","response-actions");for(const [label,prompt] of [[kind==="preview"?"Yes, confirm":"Yes, authorize amount","yes"],["Not yet","no"]]){const b=el("button","",label);b.onclick=()=>send(prompt);actions.append(b)}bubble.append(actions)}
 if(state.speech&&role==="assistant"&&"speechSynthesis" in window){const spoken=new SpeechSynthesisUtterance(String(text).replaceAll("**",""));spoken.lang="en-IN";window.speechSynthesis.cancel();window.speechSynthesis.speak(spoken)}
 scrollChat();
}
function trace(event){
 if(!state.traceGroup){state.traceGroup=el("div","trace-group");$("messages").append(state.traceGroup)}
 if(event.status==="running"){const line=el("div","trace-row");line.dataset.tool=event.name;line.append(el("i"),el("span","",event.name),el("span","","running…"));state.traceGroup.append(line)}
 else{const rows=[...state.traceGroup.querySelectorAll(".trace-row")].reverse();const row=rows.find(x=>x.dataset.tool===event.name&&!x.classList.contains("done")&&!x.classList.contains("blocked"));if(row){row.classList.add(event.status);row.lastChild.textContent=event.status==="blocked"?"Blocked":event.ms+" ms · "+(event.detail||"done")}}
 scrollChat();
}
function renderProfile(data){
 state.profile=data.profile;$("locationText").textContent=data.profile.city;$("profileName").textContent=state.demo?"Guest":data.name.split(" ")[0];document.querySelector(".avatar").textContent=(state.demo?"G":data.name[0]).toUpperCase();
 $("citySelect").value=data.profile.city;$("dietSelect").value=data.profile.diet;$("addressInput").value=data.profile.address;$("budgetInput").value=data.profile.budget;$("latInput").value=data.profile.lat??"";$("lngInput").value=data.profile.lng??"";
 $("accountStatus").textContent=state.demo?"Using a private demo account":"Signed in as "+data.name;
 $("allergyOptions").replaceChildren();
 for(const a of allergens){const label=el("label");const box=el("input");box.type="checkbox";box.value=a;box.checked=data.profile.allergens.includes(a);label.append(box,el("span","",pretty(a)));$("allergyOptions").append(label)}
 $("guardTags").replaceChildren(el("span","",diets[data.profile.diet]),el("span","",money(data.profile.budget)+" budget"));
 for(const a of data.profile.allergens)$("guardTags").append(el("span","","No "+pretty(a)));
 if(!data.profile.allergens.length)$("guardTags").append(el("span","","No allergens selected"));
 $("guardDetails").textContent="Your profile is checked on every cart change and again when ordering. Ingredient labels are from the synthetic dataset.";
}
function renderCart(cart){
 state.cart=cart;$("cartCount").textContent=cart.items.reduce((n,i)=>n+i.quantity,0);$("cartItems").replaceChildren();
 if(!cart.items.length){let e=el("div","empty-cart");e.append(el("div","","🛒"),el("strong","","Nothing in the cart yet"),el("p","","Tell Genie what you're in the mood for."));$("cartItems").append(e)}
 for(const item of cart.items){let row=el("div","cart-line");let img=el("div","food-symbol "+styleFood(item.cuisine),food(item.cuisine));let main=el("div","line-main");main.append(el("strong","",item.name),el("small","",item.restaurant_name));let controls=el("div","qty-controls");for(const q of [-1,1]){let b=el("button","",q===-1?"−":"+");b.disabled=state.loading;b.setAttribute("aria-label",q===-1?"Decrease "+item.name:"Increase "+item.name);b.onclick=()=>cartEdit({dish_id:item.id,quantity:Math.max(0,item.quantity+q),operation:"set"});if(q===1)controls.append(el("span","",item.quantity));controls.append(b)}main.append(controls);row.append(img,main,el("span","line-price",money(item.subtotal)));$("cartItems").append(row)}
 $("itemTotal").textContent=money(cart.total);$("cartTotal").textContent=money(cart.total);$("etaTotal").textContent=cart.delivery_eta?cart.delivery_eta+" min":"—";
 $("checkout").disabled=!cart.items.length||state.loading;$("clearCart").hidden=!cart.items.length;$("clearCart").disabled=state.loading;
 $("cartBudget").textContent=(cart.above_budget?"Above default budget: ":"Within default budget: ")+money(cart.default_budget)+(cart.hard_cap?" · Cap "+money(cart.hard_cap):"");
 $("cartBudget").classList.toggle("warning",cart.above_budget);
}
async function cartEdit(data){if(state.loading)return;try{renderCart(await api("/api/cart",{method:"POST",body:JSON.stringify(data)}));toast("Cart updated");}catch(e){toast(e.message)}}
async function loadPicks(){try{const {dishes}=await api("/api/restaurants?limit=16&max_price="+state.profile.budget);const unique=[];for(const d of dishes){if(!unique.some(x=>x.cuisine===d.cuisine))unique.push(d)}for(const d of dishes)if(unique.length<8&&!unique.some(x=>x.id===d.id))unique.push(d);$("dishGrid").replaceChildren();
 if(!unique.length){$("dishGrid").append(el("p","hint","No menu items match your preferences."));return}
 for(const d of unique.slice(0,8)){const box=el("article","dish-card");let art=el("div","dish-art "+styleFood(d.cuisine),food(d.cuisine));let name=el("h3","",d.name);let sub=el("p","",d.restaurant_name+" · "+d.cuisine);let meta=el("div","dish-meta");meta.append(el("span","","★ "+d.rating),el("span","",d.delivery_eta+" min"),el("span","",d.veg_type==="veg"?"Veg":d.veg_type==="egg"?"Egg":"Non-veg"));let bottom=el("div","dish-bottom");let add=el("button","","ADD +");add.onclick=()=>cartEdit({dish_id:d.id,quantity:1,operation:"add"});bottom.append(el("span","",money(d.price)),add);box.append(art,name,sub,meta,bottom);$("dishGrid").append(box)}
 }catch(e){$("dishGrid").textContent=e.message}}
async function bootstrap(){
 try{const health=await api("/health");$("engineStatus").textContent=health.agent_mode==="llm"?"AI model configured":"Local planner · demo";
  if(state.token){try{renderProfile(await api("/api/profile"))}catch{state.token="";localStorage.removeItem("twiggy_token")}}
  if(!state.token){const r=await api("/api/eval/token",{method:"POST",body:JSON.stringify({diet:"veg",allergens:[],city:"Bengaluru",budget:500})});setToken(r.token);renderProfile(await api("/api/profile"))}
  renderCart(await api("/api/cart"));await loadPicks();
 }catch(e){toast("Cannot connect to Twiggy: "+e.message);$("engineStatus").textContent="Offline"}
}
async function send(text){
 text=text.trim();if(!text||state.loading||!state.token)return;
 state.loading=true;$("sendButton").disabled=true;$("chatInput").disabled=true;if(state.cart)renderCart(state.cart);$("chatInput").value="";
 message("user",text);state.traceGroup=null;state.partial=null;
 try{
  const response=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json","Authorization":"Bearer "+state.token},body:JSON.stringify({text})});
  if(!response.ok)throw Error("Chat unavailable. Try again.");
  const reader=response.body.getReader(),decoder=new TextDecoder();let buf="";
  while(true){const {done,value}=await reader.read();if(done)break;buf+=decoder.decode(value,{stream:true});const lines=buf.split("\n");buf=lines.pop();for(const line of lines){if(!line.trim())continue;const event=JSON.parse(line);if(event.type==="delta"){if(!state.partial){state.partial=el("div","message assistant");state.partial.append(el("span","mini-avatar","✳"),el("div","bubble",""));$("messages").append(state.partial)}state.partial.lastChild.append(document.createTextNode(event.text));scrollChat()}else if(event.type==="tool")trace(event);else if(event.type==="notice")message("assistant",event.message);else if(event.type==="error")message("assistant",event.message);else if(event.type==="final"){if(state.partial){state.partial.remove();state.partial=null}message("assistant",event.reply,event.kind,event.alternatives||[]);renderCart(event.cart);$("engineStatus").textContent=({"llm":"AI model responded","llm_grounded_repair":"AI + verified search","deterministic":"Verified checkout / cart","guarded_recovery":"Verified alternatives","local_fallback":"Local fallback · provider unavailable","local_intent":"Local planner · demo"}[event.mode]||event.mode);if(event.order){showTracking(event.order);track(event.order.order_id);}}}}
 }catch(e){message("assistant",e.message+" Please try again.");}
 finally{state.loading=false;$("sendButton").disabled=false;$("chatInput").disabled=false;if(state.cart)renderCart(state.cart);$("chatInput").focus();scrollChat()}
}
function showTracking(order){state.lastOrder=order;$("orderPanel").hidden=false;$("orderId").textContent=order.order_id+" · "+money(order.cart.total);$("timeline").replaceChildren();const index=order.timeline.indexOf(order.status);if(order.status==="CANCELLED")$("timeline").append(el("div","timeline-step active","Cancelled"));else for(let i=0;i<order.timeline.length;i++)$("timeline").append(el("div","timeline-step "+(i<index?"done":i===index?"active":""),pretty(order.timeline[i].toLowerCase())));$("cancelOrder").hidden=["OUT_FOR_DELIVERY","DELIVERED","CANCELLED"].includes(order.status);}
async function track(id){if(state.tracking)state.tracking.abort();state.tracking=new AbortController();try{const r=await fetch("/api/orders/"+id+"/events",{headers:{"Authorization":"Bearer "+state.token},signal:state.tracking.signal});if(!r.ok)return;const reader=r.body.getReader(),d=new TextDecoder();let b="";while(true){const {done,value}=await reader.read();if(done)break;b+=d.decode(value,{stream:true});const records=b.split("\n\n");b=records.pop();for(const x of records){if(x.startsWith("data: ")){const order=JSON.parse(x.slice(6));if(state.lastOrder&&order.status!==state.lastOrder.status)message("assistant","Order update: **"+pretty(order.status.toLowerCase())+"**.");showTracking(order)}}}}catch(e){if(e.name!=="AbortError")toast("Tracking connection interrupted")}}
async function showOrders(){try{const orders=await api("/api/orders");$("orderList").replaceChildren();if(!orders.length)$("orderList").append(el("p","hint","No orders yet."));for(const o of orders){const card=el("div","order-list-card");card.append(el("strong","",o.order_id+" · "+money(o.cart.total)),el("p","",pretty(o.status.toLowerCase())+" · "+o.cart.items.map(i=>i.quantity+" × "+i.name).join(", ")));const btn=el("button","text-button","Track order →");btn.onclick=()=>{$("ordersDialog").close();showTracking(o);track(o.order_id);$("orderPanel").scrollIntoView({behavior:"smooth"})};card.append(btn);$("orderList").append(card)}$("ordersDialog").showModal()}catch(e){toast(e.message)}}
function openProfile(){if(state.profile)$("profileDialog").showModal()}
function openMcp(){$("mcpEndpoint").value=location.origin+"/mcp";$("mcpToken").value=state.token;$("mcpDialog").showModal()}
$("profileButton").onclick=openProfile;$("locationButton").onclick=openProfile;$("editPrefs").onclick=openProfile;
$("profileOrders").onclick=()=>{$("profileDialog").close();showOrders()};$("signOut").onclick=async()=>{$("profileDialog").close();if(state.tracking)state.tracking.abort();localStorage.removeItem("twiggy_token");state.token="";location.reload()};$("useLocation").onclick=()=>{if(!navigator.geolocation){toast("Location unavailable.");return}navigator.geolocation.getCurrentPosition(p=>{$("latInput").value=p.coords.latitude.toFixed(6);$("lngInput").value=p.coords.longitude.toFixed(6);toast("Coordinates filled. Choose your dataset city and save.")},()=>toast("Location permission not granted."))};$("ordersNav").onclick=showOrders;$("mcpNav").onclick=openMcp;$("footerMcp").onclick=openMcp;$("homeNav").onclick=()=>window.scrollTo({top:0,behavior:"smooth"});
$("profileForm").onsubmit=async e=>{e.preventDefault();try{let data={city:$("citySelect").value,address:$("addressInput").value,diet:$("dietSelect").value,budget:Number($("budgetInput").value),lat:$("latInput").value===""?null:Number($("latInput").value),lng:$("lngInput").value===""?null:Number($("lngInput").value),allergens:[...$("allergyOptions").querySelectorAll("input:checked")].map(x=>x.value)};renderProfile(await api("/api/profile",{method:"PUT",body:JSON.stringify(data)}));renderCart(await api("/api/cart"));$("profileDialog").close();await loadPicks();toast("Preferences saved. Your cart was reset.")}catch(x){toast(x.message)}};
function renderAuth(){const isSignup=state.authMode==="signup";$("authTitle").textContent=isSignup?"Create an account":"Sign in";$("nameInput").parentElement.hidden=!isSignup;$("nameInput").hidden=!isSignup;$("nameInput").required=isSignup;$("authSubmit").textContent=isSignup?"Create account":"Sign in";$("authSwitch").textContent=isSignup?"Already registered? Sign in":"Create an account"}
$("authOpen").onclick=()=>{$("profileDialog").close();renderAuth();$("authDialog").showModal()};$("authSwitch").onclick=()=>{state.authMode=state.authMode==="login"?"signup":"login";renderAuth()};
$("authForm").onsubmit=async e=>{e.preventDefault();try{const data={email:$("emailInput").value,password:$("passwordInput").value};if(state.authMode==="signup")Object.assign(data,state.profile,{name:$("nameInput").value});const result=await api("/api/auth/"+state.authMode,{method:"POST",body:JSON.stringify(data)});setToken(result.token,false);renderProfile(await api("/api/profile"));renderCart(await api("/api/cart"));$("authDialog").close();$("passwordInput").value="";await loadPicks();toast("Welcome, "+result.name)}catch(x){toast(x.message)}};
document.querySelectorAll("[data-close]").forEach(b=>b.onclick=()=>$ (b.dataset.close).close());
$("compose").onsubmit=e=>{e.preventDefault();send($("chatInput").value)};$("chatInput").onkeydown=e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();send(e.target.value)}};
$("heroStart").onclick=()=>{$("workbench").scrollIntoView({behavior:"smooth"});$("chatInput").focus()};
document.querySelectorAll("[data-prompt]").forEach(b=>b.onclick=()=>{$("workbench").scrollIntoView({behavior:"smooth"});send(b.dataset.prompt)});
$("checkout").onclick=()=>send("review my cart");$("clearCart").onclick=()=>cartEdit({operation:"clear"});$("refreshPicks").onclick=loadPicks;
$("traceToggle").onclick=()=>{state.trace=!state.trace;$("messages").classList.toggle("trace-hidden",!state.trace);$("traceToggle").textContent=state.trace?"Hide tool trace":"Show tool trace"};
$("cancelOrder").onclick=()=>{if(state.lastOrder)send("cancel order "+state.lastOrder.order_id)};
$("copyConfig").onclick=async()=>{try{await navigator.clipboard.writeText(JSON.stringify({mcpServers:{twiggy:{url:location.origin+"/mcp",headers:{Authorization:"Bearer "+state.token}}}},null,2));toast("MCP configuration copied. Keep it private.")}catch{toast("Clipboard unavailable; copy the endpoint manually.")}};
$("copyToken").onclick=async()=>{try{await navigator.clipboard.writeText(state.token);toast("Bearer token copied")}catch{$("mcpToken").type="text";$("mcpToken").select();toast("Select and copy the token manually.")}};
$("speakToggle").onclick=()=>{if(!("speechSynthesis" in window)){toast("Speech playback not supported in this browser");return}state.speech=!state.speech;$("speakToggle").classList.toggle("active",state.speech);toast(state.speech?"Voice replies enabled":"Voice replies muted")};
$("micButton").onclick=()=>{const Recognition=window.SpeechRecognition||window.webkitSpeechRecognition;if(!Recognition){toast("Voice ordering works in supported Chromium browsers.");return}const r=new Recognition();r.lang="en-IN";r.interimResults=false;r.onstart=()=>$("micButton").classList.add("active");r.onend=()=>$("micButton").classList.remove("active");r.onerror=()=>toast("Microphone unavailable");r.onresult=e=>{$("chatInput").value=e.results[0][0].transcript;$("chatInput").focus();toast("Review your voice request and send it.")};try{r.start()}catch{toast("Microphone disabled")}};
{const hour=new Date().getHours();const meal=hour<11?"breakfast":hour<16?"lunch":"dinner";const chip=el("button","","✦ "+pretty(meal)+" ideas");chip.onclick=()=>send("Suggest a "+meal+" under 300");$("promptChips").prepend(chip)}
bootstrap();
