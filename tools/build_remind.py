"""生成「每天提醒我」用的日历文件（.ics）。

两个应用各三个时间：早上 8:00、中午 12:30、晚上 8:00。文件放在 remind/（越南语起步）和 tieng-trung/remind/（学中文）。
用户点首页「今日 5 分钟」里的时间，手机会打开日历，加一个每天重复的 5 分钟日程，到点提醒，日程里的链接打开应用。
时间不带时区（日历规范里的「浮动时间」），所以无论手机在哪个时区，都是当地的 8 点、12 点半、晚上 8 点。
链接带 ?utm_campaign=remind / remind-zh，监控台「推广活动」里能看到从提醒点进来的次数。
改了文字或时间以后重新运行：python3 tools/build_remind.py
"""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://hoan65480-cmyk.github.io/hoc-tieng-viet/"
TIMES = ["0800", "1230", "2000"]
APPS = [
    dict(folder="remind", key="vi", url=SITE + "?utm_campaign=remind",
         title="越南语 5 分钟", desc="复习到期的词，再学一句新句子。点这里打开越南语起步："),
    dict(folder="tieng-trung/remind", key="zh", url=SITE + "tieng-trung/?utm_campaign=remind-zh",
         title="5 phút tiếng Trung", desc="Ôn các câu đến hạn, học thêm một câu mới. Bấm vào đây để mở Tiếng Trung đi làm: "),
]

def esc(s):   # 日历文本里的逗号、分号、反斜杠要转义
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")

def fold(line):   # 每行最多 75 个字节，长的折成多行（下一行以空格开头），不能把一个汉字的字节拆开
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > (75 if not out else 74):
            out.append(cur); cur = b""
        cur += b
    out.append(cur)
    return b"\r\n ".join(out).decode("utf-8")

for a in APPS:
    os.makedirs(os.path.join(ROOT, a["folder"]), exist_ok=True)
    for t in TIMES:
        lines = [
            "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//hoc-tieng-viet//remind//" + a["key"].upper(),
            "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
            "BEGIN:VEVENT",
            f"UID:{a['key']}-{t}@hoan65480-cmyk.github.io",
            "DTSTAMP:20261202T000000Z",
            f"DTSTART:20261203T{t}00",
            "DURATION:PT5M",
            "RRULE:FREQ=DAILY",
            "SUMMARY:" + esc(a["title"]),
            "DESCRIPTION:" + esc(a["desc"] + a["url"]),
            "URL:" + a["url"],
            "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + esc(a["title"]), "TRIGGER:PT0M", "END:VALARM",
            "END:VEVENT", "END:VCALENDAR",
        ]
        p = os.path.join(ROOT, a["folder"], f"{a['key']}-{t}.ics")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write("\r\n".join(fold(x) for x in lines) + "\r\n")
        print(p)
