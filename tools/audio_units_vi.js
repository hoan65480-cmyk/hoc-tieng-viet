// 列出越南语起步（根目录 index.html）里所有要录音的词和句子，写成 units.json。由 tools/build_audio_vi.py 调用，不用单独运行。
// 规则必须和 index.html 里的 PACK_OF 保持一致：每条归到它第一次出现的那一课。
const fs=require("fs"); const html=fs.readFileSync(require("path").join(__dirname,"..","index.html"),"utf8");
const a=html.indexOf("const LESSONS = ["), b=html.indexOf("const TRACKS=");
const o=new Function(html.slice(a,b)+";return {LESSONS,DIALOGS};")();
const sent={};
for(const l of o.LESSONS){
  if(l.start) continue;   // 起步课的句子都在后面的课里，不单独录
  for(const it of l.items) if(!sent[it.vi]) sent[it.vi]={pack:l.id,text:it.vi};
  const d=o.DIALOGS[l.id]; if(d) for(const ln of d.lines) if(!sent[ln[1]]) sent[ln[1]]={pack:l.id,text:ln[1]};
}
fs.writeFileSync(process.argv[2]||"units.json",JSON.stringify({sent}));
console.log(Object.keys(sent).length,"units");
