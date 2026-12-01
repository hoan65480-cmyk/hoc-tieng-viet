// 列出 tieng-trung 里所有要录音的句子和拼读单字，写成 units.json。由 tools/build_audio.py 调用，不用单独运行。
// 规则必须和 index.html 里的 PACK_OF、charPack、spellParts 保持一致。
const fs=require("fs"); const html=fs.readFileSync(require("path").join(__dirname,"..","tieng-trung","index.html"),"utf8");
const src=html.slice(html.indexOf("<script>")+8, html.indexOf("/* ============ Công cụ nhỏ"));
const fix=JSON.parse(html.match(/const SPELL_FIX=(\{.*?\});/)[1]);
const o=new Function(src.replace('"use strict";','')+";return {RAW_LESSONS,RAW_DIALOGS};")();
const isHan=c=>/[一-鿿]/.test(c);
const sent={}, chars={};   // key -> {pack, text}
function addChars(zh,py){ const C=[...zh].filter(isHan), S=py.trim().split(/\s+/); if(C.length<2) return;
  for(let i=0;i<C.length;i++){ const f=fix[C[i]+S[i]];
    let key,text; if(f===""&&i+1<C.length){ key=C[i]+C[i+1]+"|"+S[i]+" "+S[i+1]; text=C[i]+C[i+1]; i++; } else { key=C[i]+"|"+S[i]; text=f||C[i]; }
    if(!chars[key]){ let h=0; for(const ch of key) h=(h+ch.codePointAt(0))%8; chars[key]={pack:"c"+h,text}; } } }
for(const l of o.RAW_LESSONS){
  for(const it of l.items){ if(!sent[it[0]]) sent[it[0]]={pack:l.id,text:it[0]}; addChars(it[0],it[1]); }
  const d=o.RAW_DIALOGS[l.id]; if(d) for(const ln of d.lines){ if(!sent[ln[1]]) sent[ln[1]]={pack:l.id,text:ln[1]}; addChars(ln[1],ln[2]); }
}
fs.writeFileSync(process.argv[2]||"units.json",JSON.stringify({sent,chars}));
console.log(Object.keys(sent).length,"sentences",Object.keys(chars).length,"char units");
