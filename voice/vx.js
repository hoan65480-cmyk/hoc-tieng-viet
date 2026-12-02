/* 纠音（互相听发音）。两个应用共用这一个文件：「越南语起步」（learn="vi"）和「Tiếng Trung đi làm」（learn="zh"）。
   学的人把自己读的一句课文录下来发出去；对面应用的母语者听了，用语音回一句示范，再点「读得对 / 再练练」。
   只有语音：没有打字、图片、私聊，也看不到对方是谁，只有一个昵称。

   后台是 Supabase（项目 pqkcofyfcgsbcmgjqhrk），表和规则在仓库的 supabase/schema.sql。这里不用它的官方库，直接调接口，页面不用多加载东西。
   下面的 KEY 是「可公开的钥匙」（publishable key），本来就是给网页用的，写在公开仓库里没问题；
   真正的权限全在后台的规则里。带 sb_secret_ 的钥匙和数据库密码绝不能出现在这个仓库。

   身份：第一次用这个功能时才匿名登录（不是一打开应用就登录），记在本地存储 hoc_vx 里。清掉浏览器数据就等于换了一个人，以前发的收不到回复。
   应用这边的用法：VX.init({learn, t, ev}) → VX.askButton({phrase, gloss, lesson}) 放在每个词条下面，VX.homeCard() 放在首页。
   第一次用（或者旧用户第一次用新版）要先勾选同意隐私说明；「我发出去的」最下面可以删除自己的全部数据。
   首页卡片对没用过的人也显示「有几条在等人听」：这个数字来自不用登录的公开接口 vx_public_counts，不会因此匿名登录。 */
