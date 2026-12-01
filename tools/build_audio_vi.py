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
同一句话每次合成会略有不同，所以固定了随机种子；个别句子读错（漏字、重复）时在 RESEED 里给它换一个种子重录。
包的格式和 tieng-trung 一样：每课一个包（audio/f/greet.mp3），就是一段段 mp3 首尾相接；
每个声音一份目录 audio/f/index.json：{包名: {条目: [位置, 长度]}}。
"""
import hashlib, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "audio")
VOICES = {"f": "ngoc_huyen", "m": "gia_bao"}
SPEED = 0.95
SEED = 1
RESEED = {   # {(声音, 条目): 种子}。用默认种子录出来漏字或读错、换种子后语音识别能一字不差听回来的条目（2026-12-01 逐条回听的结果）
    ("f", "Tôi tên là Minh"): 2,
    ("f", "một trăm"): 3,
    ("f", "năm mươi nghìn"): 2,
    ("f", "Ba trăm nghìn."): 2,
    ("f", "Hai trăm nghìn được không?"): 4,
    ("f", "Vâng, anh đợi một chút ạ."): 2,
    ("f", "Em ơi, tính tiền nhé."): 2,
    ("f", "Rẽ phải"): 2,
    ("f", "Xa quá"): 2,
    ("f", "Vâng. Anh đi sân bay Nội Bài ạ?"): 2,
    ("f", "Tôi thích"): 2,
    ("f", "giá buôn"): 2,
    ("f", "Giá tốt nhất là bao nhiêu?"): 2,
    ("f", "nhà mạng"): 2,
    ("f", "Gửi ở bảo vệ giúp tôi"): 2,
    ("f", "hai mươi tư"): 2,
    ("f", "màu trắng"): 2,
    ("f", "mũ bảo hiểm"): 2,
    ("f", "nạp tiền"): 2,
    ("f", "Hết pin rồi"): 2,
    ("f", "tiền Việt"): 2,
    ("f", "văn phòng"): 2,
    ("f", "thịt gà"): 2,
    ("f", "Đừng cắt ngắn quá"): 2,
    ("f", "Wifi không vào được"): 2,
    ("f", "xuất cảnh"): 2,
    ("f", "cửa khẩu"): 2,
    ("m", "Tôi tên là Minh"): 2,
    ("m", "Rất vui được gặp bạn"): 2,
    ("m", "Tính tiền nhé"): 2,
    ("m", "Em ơi, tính tiền nhé."): 4,
    ("m", "Của anh chín mươi nghìn ạ."): 5,
    ("m", "Bao xa?"): 2,
    ("m", "Đây là vợ tôi"): 2,
    ("m", "Đi uống cà phê không?"): 2,
    ("m", "Tôi bị ốm"): 2,
    ("m", "Tôi bị mất điện thoại"): 2,
    ("m", "Tôi thích"): 2,
    ("m", "Gửi cho tôi báo giá"): 2,
    ("m", "Tôi muốn đăng ký gói data"): 2,
    ("m", "Đổi cái khác được không?"): 2,
    ("m", "ba lăm"): 5,
    ("m", "Không đắt lắm"): 2,
    ("m", "Nhớ mang ô"): 2,
    ("m", "Cho tôi một vé đi Đà Nẵng"): 2,
    ("m", "Gửi vị trí cho tôi"): 2,
    ("m", "Tôi sẽ nhắn tin cho bạn"): 3,
    ("m", "Tỷ giá hôm nay bao nhiêu?"): 2,
    ("m", "Ngày mai chuyển vào được."): 2,
    ("m", "Tôi đến muộn một chút"): 2,
    ("m", "Cho tôi nửa cân"): 2,
    ("m", "Chỉ tỉa thôi"): 3,
    ("m", "Màn hình bị vỡ"): 2,
    ("m", "Lâu rồi không gặp"): 2,
    ("m", "Tôi muốn gia hạn visa"): 2,
}
# 编码和 tieng-trung 一致：48kHz、固定码率、不写 Xing 头（低采样率的 mp3 在 iPhone 上会变形）。
ENC = ["-ac", "1", "-ar", "48000", "-c:a", "libmp3lame", "-b:a", "48k", "-write_xing", "0", "-id3v2_version", "0", "-write_id3v1", "0"]
TRIM = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse,apad=pad_dur=0.06"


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
            seed = RESEED.get((v, key), SEED)
            # 文件名用“声音 + 文字 + 语速 + 种子”的摘要：同样的东西只录一次，改了任何一项自然会重录
            stem = os.path.join(cache, v, hashlib.sha1(("%s|%s|%s|%s" % (name, text, SPEED, seed)).encode("utf-8")).hexdigest()[:16])
            if not os.path.exists(stem + ".wav"):
                import numpy as np, soundfile as sf
                if tts is None:
                    from korvatts import TTS
                    tts = TTS(assets_dir=model)
                x, _ = tts.synthesize(text, voice=name, lang="vi", speed=SPEED, seed=seed)
                x = np.asarray(x, dtype=np.float32).reshape(-1)
                peak = float(np.abs(x).max()) or 1.0
                sf.write(stem + ".tmp.wav", x * (0.7 / peak), tts.sample_rate); os.rename(stem + ".tmp.wav", stem + ".wav")
                if n % 25 == 0: print("%s %d/%d" % (v, n, len(jobs)), flush=True)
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
        for name_ in os.listdir(os.path.join(OUT, v)):          # 删掉已经没有对应课程的旧包
            if name_ != "index.json" and name_[:-4] not in packs: os.remove(os.path.join(OUT, v, name_))
        print("%s：%d 段，%d 个包，共 %.1f MB" % (v, len(jobs), len(packs), total / 1e6), flush=True)


if __name__ == "__main__":
    main()
