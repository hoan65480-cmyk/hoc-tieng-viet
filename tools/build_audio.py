#!/usr/bin/env python3
"""给 tieng-trung 录音：把课文、对话里的每一句和拼读用的单字，用男女两个声音合成出来，打包放进 tieng-trung/audio/。

什么时候运行：改了 tieng-trung/index.html 里课文或对话的汉字之后（先跑 build_spell_fix.py）。只会补录新增或改过的句子。

准备（只需一次）：
    pip install sherpa-onnx soundfile        还需要系统里有 ffmpeg 和 node
    下载语音模型并解压（约 400MB，Kokoro，Apache 2.0 许可，可商用）：
    https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2

怎么运行：
    python3 tools/build_audio.py 模型目录 [缓存目录]
缓存目录存放合成出来的原始录音（默认 tools/.audio_cache，不进仓库），留着下次就不用重录。

声音：女声是模型里的 30 号，男声是 100 号，语速 0.88。这是用户试听后选定的，换声音要先让用户听样音。
包的格式：每课一个包（audio/f/greet.mp3），就是一段段 mp3 首尾相接；拼读单字分成 c0 到 c7 八个包。
每个声音一份目录 audio/f/index.json：{包名: {句子: [位置, 长度]}}。
"""
import hashlib, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tieng-trung", "audio")
VOICES = {"f": 30, "m": 100}
SPEED = 0.88
TRIM = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=0.06"


def main():
    model = sys.argv[1]
    cache = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "tools", ".audio_cache")
    os.makedirs(cache, exist_ok=True)
    units_path = os.path.join(cache, "units.json")
    subprocess.run(["node", os.path.join(ROOT, "tools", "audio_units.js"), units_path], check=True)
    u = json.load(open(units_path, encoding="utf-8"))
    jobs = [(k, x["pack"], x["text"]) for grp in ("sent", "chars") for k, x in u[grp].items()]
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
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", stem + ".wav", "-af", TRIM, "-ac", "1", "-ar", "24000",
                                "-c:a", "libmp3lame", "-b:a", "40k", stem + ".tmp.mp3"], check=True)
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
