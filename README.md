# 越南语起步

给中国人的零基础越南语学习应用：声调、字母、日常会话、汉越词，支持手机跟读校对发音。

在线使用：https://hoan65480-cmyk.github.io/hoc-tieng-viet/

这个网址也是「Tiếng Trung đi làm」（越南人学中文）的入口：第一次打开先选要学哪种语言，之后直接进对应的应用，首页底部可以切换。

## 维护说明

整个应用就是 `index.html` 一个文件，推送到 `main` 分支后线上自动更新。

- **改了任何中文之后**（加课、改课文、改界面文案）要重新生成繁体对照表，否则新加的字在繁体模式下仍显示简体：

      pip install opencc-python-reimplemented
      python3 tools/build_zh_tw.py

- **学习路线**：`index.html` 里的 `TRACKS` 决定旅游、生活、生意三条路线各包含哪几课。加了新课想放进某条路线，把课的 `id` 加进去。
- **情景对话**：`index.html` 里的 `DIALOGS`，键是课程 `id`。有对话的课会在课程页出现“情景对话”和“开始演练”。目前七课有：问候、点餐、砍价、打车、住宿、取快递、租房。
- **朗读录音**：课文和对话的每一条越南语都提前录好了女声、男声两份，放在 `audio/`。改了越南语之后运行 `python3 tools/build_audio_vi.py 模型目录` 补录（准备步骤见脚本开头），不补录的条目会退回手机自带语音。
- **使用统计**：`index.html` 里的 `STATS.goat` 填 GoatCounter 站点代号后启用，留空则不统计、不加载外部脚本。记录的事件：
  `dev-new`（这台设备第一次打开两个应用里的任何一页，两个应用合起来每台设备只记一次；从学中文那边记下的是 `zh-dev-new`）、`app-new`（这台设备第一次进入越南语起步，学中文那边是 `zh-app-new`）、
  `day-0 / day-1 / day-2-6 / day-7-13 / day-14-plus`（距第一次打开过了几天，每台设备每天一次）、
  `who-路线`、`inapp-wechat / inapp-other`（在微信或别的应用里打开）、`rate-good / rate-ok / rate-bad-课程id`（学完后的评价，演练是 `dlg-课程id`）、`rec-ok`、`self-ok / self-redo`、`sr-ok / sr-deaf`、`trial`（看到试读页）、`trial-try`（在试读页开口读了）、`dlg-listen`、`dlg-课程id`（开始演练）、`dlg-done-课程id`（演练做完）、`open-课程id`、`done-课程id`、`review`、`drill`、`use-check`、`use-record`、`script-s / script-t`、`voice-f / voice-m`（切换朗读声音）、`entry`（看到入口页）、`pick-vi / pick-zh`（在入口页选了学越南语 / 学中文）。
  自己的设备不想计入：打开一次 `网址#nostats`（`#stats` 恢复）。

## 越南人学中文的版本

`tieng-trung/index.html`：「Tiếng Trung đi làm」，给越南人学上班用的中文（面试、听懂老板、车间、办公室、接待中国客人），越南语界面。合并到 `main` 后的网址：https://hoan65480-cmyk.github.io/hoc-tieng-viet/tieng-trung/

改了里面的汉字后运行 `python3 tools/build_zh_tw.py tieng-trung/index.html`。

## 数据监控台

`stats/index.html`：读 GoatCounter 接口的统计看板，网址是主站后加 `stats/`。「总访客」「新访客」按设备算，同一台设备只算一次（两个应用共用本地存储键 `hoc_dev`）；清掉浏览器数据或换浏览器打开会算成新设备。页面里的 `CUTOVER` 是这套记法上线的日期，这天和以前的日子用旧的 `day-0` 减 `pick-zh` 估算。第一次打开要粘贴一把只读的访问令牌（在 GoatCounter 的 API 页面新建，权限只勾 Read statistics），令牌只存在那台设备的浏览器里。**不要把令牌写进仓库。**

## 互相纠音

`voice/vx.js`（两个应用共用）和 `voice/admin.html`（管理页，网址是主站后加 `voice/admin.html`）。后台是 Supabase，表和规则在 `supabase/schema.sql`。只有语音：发一句课文的录音，对面应用的母语者语音回复。**`sb_secret_` 钥匙和数据库密码不要写进仓库。**
