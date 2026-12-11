"""最佳实践 1：先把人声做干净，再加 BGM。
把变体的逐句配音按时间线排成一整条 → 每句首尾 8 ms 淡入淡出（防接缝爆音）→ demucs 只取人声（去掉克隆带进来的背景）
→ 降噪 → 停顿处轻门限 → 响度标准化 −11 LUFS / 真峰值 −1.5 → +2.5 dB → 限幅 −1.5 dB。
产出 build/vo_<name>_master.wav，并打印残留与削波检查。
用法：python3 tools/clean_voice.py specs/v2.json   （须在 spec_variant 之后、spec_audio 之前跑）"""
import json, sys, os, subprocess, numpy as np, soundfile as sf
S = json.load(open(sys.argv[1])); name = S["name"]; T = S["canvas"]["duration"]; SR = 44100; F = int(0.008 * SR)
work = f"audio/vo_clean/{name}"; os.makedirs(work, exist_ok=True)
buf = np.zeros(int(T * SR) + SR)
for a in S["audio"]:
    if not a["id"].startswith("vo") or a["id"] == "vo": continue
    y, s = sf.read(S["media_src"][a["src"]]); assert s == SR, s
    y = (y if y.ndim == 1 else y.mean(1))[int(round(a.get("media_start", 0) * SR)):].copy()
    if "duration" in a: y = y[:int(a["duration"] * SR)]
    y[:F] *= np.linspace(0, 1, F); y[-F:] *= np.linspace(1, 0, F)
    i = int(round(a["start"] * SR)); buf[i:i + len(y)] += y
line = f"{work}/line.wav"; sf.write(line, buf[:int(T * SR)], SR)
subprocess.run(["demucs", "-n", "htdemucs_ft", "--two-stems", "vocals", "-o", f"{work}/sep", line], check=True, capture_output=True)
out = f"build/vo_{name}_master.wav"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{work}/sep/htdemucs_ft/line/vocals.wav", "-ac", "1", "-af",
    "highpass=f=70,afftdn=nr=12:nf=-50:tn=1,agate=threshold=0.008:ratio=3:range=0.06:attack=5:release=120,"
    "loudnorm=I=-11:TP=-1.5:LRA=7,volume=2.5dB,alimiter=limit=0.84:attack=2:release=50:level=disabled", "-ar", str(SR), out], check=True)
db = lambda x: 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-12)
v = sf.read(f"{work}/sep/htdemucs_ft/line/vocals.wav")[0].mean(1); m = sf.read(f"{work}/sep/htdemucs_ft/line/no_vocals.wav")[0].mean(1)
o = sf.read(out)[0]
print(f"{name}: background removed from clone {db(m) - db(v):.1f} dB rel | master peak {20*np.log10(np.abs(o).max()):.1f} dBFS | clipped {(np.abs(o) > 0.98).sum()}")
