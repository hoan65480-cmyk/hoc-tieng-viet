#!/usr/bin/env python3
"""给越南语起步（根目录 index.html）准备朗读录音，打包放进 audio/：
  f、m：课文和情景对话里的每一条越南语，用女声、男声各录一遍。

什么时候运行：改了 index.html 里课文或对话的越南语之后。只会补录新增或改过的条目。

准备（只需一次）：
    pip install korvatts soundfile numpy        还需要系统里有 ffmpeg 和 node
    模型是 KorvaTTS（Hugging Face 上的 dogenthq/KorvaTTS，约 380MB，模型和声音都是 Apache 2.0 许可，可商用）。
    下载 onnx/ 和 voice_styles/ 两个目录到本地一个文件夹：
        python3 -c "from huggingface_hub import snapshot_download; snapshot_download('dogenthq/KorvaTTS', allow_patterns=['onnx/*','voice_styles/*'], local_dir='korva')"

怎么运行：
    python3 tools/build_audio_vi.py 模型目录 [缓存目录]
缓存目录存放合成出来的原始录音（默认 tools/.audio_cache_vi，不进仓库），留着下次就不用重录。两个声音全部重录大约要一个多小时。

声音：女声是 ngoc_huyen，男声是 gia_bao，语速 0.95，这是用户 2026-12-01 试听后选定的（样音里的「女1」「男1」），换声音要先让用户听样音。

这个模型读很短的词（单个音节、两三个字的短语）不稳定，上线当天用户在手机上就听出来了，三种毛病：
  1. 结尾多出一声“咔”。按峰值调音量时，这一声成了最响的地方，真正的读音反而被压得很小。
  2. 整条没出声，或者只出了半个音。
  3. 一个词连读两遍（男声尤其多；语音识别有时只听出一遍，所以单个音节的词一律只留第一段，不靠识别判断）。
所以每条录音都要经过 clean()：去掉首尾孤立的咔声、裁掉静音、按说话部分的响度（不是峰值）统一音量。
之后再按 tempo_for() 把语速拉齐（变速不变调）。
哪一条用哪个随机种子、要不要只留第一遍、要不要换一种写法交给模型，记在 tools/audio_vi_takes.json 里：
    {声音: {条目: [种子, 是否只留第一遍, 写法编号]}}，没列出的条目用默认（种子 1、整段、原文）。
这张表是逐条用越南语语音识别回听挑出来的：能一字不差听回来的那一版才算过。新增或改了条目后，必须同样逐条回听
（清理后的声音前后各垫 0.4 秒静音再识别；单个词如果听成“词 词”就是读了两遍），不过的换种子、换写法，再把结果补进表里。
不要只听整句：出毛病的几乎全是短词。外来词（Zalo、Alô、sim、ship、ATM、QR、Wifi）识别软件写法不同，不靠识别判断。
女声的 mả、đắt、khát 和男声的 mả、thư、trứng 识别软件始终听成近音词（mã、đắc、khác…），用的是有声音且最接近的一版，没法靠机器确认。
包的格式和 tieng-trung 一样：每课一个包（audio/f/greet.mp3），就是一段段 mp3 首尾相接；
每个声音一份目录 audio/f/index.json：{包名: {条目: [位置, 长度]}}。
"""
import hashlib, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "audio")
VOICES = {"f": "ngoc_huyen", "m": "gia_bao"}
SPEED = 0.95
SEED = 1
TAKES = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio_vi_takes.json"), encoding="utf-8"))
VAR = ["{0}", "{0}.", "{0}!", "{0}, {0}.", "{0} {0} {0}."]   # 写法编号：原文、加句号、加叹号、连写两遍、连写三遍（后两种只留第一遍）
CLEAN_VER = "c6"   # clean() 的做法变了就改这个，所有 mp3 会重新生成
# 编码和 tieng-trung 一致：48kHz、固定码率、不写 Xing 头（低采样率的 mp3 在 iPhone 上会变形）。
ENC = ["-ac", "1", "-ar", "48000", "-c:a", "libmp3lame", "-b:a", "48k", "-write_xing", "0", "-id3v2_version", "0", "-write_id3v1", "0"]


