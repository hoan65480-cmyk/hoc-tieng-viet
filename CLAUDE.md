# 越南语起步（hoc-tieng-viet）

单文件应用，全部在 `index.html`。`main` 分支即线上（GitHub Pages），推送即发布，所以改动先在分支上做，让用户确认后再合并。

- 改了 `index.html` 里任何中文后，运行 `python3 tools/build_zh_tw.py` 重新生成繁体对照表（需要 `pip install opencc-python-reimplemented`），并检查它打印的整词替换有没有错字，错的加进脚本里的 `FIXES`。
- 课文和界面一律用简体写，不要手写繁体。不该被转换的文字放在带 `data-raw` 属性的元素里。
- 新课要不要进学习路线，看 `TRACKS`。场景课尽量配一段情景对话（`DIALOGS`），句子优先用本课教过的，用河内说法。
- 用户不写代码，说明改动时讲效果，不讲实现。
