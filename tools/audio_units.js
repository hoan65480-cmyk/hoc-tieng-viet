// 列出 tieng-trung 里所有要录音的句子和拼读单字，写成 units.json。由 tools/build_audio.py 调用，不用单独运行。
// 规则必须和 index.html 里的 PACK_OF、charPack、spellParts 保持一致。
const fs=require("fs"); const html=fs.readFileSync(require("path").join(__dirname,"..","tieng-trung","index.html"),"utf8");
const src=html.slice(html.indexOf("<script>")+8, html.indexOf("/* ============ Công cụ nhỏ"));
const o=new Function(src.replace('"use strict";','')+";return {RAW_LESSONS,RAW_DIALOGS};")();
const isHan=c=>/[一-鿿]/.test(c);
const tone0=JSON.parse(html.match(/const TONE0=(\{.*?\});/)[1]);
const py=new Function(html.slice(html.indexOf("/* PINYIN:BEGIN */"), html.indexOf("/* PINYIN:END */"))+";return {pyParts,pyPack};")();
const sent={}, human={};   // 句子 -> {pack, text}；真人拼读片段名 -> 包名
function addChars(zh,pinyin){ const C=[...zh].filter(isHan), S=pinyin.trim().split(/\s+/);
  C.forEach((c,i)=>{ for(const name of py.pyParts(S[i],c,tone0).clips) human[name]=py.pyPack(name); }); }
for(const l of o.RAW_LESSONS){
  if(l.start) continue;   // 起步课的句子都在后面的课里，不单独录
  for(const it of l.items){ if(!sent[it[0]]) sent[it[0]]={pack:l.id,text:it[0]}; addChars(it[0],it[1]); }
  const d=o.RAW_DIALOGS[l.id]; if(d) for(const ln of d.lines){ if(!sent[ln[1]]) sent[ln[1]]={pack:l.id,text:ln[1]}; addChars(ln[1],ln[2]); }
}
fs.writeFileSync(process.argv[2]||"units.json",JSON.stringify({sent,human}));
console.log(Object.keys(sent).length,"sentences",Object.keys(human).length,"human clips");
