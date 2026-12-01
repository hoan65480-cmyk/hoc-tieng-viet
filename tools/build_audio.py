#!/usr/bin/env python3
"""给 tieng-trung 准备声音，打包放进 tieng-trung/audio/：
  f、m：课文和对话里的每一句，用女声、男声两个合成声音录出来。
  h：拼读用的声母、韵母、音节，取自一套真人录音（只有一个女声）。

什么时候运行：改了 tieng-trung/index.html 里课文或对话的汉字之后（先跑 build_spell_fix.py）。只会补录新增或改过的句子。

准备（只需一次）：
    pip install sherpa-onnx soundfile        还需要系统里有 ffmpeg 和 node
    下载语音模型并解压（约 400MB，Kokoro，Apache 2.0 许可，可商用）：
    https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2

    拼读用的真人拼音录音（公共领域声明 Unlicense，约 64MB），克隆下来：
    https://github.com/davinfifield/mp3-chinese-pinyin-sound

怎么运行：
    python3 tools/build_audio.py 模型目录 真人录音目录 [缓存目录]
    真人录音目录写 - 表示这次不重做拼读包。
缓存目录存放合成出来的原始录音（默认 tools/.audio_cache，不进仓库），留着下次就不用重录。

声音：女声是模型里的 30 号，男声是 100 号，语速 0.88。这是用户试听后选定的，换声音要先让用户听样音。
包的格式：每课一个包（audio/f/greet.mp3），就是一段段 mp3 首尾相接；拼读单字分成 c0 到 c7 八个包。
每个声音一份目录 audio/f/index.json：{包名: {句子: [位置, 长度]}}。
拼读包在 audio/h/，分成 p0 到 p3 四个包，目录里的名字是带数字声调的音节（xian1、bo1）。
真人录音里缺的音节（目前只有 xiu1）用合成女声补，见 HUMAN_MISSING。合成声音单独读半个音节很别扭，所以拼读不用合成。
"""
import hashlib, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tieng-trung", "audio")
VOICES = {"f": 30, "m": 100}
SPEED = 0.88
HUMAN_MISSING = {"xiu1": "修"}   # 真人录音里没有的音节 -> 用合成女声读这个字来补
# 编码：48kHz、固定码率 48k、不写 Xing 头。先前用 24kHz 低采样率的 mp3，用户在 iPhone 上听到声音变形；
# 48kHz 固定码率是各种手机兼容性最好的 mp3 格式，不要为了省体积改回低采样率或可变码率。
ENC = ["-ac", "1", "-ar", "48000", "-c:a", "libmp3lame", "-b:a", "48k", "-write_xing", "0", "-id3v2_version", "0", "-write_id3v1", "0"]
TRIM = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=0.06"


def main():
    model = sys.argv[1]
    human_dir = sys.argv[2] if len(sys.argv) > 2 else "-"
    cache = sys.argv[3] if len(sys.argv) > 3 else os.path.join(ROOT, "tools", ".audio_cache")
    os.makedirs(cache, exist_ok=True)
    units_path = os.path.join(cache, "units.json")
    subprocess.run(["node", os.path.join(ROOT, "tools", "audio_units.js"), units_path], check=True)
    u = json.load(open(units_path, encoding="utf-8"))
    jobs = [(k, x["pack"], x["text"]) for k, x in u["sent"].items()]
    tts = None
    for v, sid in VOICES.items():
        os.makedirs(os.path.join(cache, v), exist_ok=True)
        packs = {}
        for key, pack, text in jobs:
            # 文件名用“实际读的文字”的摘要：同一段文字只录一次，文字改了自然会重录
            stem = os.path.join(cache, v, hashlib.sha1(text.encode("utf-8")).hexdigest()[:16])
            if not os.path.exists(stem + ".wav"):
                if tts is None: tts = load(model)
                import soundfile as sf
                a = tts.generate(text, sid=sid, speed=SPEED)
                sf.write(stem + ".tmp.wav", a.samples, a.sample_rate); os.rename(stem + ".tmp.wav", stem + ".wav")
            if not os.path.exists(stem + ".mp3"):
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", stem + ".wav", "-af", TRIM, *ENC, stem + ".tmp.mp3"], check=True)
                os.rename(stem + ".tmp.mp3", stem + ".mp3")
            packs.setdefault(pack, []).append((key, open(stem + ".mp3", "rb").read()))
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
        for name in os.listdir(os.path.join(OUT, v)):          # 删掉已经没有对应课程的旧包
            if name != "index.json" and name[:-4] not in packs or name.endswith(".bin"): os.remove(os.path.join(OUT, v, name))
        print("%s：%d 段，%d 个包，共 %.1f MB" % (v, len(jobs), len(packs), total / 1e6))
    if human_dir != "-": human(u["human"], human_dir, cache, model, tts)


def human(names, src, cache, model, tts):
    """真人拼读片段：去掉首尾静音，把音量拉到和合成声音差不多，重新压成小文件，按包写出。"""
    hc = os.path.join(cache, "h"); os.makedirs(hc, exist_ok=True)
    packs = {}
    for name, pack in sorted(names.items()):
        out = os.path.join(hc, name + ".mp3")
        if not os.path.exists(out):
            wav = os.path.join(src, "mp3", name + ".mp3")
            if not os.path.exists(wav):
                if name not in HUMAN_MISSING: sys.exit("真人录音里没有 %s，请在 HUMAN_MISSING 里给它指定一个同音字" % name)
                if tts is None: tts = load(model)
                import soundfile as sf
                a = tts.generate(HUMAN_MISSING[name], sid=VOICES["f"], speed=SPEED)
                wav = os.path.join(hc, name + ".src.wav"); sf.write(wav, a.samples, a.sample_rate)
            # 先量峰值，再把峰值调到 -6dB 左右
            r = subprocess.run(["ffmpeg", "-i", wav, "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True).stderr
            peak = float(r.split("max_volume:")[1].split("dB")[0])
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-af", "volume=%.1fdB,%s" % (-6 - peak, TRIM), *ENC, out + ".tmp.mp3"], check=True)
            os.rename(out + ".tmp.mp3", out)
        packs.setdefault(pack, []).append((name, open(out, "rb").read()))
    d = os.path.join(OUT, "h"); os.makedirs(d, exist_ok=True)
    index, total = {}, 0
    for pack, clips in packs.items():
        idx, off = {}, 0
        for key, data in clips: idx[key] = [off, len(data)]; off += len(data)
        index[pack] = idx; total += off
        with open(os.path.join(d, pack + ".mp3"), "wb") as f:
            for _, data in clips: f.write(data)
    with open(os.path.join(d, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
    print("h：%d 段，%d 个包，共 %.1f MB" % (len(names), len(packs), total / 1e6))


def load(d):
    import sherpa_onnx
    j = lambda *a: os.path.join(d, *a)
    cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
        model=j("model.onnx"), voices=j("voices.bin"), tokens=j("tokens.txt"), data_dir=j("espeak-ng-data"), dict_dir=j("dict"),
        lexicon=j("lexicon-us-en.txt") + "," + j("lexicon-zh.txt")), num_threads=2, provider="cpu"),
        rule_fsts=",".join(j(x) for x in ("date-zh.fst", "phone-zh.fst", "number-zh.fst")))
    return sherpa_onnx.OfflineTts(cfg)


if __name__ == "__main__":
    main()