(function(){
"use strict";
const URL_="https://pqkcofyfcgsbcmgjqhrk.supabase.co", KEY="sb_publishable_T2ddCkpg28QdaDLkx4hqzg_b4UQR26f", STORE="hoc_vx", MAX_SEC=15;
let cfg={learn:"vi",t:{},ev:()=>{}}, sess=null, status=null, player=null, rec=null, cards=[];
const T=k=>cfg.t[k]||k;
function h(tag,attrs,...kids){ const e=document.createElement(tag);
  for(const k in attrs||{}){ const v=attrs[k]; if(v==null||v===false) continue; if(k.startsWith("on")) e.addEventListener(k.slice(2),v); else if(k==="style") e.style.cssText=v; else e.setAttribute(k,v===true?"":v); }
  for(const k of kids.flat(Infinity)) if(k!=null&&k!==false) e.append(k.nodeType?k:document.createTextNode(String(k)));
  return e; }

/* ---------- 后台接口 ---------- */
function load(){ try{ sess=JSON.parse(localStorage.getItem(STORE)||"null"); }catch(e){ sess=null; } return sess; }
function save(j){ sess={access:j.access_token,refresh:j.refresh_token,exp:Date.now()+(j.expires_in||3600)*1000,uid:j.user&&j.user.id||(sess&&sess.uid)}; try{ localStorage.setItem(STORE,JSON.stringify(sess)); }catch(e){} }
async function auth(path,body){ const r=await fetch(URL_+"/auth/v1/"+path,{method:"POST",headers:{apikey:KEY,"Content-Type":"application/json"},body:JSON.stringify(body||{})}); const j=await r.json().catch(()=>({})); if(!r.ok||!j.access_token) throw Object.assign(new Error("auth"),{status:r.status,body:j}); save(j); }
async function session(create){
  if(!sess) load();
  if(sess&&sess.exp-Date.now()<120000){ try{ await auth("token?grant_type=refresh_token",{refresh_token:sess.refresh}); }catch(e){ if(e.status===400||e.status===401||e.status===403){ sess=null; try{ localStorage.removeItem(STORE); }catch(x){} } else throw e; } }
  if(!sess&&create) await auth("signup",{});
  return sess;
}
async function rpc(fn,args){
  await session(true);
  const r=await fetch(URL_+"/rest/v1/rpc/"+fn,{method:"POST",headers:{apikey:KEY,Authorization:"Bearer "+sess.access,"Content-Type":"application/json"},body:JSON.stringify(args||{})});
  const txt=await r.text(); let j=null; try{ j=txt?JSON.parse(txt):null; }catch(e){}
  if(!r.ok) throw Object.assign(new Error((j&&j.message)||("http "+r.status)),{code:j&&j.code,status:r.status});
  return j;
}
async function upload(blob){
  await session(true);
  const type=(blob.type||"audio/webm").split(";")[0], ext=/mp4|m4a|aac/.test(type)?"m4a":/ogg/.test(type)?"ogg":/mpeg/.test(type)?"mp3":/wav/.test(type)?"wav":"webm";
  const path=sess.uid+"/"+Date.now().toString(36)+Math.random().toString(36).slice(2,8)+"."+ext;
  const r=await fetch(URL_+"/storage/v1/object/voice/"+path,{method:"POST",headers:{apikey:KEY,Authorization:"Bearer "+sess.access,"Content-Type":type==="audio/x-m4a"?"audio/mp4":type},body:blob});
  if(!r.ok) throw Object.assign(new Error("upload "+r.status),{status:r.status});
  return path;
}
async function remove(path){ try{ await session(true); await fetch(URL_+"/storage/v1/object/voice/"+path,{method:"DELETE",headers:{apikey:KEY,Authorization:"Bearer "+sess.access}}); }catch(e){} }
const blobs=new Map();
async function audioUrl(path){
  if(blobs.has(path)) return blobs.get(path);
  await session(true);
  const r=await fetch(URL_+"/storage/v1/object/authenticated/voice/"+path,{headers:{apikey:KEY,Authorization:"Bearer "+sess.access}});
  if(!r.ok) throw new Error("audio "+r.status);
  const u=URL.createObjectURL(await r.blob()); blobs.set(path,u); return u;
}
/* 公开的数字（不用登录）：每边有几条在等人听、最近两周一般多久有人回。一分钟内重复打开用缓存。 */
let pubC=null, pubT=0;
async function pub(){
  if(pubC&&Date.now()-pubT<60000) return pubC;
  const r=await fetch(URL_+"/rest/v1/rpc/vx_public_counts",{method:"POST",headers:{apikey:KEY,"Content-Type":"application/json"},body:"{}"});
  if(!r.ok) throw new Error("http "+r.status);
  pubC=await r.json(); pubT=Date.now(); return pubC;
}
const other=()=>cfg.learn==="vi"?"zh":"vi";
const waitText=m=>m==null?null:m<=60?T("tHour").replace("{n}",1):m<1440?T("tHour").replace("{n}",Math.ceil(m/60)):T("tDay").replace("{n}",Math.ceil(m/1440));
function errText(e){
  const c=e&&e.code;
  return c==="P0003"?T("eBanned"):c==="P0009"?T("eConsent"):c==="P0006"?T("eLimit"):c==="P0007"?T("eGone"):c==="P0004"?T("eNotYours"):(e&&e.message==="mic")?T("eMic"):T("eNet");
}

/* ---------- 播放和录音 ---------- */
let silence=null;
function unlock(){   /* 苹果手机只许在点击当下开始播放；先放一小段静音占住，等文件下载好再换上 */
  if(!player){ player=new Audio(); player.preload="auto"; }
  if(!silence){ const n=4800,b=new ArrayBuffer(44+n),d=new DataView(b),w=(o,s)=>{ for(let i=0;i<s.length;i++) d.setUint8(o+i,s.charCodeAt(i)); };
    w(0,"RIFF"); d.setUint32(4,36+n,true); w(8,"WAVEfmt "); d.setUint32(16,16,true); d.setUint16(20,1,true); d.setUint16(22,1,true); d.setUint32(24,48000,true); d.setUint32(28,96000,true); d.setUint16(32,2,true); d.setUint16(34,16,true); w(36,"data"); d.setUint32(40,n,true);
    silence=URL.createObjectURL(new Blob([b],{type:"audio/wav"})); }
  try{ player.src=silence; const p=player.play(); if(p&&p.catch) p.catch(()=>{}); }catch(e){}
}
function stopPlay(){ try{ if(player){ player.onended=null; player.pause(); } }catch(e){} try{ if(window.stopAll) window.stopAll(); }catch(e){} }
function playBtn(label,src,cls){   /* src：存储里的路径，或者一个返回 Blob 的函数（试听自己刚录的） */
  const b=h("button",{class:"btn "+(cls||""),type:"button",onclick:async()=>{
    stopPlay(); unlock(); const old=b.textContent; b.textContent=T("loading");
    try{ const u=typeof src==="function"?URL.createObjectURL(src()):await audioUrl(src); player.src=u; player.onended=()=>{ b.textContent=old; };
      player.onerror=()=>{ b.textContent=T("cantPlay"); }; b.textContent=T("playing"); await player.play(); }
    catch(e){ b.textContent=/audio|NotSupported/.test(String(e&&(e.message||e.name)))?T("cantPlay"):old; }
  }},label);
  return b;
}
function recorder(onDone){   /* 录音控件：开始 → 最多 15 秒 → 停，试听，重录 */
  const box=h("div",{class:"vx-rec"}), state={blob:null};
  const draw=()=>{ box.replaceChildren();
    if(rec){ box.append(h("button",{class:"btn pri vx-stop",type:"button",onclick:()=>rec.stop()},T("recStop")), h("span",{class:"vx-time",id:"vxTime"},"0 / "+MAX_SEC+" s")); return; }
    box.append(h("button",{class:"btn "+(state.blob?"":"pri"),type:"button",onclick:start},state.blob?T("recAgain"):T("recStart")));
    if(state.blob) box.append(playBtn(T("recPlay"),()=>state.blob));
  };
  async function start(){
    stopPlay();
    if(!navigator.mediaDevices||!window.MediaRecorder){ box.append(h("p",{class:"vx-err"},T("eMic"))); return; }
    let stream; try{ stream=await navigator.mediaDevices.getUserMedia({audio:true}); }catch(e){ box.replaceChildren(h("p",{class:"vx-err"},T("eMic")), h("button",{class:"btn",type:"button",onclick:start},T("recStart"))); return; }
    /* 苹果录出来是 mp4，安卓默认 webm；安卓能录 mp4 就录 mp4，这样两边的手机都放得出来的把握更大 */
    const type=["audio/mp4;codecs=mp4a.40.2","audio/mp4","audio/webm;codecs=opus","audio/webm"].find(t=>{ try{ return MediaRecorder.isTypeSupported(t); }catch(e){ return false; } });
    let mr; try{ mr=new MediaRecorder(stream,type?{mimeType:type,audioBitsPerSecond:48000}:undefined); }catch(e){ mr=new MediaRecorder(stream); }
    const chunks=[], t0=Date.now(); let timer=null;
    mr.ondataavailable=e=>{ if(e.data&&e.data.size) chunks.push(e.data); };
    mr.onstop=()=>{ clearInterval(timer); stream.getTracks().forEach(t=>t.stop()); rec=null;
      const blob=new Blob(chunks,{type:(mr.mimeType||type||"audio/webm")}); state.blob=(Date.now()-t0>600&&blob.size>800)?blob:null; draw();
      if(!state.blob) box.append(h("p",{class:"vx-err"},T("eShort"))); onDone(state.blob); };
    rec={stop:()=>{ try{ if(mr.state!=="inactive") mr.stop(); }catch(e){} }};
    mr.start(); draw();
    timer=setInterval(()=>{ const s=Math.floor((Date.now()-t0)/1000), el=document.getElementById("vxTime"); if(el) el.textContent=s+" / "+MAX_SEC+" s"; if(s>=MAX_SEC) rec&&rec.stop(); },250);
  }
  draw(); return {el:box,blob:()=>state.blob};
}

/* ---------- 弹出的面板 ---------- */
function sheet(title){
  close();
  const body=h("div",{class:"vx-body"}), box=h("div",{class:"vx-sheet",role:"dialog","aria-modal":"true","aria-label":title},
    h("div",{class:"vx-head"}, h("b",null,title), h("button",{class:"btn",type:"button",onclick:close},T("close"))), body);
  const wrap=h("div",{class:"vx-wrap",id:"vxWrap",onclick:e=>{ if(e.target===wrap) close(); }},box);
  document.body.append(wrap); return body;
}
function close(){ if(rec) rec.stop(); stopPlay(); const w=document.getElementById("vxWrap"); if(w) w.remove(); refreshCards(); }
const busy=(el,txt)=>el.replaceChildren(h("p",{class:"vx-muted"},txt||T("loading")));
const fail=(el,e,retry)=>el.replaceChildren(h("p",{class:"vx-err"},errText(e)), retry?h("button",{class:"btn",type:"button",onclick:retry},T("retry")):null);

/* 隐私说明：点开才展开，不跳走 */
function privacyBox(){ const t=T("privacy"); return h("details",{class:"vx-privacy"}, h("summary",null,T("privacyLink")), (Array.isArray(t)?t:[t]).map(p=>h("p",null,p))); }
/* 起昵称并记下同意。后台还是旧版（没有 p_consent 这个参数）时，退回旧的调用方式 */
async function setProfile(nick){
  try{ return await rpc("vx_set_profile",{p_nick:nick,p_learn:cfg.learn,p_consent:true}); }
  catch(e){ if(e.code==="PGRST202"||e.status===404) return await rpc("vx_set_profile",{p_nick:nick,p_learn:cfg.learn}); throw e; }
}
/* 进任何功能前：有昵称、而且同意过隐私说明才往下走。以前起过昵称、还没同意过的，只补一次勾选。 */
async function needProfile(body,then){
  busy(body);
  try{ status=await rpc("vx_status"); }catch(e){ return fail(body,e,()=>needProfile(body,then)); }
  if(status.profile&&status.profile.banned) return body.replaceChildren(h("p",{class:"vx-err"},T("eBanned")));
  const known=status.profile&&status.profile.learn===cfg.learn;
  if(known&&status.profile.consented!==false) return then();
  const inp=h("input",{id:"vxNick",type:"text",maxlength:"20",autocomplete:"off",placeholder:T("nickPh"),value:status.profile?status.profile.nick:""}), msg=h("p",{class:"vx-err"});
  const agree=h("input",{type:"checkbox",id:"vxAgree"});
  const go=async()=>{ const v=inp.value.trim(); if(!v){ msg.textContent=T("nickNeed"); return; } if(!agree.checked){ msg.textContent=T("consentNeed"); return; } busy(body);
    try{ status=await setProfile(v); if(!known) cfg.ev("vx-join"); cfg.ev("vx-consent"); then(); }catch(e){ fail(body,e,()=>needProfile(body,then)); } };
  inp.addEventListener("keydown",e=>{ if(e.key==="Enter") go(); });
  body.replaceChildren(h("p",null,known?T("consentAgain"):T("intro")), h("ul",{class:"vx-rules"},[T("rule1"),T("rule2"),T("rule3")].map(x=>h("li",null,x))), privacyBox(),
    known?null:h("label",{for:"vxNick",class:"vx-muted"},T("nickLabel")), known?null:inp,
    h("label",{class:"vx-agree",for:"vxAgree"}, agree, h("span",null,T("consent"))), msg, h("button",{class:"btn pri",type:"button",onclick:go},T("nickGo")));
}

/* 发一条求纠音 */
function ask(item){
  cfg.ev("vx-ask",true);
  const body=sheet(T("askTitle"));
  needProfile(body,()=>{
    if(status.clips_left<=0) return body.replaceChildren(h("p",{class:"vx-err"},T("eLimit")));
    const send=h("button",{class:"btn pri",type:"button",disabled:true},T("send")), msg=h("p",{class:"vx-err"});
    const r=recorder(b=>{ send.disabled=!b; });
    send.onclick=async()=>{ const blob=r.blob(); if(!blob) return; send.disabled=true; send.textContent=T("sending"); msg.textContent="";
      let path=null;
      try{ path=await upload(blob); await rpc("vx_post_clip",{p_learn:cfg.learn,p_lesson:item.lesson||"",p_phrase:item.phrase,p_gloss:item.gloss||"",p_path:path}); cfg.ev("vx-sent");
        const wait=h("p",{class:"vx-wait"},T("loading"));
        body.replaceChildren(h("p",{class:"vx-ok"},T("sent")), wait, h("p",{class:"vx-muted"},T("sentHint")), h("button",{class:"btn pri",type:"button",onclick:close},T("ok")));
        /* 一般多久有人回：最近两周有 3 条以上被回过才报时间，不然如实说可能要等 */
        pub().then(c=>{ const m=c&&c[cfg.learn], w=m&&m.replied>=3?waitText(m.median_min):null; wait.textContent=w?T("waitTypical").replace("{t}",w):T("waitUnknown"); })
          .catch(()=>{ wait.textContent=T("waitUnknown"); }); }
      catch(e){ if(path) remove(path); msg.textContent=errText(e); send.disabled=false; send.textContent=T("send"); } };
    body.replaceChildren(h("div",{class:"vx-phrase"}, h("b",{lang:cfg.learn==="vi"?"vi":"zh-CN","data-raw":""},item.phrase), h("span",null,item.gloss||"")),
      h("p",{class:"vx-muted"},T("askHint").replace("{n}",status.clips_left)), r.el, send, msg);
  });
}

/* 我发出去的，和收到的回复 */
function mine(){
  const body=sheet(T("mineTitle"));
  needProfile(body,async function show(){
    busy(body); let list; try{ list=await rpc("vx_mine"); }catch(e){ return fail(body,e,show); }
    const foot=h("div",{class:"vx-foot"}, privacyBox(), h("button",{class:"btn vx-quiet",type:"button",onclick:()=>deleteMe(body)},T("delMe")));
    if(!list.length) return body.replaceChildren(h("p",{class:"vx-muted"},T("mineEmpty")), foot);
    body.replaceChildren(...list.map(c=>{
      const box=h("div",{class:"vx-card"}, h("div",{class:"vx-phrase"}, h("b",{lang:cfg.learn==="vi"?"vi":"zh-CN","data-raw":""},c.phrase), h("span",null,c.gloss||"")),
        h("div",{class:"vx-row"}, playBtn(T("myRec"),c.path), h("button",{class:"btn vx-quiet",type:"button",onclick:async e=>{ e.currentTarget.disabled=true; try{ const r=await rpc("vx_delete_clip",{p_clip:c.id}); if(r&&r.path) remove(r.path); box.remove(); }catch(x){ e.currentTarget.disabled=false; } }},T("del"))),
        c.hidden?h("p",{class:"vx-err"},T("hiddenNote")):null,
        c.replies.length?c.replies.map(r=>{ const row=h("div",{class:"vx-reply"},
            h("span",{class:"vx-badge "+r.verdict},r.verdict==="ok"?T("vOk"):T("vAgain")), h("span",{class:"vx-muted"},r.nick+(r.seen?"":" · "+T("new"))),
            playBtn(T("hear"),r.path,"pri"),
            h("button",{class:"btn vx-quiet",type:"button",onclick:async e=>{ e.currentTarget.disabled=true; try{ await rpc("vx_report",{p_kind:"reply",p_target:r.id}); cfg.ev("vx-report"); row.replaceChildren(h("span",{class:"vx-muted"},T("reported"))); }catch(x){ e.currentTarget.disabled=false; } }},T("report")));
          return row; })
        :h("p",{class:"vx-muted"},T("noReply")));
      if(c.replies.some(r=>!r.seen)) rpc("vx_seen",{p_clip:c.id}).catch(()=>{});
      return box; }), foot);
  });
}
/* 删除我的全部数据：后台删掉昵称、录音记录和匿名账号，再用这次的登录把存储里的文件删掉，最后忘掉本机的登录。
   删文件时直接用手上的登录，不走 session()：账号已经删了，刷新登录会失败，失败后又会新建一个匿名账号。 */
function deleteMe(body){
  const yes=h("button",{class:"btn vx-danger",type:"button",onclick:async()=>{
    busy(body);
    try{
      const r=await rpc("vx_delete_me"), paths=(r&&r.paths)||[], tok=sess&&sess.access;
      if(paths.length&&tok){
        const hd={apikey:KEY,Authorization:"Bearer "+tok};
        let ok=false; try{ ok=(await fetch(URL_+"/storage/v1/object/voice",{method:"DELETE",headers:Object.assign({"Content-Type":"application/json"},hd),body:JSON.stringify({prefixes:paths})})).ok; }catch(e){}
        if(!ok) for(const p of paths){ try{ await fetch(URL_+"/storage/v1/object/voice/"+p,{method:"DELETE",headers:hd}); }catch(e){} }
      }
      cfg.ev("vx-delete-me");
      sess=null; status=null; try{ localStorage.removeItem(STORE); }catch(e){}
      for(const u of blobs.values()) try{ URL.revokeObjectURL(u); }catch(e){}
      blobs.clear();
      body.replaceChildren(h("p",{class:"vx-ok"},T("delMeDone")), h("button",{class:"btn pri",type:"button",onclick:close},T("ok")));
    }catch(e){ fail(body,e,()=>deleteMe(body)); }
  }},T("delMeYes"));
  body.replaceChildren(h("p",null,T("delMeAsk")), h("div",{class:"vx-row"}, yes, h("button",{class:"btn",type:"button",onclick:mine},T("delMeNo"))));
}

/* 帮对面的人纠音 */
function help(){
  cfg.ev("vx-help",true);
  const body=sheet(T("helpTitle"));
  needProfile(body,async function next(){
    busy(body); let q; try{ q=await rpc("vx_queue"); }catch(e){ return fail(body,e,next); }
    if(!q.length) return body.replaceChildren(h("p",{class:"vx-muted"},T("helpEmpty")), h("button",{class:"btn pri",type:"button",onclick:close},T("ok")));
    if(status.replies_left<=0) return body.replaceChildren(h("p",{class:"vx-err"},T("eLimit")));
    const c=q[0], msg=h("p",{class:"vx-err"}); let verdict=null;
    const vb=k=>h("button",{class:"btn vx-v",type:"button","aria-pressed":"false",onclick:e=>{ verdict=k; body.querySelectorAll(".vx-v").forEach(b=>b.setAttribute("aria-pressed",String(b===e.currentTarget))); check(); }},k==="ok"?T("vOk"):T("vAgain"));
    const send=h("button",{class:"btn pri",type:"button",disabled:true},T("sendReply")), r=recorder(()=>check());
    function check(){ send.disabled=!(verdict&&r.blob()); }
    send.onclick=async()=>{ send.disabled=true; send.textContent=T("sending"); let path=null;
      try{ path=await upload(r.blob()); await rpc("vx_post_reply",{p_clip:c.id,p_path:path,p_verdict:verdict}); cfg.ev("vx-replied"); status.replies_left--; next(); }
      catch(e){ if(path) remove(path); if(e.code==="P0007"||e.code==="23505") return next(); msg.textContent=errText(e); send.disabled=false; send.textContent=T("sendReply"); } };
    body.replaceChildren(h("p",{class:"vx-muted"},T("helpFrom").replace("{nick}",c.nick).replace("{n}",q.length)),
      h("div",{class:"vx-phrase"}, h("b",{lang:cfg.learn==="vi"?"zh-CN":"vi","data-raw":""},c.phrase), h("span",null,c.gloss||"")),
      playBtn(T("hearLearner"),c.path,"pri"),
      h("p",{class:"vx-step"},T("step1")), h("div",{class:"vx-row"},vb("ok"),vb("again")),
      h("p",{class:"vx-step"},T("step2")), r.el, send, msg,
      h("div",{class:"vx-row"}, h("button",{class:"btn vx-quiet",type:"button",onclick:async()=>{ try{ await rpc("vx_report",{p_kind:"clip",p_target:c.id}); cfg.ev("vx-report"); }catch(e){} next(); }},T("reportSkip"))));
  });
}

/* 首页上的卡片。没用过这个功能的人不登录，只显示说明和两个按钮。 */
function homeCard(){
  const sub=h("span",null,T("cardSub")), card=h("div",{class:"review vx-home"}, h("div",{class:"t"}, h("b",null,T("cardTitle")), sub),
    h("button",{class:"btn pri",type:"button",onclick:help},T("cardHelp")), h("button",{class:"btn",type:"button",onclick:mine},T("cardMine")));
  cards=cards.filter(c=>c.card.isConnected).concat([{card,sub}]); setTimeout(refreshCards,0); return card;
}
async function refreshCards(){
  cards=cards.filter(c=>c.card.isConnected); if(!cards.length) return;
  if(load()){
    try{ status=await rpc("vx_status"); }catch(e){ status=null; }
    if(status&&status.profile){
      for(const c of cards){ c.sub.textContent=T("cardCounts").replace("{new}",status.unseen).replace("{wait}",status.waiting); c.card.classList.toggle("on",status.unseen>0||status.waiting>0); }
      return;
    }
  }
  /* 没用过这个功能的人：不登录，只看公开的数字（对面应用的人发的、还在等人听的） */
  let c; try{ c=await pub(); }catch(e){ return; }
  const o=c&&c[other()], n=o?(o.unanswered||o.open||0):0;
  if(n>0) for(const x of cards){ x.sub.textContent=T("cardPublic").replace("{n}",n); x.card.classList.add("on"); }
}
function askButton(item){ return h("button",{class:"btn vx-ask",type:"button",onclick:()=>ask(item)},T("askBtn")); }

const CSS=`
.vx-wrap{position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.45);display:flex;align-items:flex-end;justify-content:center}
.vx-sheet{background:var(--surface,#fff);color:var(--ink,#111);width:100%;max-width:560px;max-height:88vh;overflow:auto;border-radius:16px 16px 0 0;padding:14px 16px calc(18px + env(safe-area-inset-bottom));display:flex;flex-direction:column;gap:12px}
@media (min-width:700px){.vx-wrap{align-items:center}.vx-sheet{border-radius:16px}}
.vx-head{display:flex;align-items:center;justify-content:space-between;gap:12px;position:sticky;top:-14px;background:inherit;padding:6px 0;font-size:17px}
.vx-body{display:flex;flex-direction:column;gap:12px;align-items:flex-start}
.vx-body>p{margin:0}.vx-body input{width:100%;padding:10px 12px;border:1px solid var(--line,#ccc);border-radius:10px;background:var(--bg,#fff);color:inherit;font:inherit}
.vx-muted{color:var(--muted,#666);font-size:14px}.vx-err{color:var(--bad,#c0392b);font-size:14px;margin:0}.vx-err:empty{display:none}.vx-ok{color:var(--good,#1a7f45);font-weight:600}
.vx-rules{margin:0;padding-left:18px;color:var(--muted,#666);font-size:14px}
.vx-phrase{display:flex;flex-direction:column;gap:2px;align-self:stretch;border:1px solid var(--line,#ddd);border-radius:12px;padding:12px;background:var(--bg,#fafafa)}
.vx-phrase b{font-size:22px;line-height:1.35}.vx-phrase span{color:var(--muted,#666);font-size:14px}
.vx-rec,.vx-row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
.vx-time{font-variant-numeric:tabular-nums;color:var(--bad,#c0392b);font-weight:600}
.vx-stop{background:var(--bad,#c0392b)!important}
.vx-step{font-weight:600}
.vx-v[aria-pressed="true"]{background:var(--accent,#246);color:var(--accent-ink,#fff);border-color:transparent}
.vx-card{align-self:stretch;border:1px solid var(--line,#ddd);border-radius:12px;padding:12px;display:flex;flex-direction:column;gap:10px}
.vx-card .vx-phrase{border:0;padding:0;background:none}.vx-card .vx-phrase b{font-size:18px}
.vx-reply{display:flex;flex-wrap:wrap;gap:8px;align-items:center;border-top:1px dashed var(--line,#ddd);padding-top:10px}
.vx-badge{font-size:13px;font-weight:600;padding:2px 10px;border-radius:999px;color:#fff;background:var(--good,#1a7f45)}.vx-badge.again{background:var(--warn,#b26a00)}
.vx-quiet{border-color:transparent!important;background:none!important;color:var(--muted,#666)!important;text-decoration:underline;min-height:34px}
.btn[disabled]{opacity:.5}
.vx-body input[type=checkbox]{width:auto;padding:0;margin:3px 0 0;flex:none;accent-color:var(--accent,#246)}
.vx-agree{display:flex;gap:8px;align-items:flex-start;font-size:14px}
.vx-privacy{align-self:stretch;font-size:13.5px;color:var(--muted,#666)}.vx-privacy summary{cursor:pointer;color:var(--accent,#246);font-weight:600}.vx-privacy p{margin:6px 0 0}
.vx-wait{margin:0;font-weight:600}
.vx-foot{align-self:stretch;border-top:1px solid var(--line,#ddd);padding-top:10px;display:flex;flex-direction:column;gap:8px;align-items:flex-start}
.vx-danger{background:var(--bad,#c0392b)!important;color:#fff!important;border-color:transparent!important;font-weight:600}`;
function init(c){ cfg=Object.assign(cfg,c); if(!document.getElementById("vxCss")) document.head.append(h("style",{id:"vxCss"},CSS)); load(); }
window.VX={init,askButton,homeCard,ask,mine,help,_rpc:rpc,_pub:pub};
})();
