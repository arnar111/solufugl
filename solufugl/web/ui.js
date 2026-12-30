export const $ = (s, el=document) => el.querySelector(s);
export const $$ = (s, el=document) => [...el.querySelectorAll(s)];
export const state = {
  screen: "find", user:{}, options:{}, geo:{}, results:{rows:[]}, selection:new Set(), listSelection:new Set(),
  query: {q:"", place:"", cat:"", region:"", has:"", sort:"rank", unique:true, offset:0, limit:25},
  leads:[], lead:null, list:{q:"",campaign:"",stage:"",offset:0}, box:[], replies:[], blocks:[],
  outTab:"draft", inTab:"open", did:0, rid:0, agent:"dots", package:"", proposals:"", csv:"",
};
export const esc = value => String(value ?? "").replace(/[&<>"']/g, c=>({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
})[c]);
export const n = v => new Intl.NumberFormat("is-IS").format(v ?? 0);
export const fmt = (iso, time=true) => !iso ? "—" : new Intl.DateTimeFormat("is-IS",{
    day:"numeric",month:"short",year:"numeric",timeZone:"Atlantic/Reykjavik",
    ...(time ? {hour:"2-digit",minute:"2-digit",hourCycle:"h23"}:{})
  }).format(new Date(iso));
export const key = text => String(text??"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"")
  .replaceAll("ð","d").replaceAll("þ","th").replaceAll("æ","ae");
export const host = value => {try{return new URL(value).hostname.replace(/^www\./,"");}catch{return "";}};
export const icon = (name,size=18,cls="") => name ? `<svg class="icon ${cls}" aria-hidden="true" width="${size}" height="${size}"><use href="/icons.svg#${name}"></use></svg>` : "";
export const badge = (value,type="plain")=>`<span class="tag ${type}">${esc(value)}</span>`;
export const ext = (url,label="",cls="") => /^https?:\/\//i.test(url||"") ?
 `<a class="ext ${cls}" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label||host(url))}${icon("arrow-up-right",13)}</a>` : "";
export function initials(name,size=""){
  const chunk = String(name||"?").split(/\s+/).filter(p=>!["ehf","ehf.","hf.","hf","·","&","-"].includes(p.toLowerCase()));
  const abbr = (chunk.length<2 ? (chunk[0]||"?").slice(0,2) : chunk.slice(0,2).map(w=>w[0]).join("")).toUpperCase();
  const idx = [...name].reduce((a,b)=>a+b.codePointAt(0),0)%7;
  return `<span aria-hidden="true" class="initials color${idx} ${size}">${esc(abbr)}</span>`;
}
export function btn(action,label,ic="",cls="",extra=""){
  return `<button type="button" class="btn ${cls}" data-action="${action}" ${extra}>${icon(ic,17)}${esc(label)}</button>`;
}
export const ib = (action,label,ic,extra="",cls="")=>`<button type="button" data-action="${action}" class="ib ${cls}" title="${esc(label)}" aria-label="${esc(label)}" ${extra}>${icon(ic)}</button>`;
export const option=(id,text,selected="")=>`<option value="${esc(id)}" ${String(id)===String(selected)?"selected":""}>${esc(text)}</option>`;
export const opts=(obj,selected)=>Object.entries(obj).map(([id,t])=>option(id,t,selected)).join("");
export function input(name,label,value="",placeholder="",extra="",cls=""){
  return `<label class="field ${cls}"><span>${esc(label)}</span><input name="${esc(name)}" value="${esc(value)}" placeholder="${esc(placeholder)}" ${extra}></label>`;
}
export const area=(name,label,value="",placeholder="",extra="",cls="")=>`<label class="field ${cls}"><span>${esc(label)}</span><textarea name="${name}" placeholder="${esc(placeholder)}" ${extra}>${esc(value)}</textarea></label>`;
export const select=(name,label,options,extra="",cls="")=>`<label class="field ${cls}"><span>${esc(label)}</span><select name="${name}" ${extra}>${options}</select></label>`;
export const tick=(name,label,checked=false,extra="")=>`<label class="tick"><input type="checkbox" name="${name}" ${checked?"checked":""} ${extra}><span>${esc(label)}</span></label>`;
export const submit=(label,ic="check",cls="primary",extra="")=>`<button type="submit" class="btn ${cls}" ${extra}>${icon(ic,17)}${esc(label)}</button>`;
export const title=(h,p="",actions="")=>`<div class="title"><div><h1>${esc(h)}</h1>${p?`<p>${esc(p)}</p>`:""}</div><div class="row wrap">${actions}</div></div>`;
export const empty=(ic,h,text,action="")=>`<div class="empty"><span class="empty-ic">${icon(ic,27)}</span><h3>${esc(h)}</h3><p>${esc(text)}</p>${action}</div>`;
export const note=(text,ic="info",cls="")=>`<div class="note ${cls}">${icon(ic)}<div>${esc(text)}</div></div>`;
export const boxTitle=(text,side="")=>`<div class="box-title"><h2>${esc(text)}</h2>${side}</div>`;
export const stage=k=>badge(state.user.stages[k],["won","meeting","replied"].includes(k)?"positive":k==="blocked"?"negative":["draft","research"].includes(k)?"blue":"plain");
export const attribution=()=>`<footer class="credits">Kortagögn © ${ext("https://www.openstreetmap.org/copyright","OpenStreetMap")} og ${ext("https://docs.overturemaps.org/attribution/","Overture Maps")} · ${ext("https://opendatacommons.org/licenses/odbl/1-0/","ODbL 1.0")}</footer>`;
export const download=(filename,value,type="text/plain")=>{
  const a=document.createElement("a");
  const url=URL.createObjectURL(new Blob([value],{type:type+";charset=utf-8"}));
  a.href=url; a.download=filename; a.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
};
let toastTimer;
export function toast(text,danger=false){
  const el=$("#toast");
  el.hidden=false; el.className=danger?"error":"";
  el.innerHTML=icon(danger?"circle-alert":"circle-check",19)+`<span>${esc(text)}</span>`;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>el.hidden=true,danger?7500:3500);
}
export function error(msg){
  const target=$("#modal[open] #notice")||$("#message");
  if(!target) return toast(msg,true);
  target.hidden=false;
  target.innerHTML=note(msg,"circle-alert","negative");
  target.scrollIntoView({block:"nearest"});
}
export function modal(text,body,cls="",sub=""){
  const el=$("#modal");
  el.className=cls;
  el.innerHTML=`<div class="modal-head"><div><h2 id="modal-title">${esc(text)}</h2>${sub?`<p>${esc(sub)}</p>`:""}</div>${ib("close","Loka","x")}</div><div class="modal-content"><div id="notice" hidden></div>${body}</div>`;
  if(!el.open)el.showModal();
  el.scrollTop=0;
}
export function close(){ $("#modal").close(); }
export function data(form){return Object.fromEntries(new FormData(form));}
export async function api(path,payload={}){
  let r;
  try{
    r=await fetch("/api/"+path,{method:"POST",headers:{"Content-Type":"application/json",
      "Authorization":"Bearer "+(sessionStorage.getItem("sf-token")||"")},body:JSON.stringify(payload)});
  }catch{throw Error("Tenging rofnaði. Athugaðu hvort Sölufugl sé í gangi áður en þú reynir aftur.");}
  const result=await r.json().catch(()=>({}));
  if(!r.ok)throw Error(result.error||"Aðgerð mistókst ("+r.status+").");
  return result;
}
export async function connect(){
  const fragment=location.hash.slice(1);
  history.replaceState(null,"",location.pathname);
  if(fragment && fragment!=="main"){
    const {token}=await api("connect",{ticket:fragment});
    sessionStorage.setItem("sf-token",token);
  }
  const [user,options,geo]=await Promise.all([api("home"),api("options"),fetch("/regions.json").then(r=>r.json())]);
  Object.assign(state,{user,options,geo});
}

