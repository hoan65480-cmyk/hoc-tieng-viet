#!/usr/bin/env python3
"""重新生成 index.html 里的简转繁对照表（ZH-T:BEGIN 到 ZH-T:END 之间那一行）。

什么时候运行：改了 index.html 里的任何中文之后（加课、改课文、改界面文案）。
怎么运行：
    pip install opencc-python-reimplemented
    python3 tools/build_zh_tw.py                          # 越南语起步（根目录的 index.html）
    python3 tools/build_zh_tw.py tieng-trung/index.html   # 越南人学中文的版本

做法：找出文件里所有连续的中文片段，用 OpenCC 的 s2tw 方案转换。
  c：逐字对照表，只收录本文件用到、且简繁不同的字。
  x：逐字转换结果与 OpenCC 整词转换结果不一致的片段（如 头发→頭髮、干净→乾淨），整段替换。
用 s2tw 而不是 s2twp：只换字形，不换用词。汉越词的注释靠汉字对应读音，
「质量」必须保持「質量」（chất lượng），不能被换成台湾用词「品質」。
"""
import io
import json
import os
import re
import sys

from opencc import OpenCC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, sys.argv[1] if len(sys.argv) > 1 else "index.html")
BEGIN, END = "/* ZH-T:BEGIN */", "/* ZH-T:END */"
RUN = re.compile(r"[\u4e00-\u9fff]+")
# OpenCC 转错或不合台湾日常写法的地方，转换后再按这里改一遍。发现新的错字就加在这里。
FIXES = [("臺", "台"), ("上覆制", "上複製"), ("延籤", "延簽"), ("結束髮生", "結束發生"), ("日曆里", "日曆裡"), ("微信里", "微信裡"), ("天后", "天後")]


# 只对某一个文件生效的修正。tieng-trung 里的 范、征 是人名用字（姓范、名征），繁体仍写 范、征。
FIXES_BY_FILE = {"tieng-trung/index.html": [("範", "范"), ("徵", "征")]}
FIXES = FIXES + FIXES_BY_FILE.get(sys.argv[1] if len(sys.argv) > 1 else "index.html", [])


def convert(cc, s):
    out = cc.convert(s)
    for a, b in FIXES:
        out = out.replace(a, b)
    return out


def main():
    src = io.open(PATH, encoding="utf-8").read()
    if src.count(BEGIN) != 1 or src.count(END) != 1:
        sys.exit("找不到 ZH-T:BEGIN / ZH-T:END 标记")
    head, rest = src.split(BEGIN)
    _, tail = rest.split(END)
    text = head + tail  # 不把旧表自己算进去

    cc = OpenCC("s2tw")
    runs = sorted(set(RUN.findall(text)))
    chars = sorted(set("".join(runs)))
    cmap = {c: convert(cc, c) for c in chars}
    cmap = {c: t for c, t in cmap.items() if t != c and len(t) == 1}

    words = {}
    for r in runs:
        want = convert(cc, r)
        naive = "".join(cmap.get(c, c) for c in r)
        if want != naive and len(want) == len(r):
            words[r] = want

    table = "const ZH_T=" + json.dumps(
        {"c": "".join(c + t for c, t in cmap.items()), "x": words},
        ensure_ascii=False, separators=(",", ":")) + ";"
    io.open(PATH, "w", encoding="utf-8").write(head + BEGIN + "\n" + table + "\n" + END + tail)
    print("中文片段 %d 个，对照字 %d 个，整词替换 %d 个" % (len(runs), len(cmap), len(words)))
    for k, v in sorted(words.items()):
        print("  %s -> %s" % (k, v))


if __name__ == "__main__":
    main()
