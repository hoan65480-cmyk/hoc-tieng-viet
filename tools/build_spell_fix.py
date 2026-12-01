#!/usr/bin/env python3
"""重新生成 tieng-trung/index.html 里的 SPELL_FIX（SPELL:BEGIN 到 SPELL:END 之间那一行）。

「拼读」会把句子一个字一个字单独读出来。多音字单独读时，手机会按最常见的读音读，
和句子里的读音不一样（组长的 长 会读成 cháng，请假的 假 会读成 jiǎ）。
这张表给这些字各找一个读音唯一的常用同音字，拼读时让手机读那个同音字，屏幕上显示的字不变。
找不到合适同音字的（便宜的 便），值是空串，拼读时和后一个字连在一起读。

什么时候运行：改了课文或对话里的汉字、拼音之后。
怎么运行：pip install pypinyin，然后 python3 tools/build_spell_fix.py
运行完再跑一次 python3 tools/build_zh_tw.py tieng-trung/index.html
"""
import io, json, os, re, subprocess, sys
from pypinyin import pinyin, Style

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "tieng-trung", "index.html")
BEGIN, END = "/* SPELL:BEGIN */", "/* SPELL:END */"
# 日常真正有两种以上读音的常用字。只处理这些字：pypinyin 把生僻读音也算进去，几乎每个字都成了“多音字”。
POLY = set("长假便重行处兴舍喂干还觉得为好要数少都了着地乐调差教空相发只种当更难分背中传藏朝称冲担倒弹降解累量落没闷泡强曲圈散扇省盛似宿挑吐系鲜应载涨正转钻")
TONE = re.compile("[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜ]")

def pairs(src):
    """课文和对话里所有的（汉字串, 拼音）。"""
    out = []
    for m in re.finditer(r'\["([^"]*[一-鿿][^"]*)","([a-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜü ]+)"', src):
        out.append((m.group(1), m.group(2)))
    return out

def main():
    src = io.open(PATH, encoding="utf-8").read()
    head, rest = src.split(BEGIN); _, tail = rest.split(END)
    common = [bytes([a, b]).decode("gb2312", "ignore") for a in range(0xB0, 0xD8) for b in range(0xA1, 0xFF)]
    common = [c for c in common if c]
    fix = {}
    for zh, py in pairs(head + tail):
        ch = [c for c in zh if "一" <= c <= "鿿"]; sy = py.split()
        if len(ch) != len(sy): continue
        for c, s in zip(ch, sy):
            if not TONE.search(s) or c in "一不": continue      # 轻声和 一、不 的变调照原字读
            if c not in POLY: continue
            ref = pinyin(c, style=Style.TONE, heteronym=True)[0]
            pick = next((k for k in common if k != c and pinyin(k, style=Style.TONE, heteronym=True)[0] == [s]), None)
            if pick: fix[c + s] = pick
            elif ref[0] != s: fix[c + s] = ""                    # 没有合适的同音字：空串表示“和后一个字连在一起读”
    # TONE0：轻声字的本调。拼读用的真人录音没有轻声，轻声字按本调读（个 gè、子 zǐ、们 mén）。
    tone0 = {}
    marks = {"ā":1,"ē":1,"ī":1,"ō":1,"ū":1,"ǖ":1,"á":2,"é":2,"í":2,"ó":2,"ú":2,"ǘ":2,"ǎ":3,"ě":3,"ǐ":3,"ǒ":3,"ǔ":3,"ǚ":3,"à":4,"è":4,"ì":4,"ò":4,"ù":4,"ǜ":4}
    plain = lambda x: "".join({"ā":"a","á":"a","ǎ":"a","à":"a","ē":"e","é":"e","ě":"e","è":"e","ī":"i","í":"i","ǐ":"i","ì":"i","ō":"o","ó":"o","ǒ":"o","ò":"o","ū":"u","ú":"u","ǔ":"u","ù":"u","ǖ":"ü","ǘ":"ü","ǚ":"ü","ǜ":"ü"}.get(k, k) for k in x)
    for zh, py in pairs(head + tail):
        ch = [c for c in zh if "\u4e00" <= c <= "\u9fff"]; sy = py.split()
        if len(ch) != len(sy): continue
        for c, s in zip(ch, sy):
            if TONE.search(s) or c in tone0: continue
            for r in pinyin(c, style=Style.TONE, heteronym=True)[0]:      # 找和轻声读音同音节、带调的那个读音
                if plain(r) == s and TONE.search(r):
                    tone0[c] = next(marks[k] for k in r if k in marks); break
    src2 = head + BEGIN + "\n@@\n" + END + tail
    h2, r2 = src2.split("/* TONE0:BEGIN */"); _, t2 = r2.split("/* TONE0:END */")
    src2 = h2 + "/* TONE0:BEGIN */\nconst TONE0=" + json.dumps(tone0, ensure_ascii=False, separators=(",", ":")) + ";\n/* TONE0:END */" + t2
    head, tail = src2.split(BEGIN + "\n@@\n" + END)
    print("轻声字本调：", tone0)
    table = "const SPELL_FIX=" + json.dumps(fix, ensure_ascii=False, separators=(",", ":")) + ";"
    io.open(PATH, "w", encoding="utf-8").write(head + BEGIN + "\n" + table + "\n" + END + tail)
    for k, v in sorted(fix.items()): print("  %s -> %s" % (k, v))

if __name__ == "__main__":
    main()
