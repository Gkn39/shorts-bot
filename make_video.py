import os
import json
import subprocess
import time
import urllib.parse
import requests

scenes, _ = json.JSONDecoder().raw_decode(os.environ["SCENES"].strip())
VOICE = os.environ.get("TTS_VOICE", "en-US-AndrewNeural")
STYLE_SUFFIX = os.environ.get(
    "STYLE_SUFFIX",
    "stylized 3d animation, moody cinematic lighting, expressive character, 9:16 vertical, sharp detail"
)
FPS = 30
W, H = 1080, 1920


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(f):
    out = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", f
    ])
    return max(0.3, float(out))


def srt_time(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h:02}:{m:02}:{s:06.3f}".replace(".", ",")


def split_chunks(text, max_words=4):
    words = text.strip().split()
    if not words:
        return []
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]


def make_voices():
    files = []
    for i, s in enumerate(scenes):
        out = f"a{i}.mp3"
        ok = False
        for _ in range(3):
            r = subprocess.run([
                "edge-tts", "--voice", VOICE,
                "--rate", "+5%",
                "--text", s["text"], "--write-media", out
            ])
            if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 200:
                ok = True
                break
            time.sleep(3)
        if not ok:
            from gtts import gTTS
            gTTS(s["text"], lang="en").save(out)
        files.append(out)
    return files


def get_image(scene, i):
    out = f"img{i}.png"
    src = scene.get("image")
    if src and (src.startswith("http://") or src.startswith("https://")):
        resp = requests.get(src, timeout=30)
        resp.raise_for_status()
        with open(out, "wb") as f:
            f.write(resp.content)
        return out
    if src and os.path.exists(src):
        return src

    prompt = scene.get("prompt") or scene["text"]
    full_prompt = f"{prompt}, {STYLE_SUFFIX}"
    encoded = urllib.parse.quote(full_prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width={W}&height={H}&nologo=true&seed={i + 101}"

    for attempt in range(3):
        try:
            resp = requests.get(url, timeout=60)
            resp.raise_for_status()
            if len(resp.content) > 1000:
                with open(out, "wb") as f:
                    f.write(resp.content)
                return out
        except Exception:
            time.sleep(3 * (attempt + 1))

    raise RuntimeError(f"Sahne {i} için görsel alınamadı.")


def animate_image(img_path, dur, idx, out_clip):
    frames = max(1, int(round(dur * FPS)))
    mode = idx % 3
    if mode == 0:
        zp = (
            f"zoompan=z='min(zoom+0.0012,1.18)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={W}x{H}:fps={FPS}"
        )
    elif mode == 1:
        zp = (
            f"zoompan=z='if(eq(on,1),1.18,max(zoom-0.0012,1.0))':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={W}x{H}:fps={FPS}"
        )
    else:
        zp = (
            f"zoompan=z='1.12':"
            f"x='(iw-iw/zoom)*on/{max(1, frames-1)}':"
            f"y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={W}x{H}:fps={FPS}"
        )

    vf = (
        f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,"
        f"crop={W*2}:{H*2},"
        f"{zp},"
        f"eq=brightness=-0.03:contrast=1.08:saturation=1.05,"
        f"format=yuv420p"
    )
    run([
        "ffmpeg", "-y", "-loop", "1", "-i", img_path,
        "-vf", vf, "-t", str(dur),
        "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
        out_clip
    ])


voices = make_voices()
t = 0.0
sub_idx = 1
srt_entries, clips, auds = [], [], []

for i, s in enumerate(scenes):
    a = voices[i]
    d = duration(a) + 0.1
    img = get_image(s, i)
    c = f"c{i}.mp4"
    animate_image(img, d, i, c)

    pa = f"p{i}.m4a"
    run([
        "ffmpeg", "-y", "-i", a, "-af", "apad", "-t", str(d),
        "-c:a", "aac", "-ar", "44100", "-ac", "2", pa
    ])

    chunks = split_chunks(s["text"], max_words=4)
    if chunks:
        step = d / len(chunks)
        for j, chunk in enumerate(chunks):
            srt_entries.append(
                f"{sub_idx}\n{srt_time(t + j*step)} --> {srt_time(t + (j+1)*step)}\n{chunk}\n"
            )
            sub_idx += 1

    t += d
    clips.append(c)
    auds.append(pa)

with open("subs.srt", "w", encoding="utf-8") as f:
    f.write("\n".join(srt_entries))

with open("v.txt", "w", encoding="utf-8") as f:
    f.write("".join(f"file '{c}'\n" for c in clips))

with open("a.txt", "w", encoding="utf-8") as f:
    f.write("".join(f"file '{a}'\n" for a in auds))

run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "v.txt", "-c", "copy", "v.mp4"])
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "a.txt", "-c:a", "aac", "a.m4a"])
run([
    "ffmpeg", "-y", "-i", "v.mp4", "-i", "a.m4a",
    "-vf", "subtitles=subs.srt:force_style='FontSize=18,Alignment=2,MarginV=140,Outline=3,Shadow=1,Bold=1'",
    "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
    "-c:a", "aac", "-shortest", "out.mp4"
])
            