def clean(x, sr, first_only=False, target=0.11):
    """去掉首尾孤立的“咔”声（模型在很短的词后面常留一个），裁掉首尾静音，按说话部分的音量（而不是峰值）调到统一响度。
    返回 (处理后的声音, 说话时长秒, 是否去掉过咔声)。说话时长太短说明这条没录出声，要换种子重录。"""
    import numpy as np
    x = np.asarray(x, dtype=np.float32).reshape(-1)
    n = max(1, int(sr * 0.01)); m = len(x) // n
    if m < 3: return x[:0], 0.0, False
    e = np.sqrt((x[:m * n].reshape(m, n) ** 2).mean(axis=1))
    thr = max(0.004, 0.03 * float(e.max()))
    act = e > thr
    segs = []; i = 0                               # 连续的有声段，中间不到 120 毫秒的停顿算同一段
    while i < m:
        if act[i]:
            j = i
            while True:
                k = j + 1
                while k < m and k - j <= 12 and not act[k]: k += 1
                if k < m and act[k] and k - j <= 12: j = k
                else: break
            segs.append([i, j]); i = j + 1
        else: i += 1
    click = False
    while segs and segs[-1][1] - segs[-1][0] < 6 and segs[-1][1] >= m - 8: segs.pop(); click = True   # 结尾的咔声：不到 60 毫秒、贴着文件末尾
    while segs and segs[0][1] - segs[0][0] < 4 and segs[0][0] <= 3: segs.pop(0); click = True                                       # 开头的
    if not segs: return x[:0], 0.0, click
    if first_only:                      # 单个词被读了两遍时只留第一遍（第一段太短就取最长的一段）
        # 取第一段“够长、够响”的：有时正词前面先有一小段很轻的杂声（女声的 xin 就是，结果只留下杂声，听起来像没声音）
        lv = lambda g: float(e[g[0]:g[1] + 1].mean())
        ok = [g for g in segs if g[1] - g[0] >= 8]
        if ok: top = max(lv(g) for g in ok); ok = [g for g in ok if lv(g) >= 0.35 * top]
        segs = [ok[0] if ok else max(segs, key=lambda g: g[1] - g[0])]
    a = max(0, segs[0][0] - 3) * n; b = min(m, segs[-1][1] + 6) * n
    # 句子中间的停顿（逗号、句号处）长短不一，超过 0.22 秒的压到 0.22 秒，不然同样长的句子听起来一快一慢
    parts = []; cur = a
    for g, h in zip(segs, segs[1:]):
        gap = h[0] - g[1] - 1
        if gap > 22:
            cut = (g[1] + 1 + 11) * n
            parts.append(x[cur:cut]); cur = (h[0] - 11) * n
    parts.append(x[cur:b])
    y = np.concatenate(parts).copy(); speech = sum(s[1] - s[0] + 1 for s in segs) * 0.01
    ee = e[segs[0][0]:segs[-1][1] + 1]; lvl = float(np.sqrt((ee[ee > thr] ** 2).mean()))
    g = target / lvl; pk = float(np.abs(y).max()) * g
    if pk > 0.89: g *= 0.89 / pk
    y *= g
    f = min(len(y) // 2, int(sr * 0.008)); ramp = np.linspace(0, 1, f, dtype=np.float32)
    y[:f] *= ramp; y[-f:] *= ramp[::-1]
    return y, speech, click


# 语速：模型每条读得快慢不一（男声整体还比女声快两成），用户听出来后要求统一。
# 按“每个音节平均占多久”（从开口到收尾，扣掉逗号处的停顿）衡量，偏离目标的用 ffmpeg 的 atempo 变速（不变调）拉回来。
# 单个音节本来就有长有短（ít、học 这种塞音结尾的天生短），所以放宽一些。
def tempo_for(key, span):
    n = len(re.sub(r"[^\w\s]", " ", key).split()) or 1
    per = 0.32 if n == 1 else 0.28 if n == 2 else 0.265          # 目标：每个音节多少秒（取自女声的中位数）
    lo, hi = (0.8, 1.25) if n == 1 else (0.93, 1.08)
    commas = len(re.findall(r"[,.?!;:]\s*\S", key))                # 句中的逗号、句号处各留 0.2 秒停顿，不算进语速
    r = max(0.05, span - 0.2 * commas) / (n * per)                # >1 读得慢，<1 读得快
    t = r / hi if r > hi else r / lo if r < lo else 1.0
    return round(min(1.5, max(0.67, t)), 3)


def main():
    model = sys.argv[1]
    cache = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "tools", ".audio_cache_vi")
    os.makedirs(cache, exist_ok=True)
    units_path = os.path.join(cache, "units.json")
    subprocess.run(["node", os.path.join(ROOT, "tools", "audio_units_vi.js"), units_path], check=True)
    u = json.load(open(units_path, encoding="utf-8"))
    jobs = [(k, x["pack"], x["text"]) for k, x in u["sent"].items()]
    tts = None
    for v, name in VOICES.items():
        os.makedirs(os.path.join(cache, v), exist_ok=True)
        packs = {}
        for n, (key, pack, text) in enumerate(jobs):
            seed, first, var = TAKES.get(v, {}).get(key, [SEED, 0, 0])
            spoken = VAR[var].format(text.rstrip(".?!")) if var else text
            # 文件名用“声音 + 实际交给模型的文字 + 语速 + 种子”的摘要：同样的东西只录一次，改了任何一项自然会重录
            stem = os.path.join(cache, v, hashlib.sha1(("%s|%s|%s|%s" % (name, spoken, SPEED, seed)).encode("utf-8")).hexdigest()[:16])
            if not os.path.exists(stem + ".wav"):
                import numpy as np, soundfile as sf
                if tts is None:
                    from korvatts import TTS
                    tts = TTS(assets_dir=model)
                x, _ = tts.synthesize(spoken, voice=name, lang="vi", speed=SPEED, seed=seed)
                x = np.asarray(x, dtype=np.float32).reshape(-1)
                peak = float(np.abs(x).max()) or 1.0
                sf.write(stem + ".tmp.wav", x * (0.7 / peak), tts.sample_rate); os.rename(stem + ".tmp.wav", stem + ".wav")
                if n % 25 == 0: print("%s %d/%d" % (v, n, len(jobs)), flush=True)
            # 单个音节的词一律只留第一段：模型（尤其男声）常把一个词连读两遍，而一个音节中间不会有 0.12 秒以上的停顿
            first = bool(first or var >= 3 or len(key.split()) == 1)
            mp3 = "%s.%s%s.mp3" % (stem, CLEAN_VER, ".first" if first else "")
            if not os.path.exists(mp3):
                import soundfile as sf
                x, sr = sf.read(stem + ".wav", dtype="float32")
                y, speech, _ = clean(x, sr, first_only=first)
                if speech < 0.1: print("注意：%s 的「%s」没录出声，换个种子（见 audio_vi_takes.json）" % (v, key), flush=True)
                sf.write(stem + ".clean.wav", y if len(y) else x, sr)
                t = tempo_for(key, len(y) / sr - 0.09)
                af = ("atempo=%s," % t if t != 1.0 else "") + "apad=pad_dur=0.06"
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", stem + ".clean.wav", "-af", af, *ENC, mp3 + ".tmp.mp3"], check=True)
                os.rename(mp3 + ".tmp.mp3", mp3); os.remove(stem + ".clean.wav")
            stem_mp3 = mp3
            packs.setdefault(pack, []).append((key, open(stem_mp3, "rb").read()))
        os.makedirs(os.path.join(OUT, v), exist_ok=True)
        total, index = 0, {}
        for pack, clips in packs.items():
            idx, off = {}, 0
            for key, data in clips: idx[key] = [off, len(data)]; off += len(data)
            index[pack] = idx
            with open(os.path.join(OUT, v, pack + ".mp3"), "wb") as f:
                for _, data in clips: f.write(data)
            total += off
        with open(os.path.join(OUT, v, "index.json"), "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
        for name_ in os.listdir(os.path.join(OUT, v)):          # 删掉已经没有对应课程的旧包
            if name_ != "index.json" and name_[:-4] not in packs: os.remove(os.path.join(OUT, v, name_))
        print("%s：%d 段，%d 个包，共 %.1f MB" % (v, len(jobs), len(packs), total / 1e6), flush=True)


if __name__ == "__main__":
    main()
