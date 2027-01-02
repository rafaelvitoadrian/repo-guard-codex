"""Self-contained MCP App view. No network assets, no file paths or arbitrary RPC."""

import json

from . import __version__
from .onboarding import MODES, plan

HTML = r"""<!doctype html>
<html lang="id"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Repo Guard</title>
<style>
:root{font:14px/1.5 system-ui,sans-serif;color-scheme:light dark;--bg:light-dark(#fafbf9,#121918);--ink:light-dark(#182923,#ebf3ed);--dim:light-dark(#576862,#a3b5ae);--line:light-dark(#d8e2dc,#37443f);--green:light-dark(#006c51,#64dab0);--muted:light-dark(#e7eee9,#25332e);--warn:light-dark(#9d5418,#ffc489)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box}body{margin:auto;max-width:800px;background:var(--bg);color:var(--ink);padding:clamp(14px,4vw,30px)}
header,footer,.row{display:flex;align-items:center;gap:9px;flex-wrap:wrap}
header strong{font-size:17px;margin-right:auto;letter-spacing:-.4px}
svg{color:var(--green)}button,select{font:inherit;background:transparent;color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:6px 10px;cursor:pointer}
button:hover{background:var(--muted)}section{border-top:1px solid var(--line);padding:18px 0}main{margin-top:16px}
h1{font-size:21px;letter-spacing:-.5px;margin:0 0 4px}
h2{font-size:15px;margin:0 0 12px}
p{color:var(--dim);margin:5px 0 10px}#state{color:var(--green);font-weight:600}
#state.bad{color:var(--warn)}code{display:block;background:var(--muted);padding:12px;border-radius:6px;overflow-wrap:anywhere}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(108px,1fr));gap:8px}
.cell{background:var(--muted);border-radius:10px;padding:12px;color:var(--dim);font-size:12px}
.cell b{display:block;font-size:clamp(23px,6vw,36px);font-weight:550;letter-spacing:-.8px;color:var(--ink);font-variant-numeric:tabular-nums}
.row{margin:8px 0;justify-content:space-between}.row b{font-variant-numeric:tabular-nums}
progress{width:100%;height:9px;accent-color:var(--green)}
footer{color:var(--dim);font-size:12px;border-top:1px solid var(--line);padding-top:12px;justify-content:space-between}
input{accent-color:var(--green);width:18px;height:18px}
#save{background:var(--green);color:var(--bg);font-weight:600}
#note{font-size:13px;color:var(--warn)}
#architecture select{max-width:100%}
#architecture h2{margin:0}
#relations{border-left:2px solid var(--line);padding-left:12px;margin:10px 0}
#relations div{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin:8px 0;color:var(--dim)}
#relations button{color:var(--green);font-family:monospace;background:var(--muted)}
#agents{list-style:none;margin:0;padding:0;max-height:16rem;overflow:auto}
#agents li{padding:9px 0;border-top:1px solid var(--line);overflow-wrap:anywhere}
#agents small{display:block;color:var(--dim);font-variant-numeric:tabular-nums}
:focus-visible{outline:2px solid var(--green);outline-offset:2px}
select{max-width:100%}
@media(max-width:370px){
 .grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:5px}
 .cell{font-size:11px;padding:8px 5px;overflow-wrap:anywhere}
 .cell b{font-size:22px}
}
</style></head>
<body>
<header><svg width="24" height="26" viewBox="0 0 24 26" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 2l9 4v7q0 7-9 11-9-4-9-11V6zM7 13l3 3 7-7"/></svg>
<strong>Repo Guard</strong><button id="collapse" aria-expanded="true" aria-controls="review architecture work guide" title="Alt+Shift+G">Ringkas</button><button id="gear" aria-expanded="false" aria-controls="prefs">Setelan</button></header>
<main><section><div class="row"><span id="state" role="status">Menghubungkan…</span><button id="refresh">Perbarui</button></div>
<div id="note" role="alert"></div>
<div id="empty" hidden><h1>Hubungkan satu review</h1><p>Di terminal proyek, pilih review lokal yang ingin ditampilkan.</p><code>repo-guard link-panel latest</code><p>Untuk peta anonim, tambahkan <b>--map</b> di terminal pribadi. Pilih <b>Perbarui</b> setelah menautkan. Untuk memutus tautan, gunakan <b>repo-guard link-panel --disconnect</b>.</p></div>
<div id="review" hidden>
<h1 id="total"></h1><p id="caption"></p>
<div class="grid"><div class="cell">Terverifikasi<b id="verified"></b></div><div class="cell">Perlu tinjauan<b id="pending"></b></div><div class="cell">Ditolak<b id="unsupported"></b></div></div>
</div></section>
<section id="architecture" hidden>
<div class="row"><h2><label for="component">Peta komponen</label></h2><select id="component"></select></div>
<p id="mapStatus"></p>
<div id="relations"><div id="incoming"></div><div id="outgoing"></div></div>
<h2 id="agentTitle"></h2>
<ul id="agents" aria-labelledby="agentTitle"></ul>
<p id="limited"></p>
</section>
<section id="work" hidden><h2>Sesi panel</h2>
<progress value="0" max="1" id="bar" aria-label="Sesi selesai"></progress>
<div class="row">Selesai<b id="done"></b></div><div class="row">Gagal<b id="failed"></b></div>
<div class="row">Dibatalkan<b id="cancelled"></b></div><div class="row">Token panel<b id="tokens"></b></div></section>
<section id="guide"><label class="row"><b>Pilih mode</b><select id="mode" aria-label="Pilih mode"><option value="">Enam pilihan</option></select></label><p id="action">Lihat langkah awal tanpa menjalankan model.</p></section>
<section id="prefs" hidden><h2>Preferensi lokal</h2>
<label class="row">Tema<select id="theme"><option value="auto">Sistem</option><option value="light">Terang</option><option value="dark">Gelap</option></select></label>
<label class="row">ASCII di terminal<input id="ascii" type="checkbox"></label>
<label class="row">Kurangi animasi<input id="reduced_motion" type="checkbox"></label>
<label class="row">Pengingat lokal<input id="reminders" type="checkbox"></label>
<button id="save">Simpan</button></section>
</main>
<footer><span id="clock">Menunggu host MCP</span><span>Alt + Shift + G</span></footer>
<script>
const $=id=>document.getElementById(id), pending=new Map();
let seq=0, collapsed=false, busy=false, current=null, ready=false, timer=null, origin=null;
const labels={unlinked:'Belum terhubung',unavailable:'Review tidak tersedia',complete:'Proses selesai',incomplete:'Review belum lengkap',reviewing:'Sedang ditinjau',paused:'Dijeda',cancelled:'Dibatalkan',cancelling:'Membatalkan',queued:'Antrean',import:'Mengimpor'};
function post(msg){window.parent?.postMessage({jsonrpc:"2.0",...msg},origin&&origin!=="null"?origin:"*")}
function rpc(method,params){
 return new Promise((resolve,reject)=>{
 const id=++seq,limit=setTimeout(()=>{pending.delete(id);reject(Error())},7000);
 pending.set(id,m=>{clearTimeout(limit);m.error||m.result?.isError?reject(Error()):resolve(m.result)});
 post({id,method,params});
 })}
const call=async(name,args={})=>(await rpc("tools/call",{name,arguments:args})).structuredContent;
const menu=__GUIDE__;
menu.forEach((entry,i)=>$("mode").add(new Option((i+1)+". "+entry[0],String(i+1))));
$("mode").onchange=()=>{$("action").textContent=$("mode").value?menu[Number($("mode").value)-1][1]:"Lihat langkah awal tanpa menjalankan model."};
const fields=["ascii","reduced_motion","reminders"];
const phases={queued:"Menunggu",reading:"Menerima bukti",connected:"Terhubung",reviewing:"Meninjau",
 processing:"Memproses",reported:"Dilaporkan",preparing:"Menyiapkan",isolating:"Mengisolasi",validating:"Memvalidasi",
 "expanded evidence":"Menambah bukti",fallback:"Beralih model",running:"Berjalan",done:"Selesai",failed:"Gagal",cancelled:"Dibatalkan",
 interrupted:"Terputus",unknown:"Tidak diketahui"};
const verdicts={verified:"Terverifikasi",unsupported:"Ditolak","needs-review":"Perlu tinjauan",approve:"Disetujui",reject:"Ditolak"};
const choose=$("component");
function relation(id,label,keys){
 const el=$(id), signature=keys.join(",");
 if(el.dataset.keys===signature)return;
 el.dataset.keys=signature;
 el.replaceChildren(label+(keys.length?"":" —"));
 for(const key of keys){
  const button=document.createElement("button");
  button.textContent=key;
  button.onclick=()=>{choose.value=key;drawMap();choose.focus({preventScroll:true})};
  el.append(button);
 }
}
function drawMap(){
 const map=current?.map, nodes=map?.nodes||[];
 $("architecture").hidden=collapsed||!Number.isInteger(current?.total);
 if(!map||!nodes.length){
  choose.replaceChildren();choose.hidden=true;
  $("mapStatus").textContent=map?"Belum ada komponen dalam jurnal.":"Aktifkan peta anonim di terminal pribadi dengan repo-guard link-panel latest --map.";
  delete $("agents").dataset.node;
  for(const id of ["incoming","outgoing","agents","agentTitle","limited"]){
   $(id).replaceChildren();delete $(id).dataset.keys;
  }
  return;
 }
 choose.hidden=false;
 const before=choose.value;
 if(nodes.length!==choose.length||nodes.some((n,i)=>n.key!==choose.options[i].value)){
  choose.replaceChildren(...nodes.map(n=>new Option(n.key,n.key)));
  if(nodes.some(n=>n.key===before))choose.value=before;
 }
 const node=nodes.find(n=>n.key===choose.value);
 const left=node.total-node.verified-node.unsupported;
 $("mapStatus").textContent=node.total?node.verified+" terverifikasi · "+left+" perlu tinjauan · "+node.unsupported+" ditolak":"Tanpa entri laporan";
 relation("outgoing","→ Memakai",node.links);
 relation("incoming","← Dipakai oleh",nodes.filter(n=>n.links.includes(node.key)).map(n=>n.key));
 $("agentTitle").textContent=node.agents.length?"Aktivitas agen · "+node.agents.length:"Tidak ada aktivitas dalam cuplikan";
 const feed=$("agents"), top=feed.dataset.node===node.key?feed.scrollTop:0;
 feed.dataset.node=node.key;
 feed.replaceChildren(...node.agents.map(agent=>{
  const li=document.createElement("li"), detail=document.createElement("small");
  li.textContent=agent.role+" · "+(phases[agent.state]||phases.unknown);
  detail.textContent=[verdicts[agent.result]||"Belum ada hasil",agent.duration==null?"Durasi —":agent.duration+" dtk",agent.tokens==null?"Token —":agent.tokens+" token"].join(" · ");
  li.append(detail);return li;
 }));
 feed.scrollTop=top;
 $("limited").textContent=[map.limited?"Peta dibatasi. Periksa peta lokal lengkap.":"",map.omitted?map.omitted+" sesi lama tidak ditampilkan.":""].join(" ");
}
choose.onchange=drawMap;
function render(d){
 current=d;
 drawMap();
 const linked=Number.isInteger(d.total);
 $("state").textContent=labels[d.status]||"Tidak tersedia";
 $("state").classList.toggle("bad",!!(d.failed||d.status==="unavailable"||d.status==="incomplete"));
 $("empty").hidden=linked||collapsed;
 $("guide").hidden=collapsed;
 if(d.status==="complete"&&!d.sessions)$("state").textContent="Impor selesai";
 $("review").hidden=$("work").hidden=!linked||collapsed;
 document.documentElement.dataset.theme=d.display.theme;
 if(linked){
 $("total").textContent=d.total+" entri laporan";
 $("caption").textContent=d.sessions?"Keputusan dari jurnal lokal":"Belum ada sesi verifikasi model.";
 for(const k of ["verified","pending","unsupported","failed","cancelled","tokens"])$(k).textContent=d[k]??"Belum diketahui";
 $("done").textContent=d.done+" / "+d.sessions;
 $("bar").max=d.sessions||1;$("bar").value=d.done;
 }
 else{
  for(const k of ["total","caption","verified","pending","unsupported","failed","cancelled","tokens","done"])$(k).textContent="";
  $("bar").max=1;$("bar").value=0;
  clearInterval(timer);timer=null;
 }
 $("clock").textContent="Lokal · "+new Date().toLocaleTimeString("id-ID");
}
async function refresh(){
 if(!ready||busy||document.hidden)return;
 busy=true;
 try{
  const data=await call("guard_status");
  if(!ready)return;
  render(data);
  $("note").textContent=data.status==="unavailable"?"Tautkan jurnal yang tersedia dan tidak sensitif, lalu pilih Perbarui.":"";
  if(Number.isInteger(data.total)&&timer===null)timer=setInterval(refresh,3000);
 }
 catch{
  render({status:"unavailable",display:current?.display||{theme:"auto"}});
  $("note").textContent="Pembaruan berhenti. Periksa host lalu pilih Perbarui.";
 }
 finally{busy=false}
}
function toggle(){
 collapsed=!collapsed;$("collapse").textContent=collapsed?"Perluas":"Ringkas";
 $("collapse").setAttribute("aria-expanded",String(!collapsed));if(current)render(current);
}
$("collapse").onclick=toggle;$("refresh").onclick=refresh;
document.addEventListener("keydown",e=>{if(e.altKey&&e.shiftKey&&e.code==="KeyG"&&!e.repeat&&!e.ctrlKey&&!e.metaKey&&
 !e.defaultPrevented&&!e.isComposing&&!e.getModifierState("AltGraph")&&
 !e.target.isContentEditable&&!e.target.closest?.("input,textarea,select,[role=textbox]")){e.preventDefault();toggle()}});
$("gear").onclick=()=>{
 if(!current)return;
 $("prefs").hidden=!$("prefs").hidden;$("gear").setAttribute("aria-expanded",String(!$("prefs").hidden));
 $("theme").value=current.display.theme;for(const k of fields)$(k).checked=current.display[k];
};
$("save").onclick=async()=>{
 const set={theme:$("theme").value};for(const k of fields)set[k]=$(k).checked;
 try{const r=await call("guard_settings_update",{set});render({...current,display:r.values});$("prefs").hidden=true;$("gear").setAttribute("aria-expanded","false")}
 catch{$("note").textContent="Gagal menyimpan preferensi."}
};
window.addEventListener("message",e=>{
 if(e.source!==window.parent||window.parent===window||(origin!==null&&origin!==e.origin))return;
 const m=e.data;if(!m||m.jsonrpc!=="2.0")return;
 if(pending.has(m.id)&&!m.method){origin=e.origin;pending.get(m.id)(m);pending.delete(m.id)}
 if(m.method==="ui/notifications/tool-result"&&timer!==null)refresh();
 if(m.method==="ui/resource-teardown"){ready=false;render({status:"unlinked",display:{theme:"auto"}});post({id:m.id,result:{}})}
});
document.addEventListener("visibilitychange",()=>{if(timer!==null)refresh()});
rpc("ui/initialize",{protocolVersion:"2026-01-26",appInfo:{name:"repo-guard",version:"__VERSION__"},appCapabilities:{}})
.then(()=>{ready=true;post({method:"ui/notifications/initialized"});refresh();
 new ResizeObserver(()=>post({method:"ui/notifications/size-changed",params:{height:Math.ceil(document.body.getBoundingClientRect().height)}})).observe(document.body)})
.catch(()=>{$("state").textContent="Host MCP tidak terhubung";$("note").textContent="Gunakan repo-guard dashboard latest di terminal."});
</script></body></html>"""
HTML = HTML.replace("__VERSION__", __version__).replace(
    "__GUIDE__",
    json.dumps(
        [
            [labels[0], plan(str(idx), True, True)["next_step"]]
            for idx, labels in enumerate(MODES, 1)
        ]
    ),
)
