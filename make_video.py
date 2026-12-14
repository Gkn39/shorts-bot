import os
import json
import subprocess
import requests
import time

KEY = os.environ["PIXABAY_KEY"]
scenes, _ = json.JSONDecoder().raw_decode(os.environ["SCENES"].strip())
VOICE = os.environ.get("TTS_VOICE", "en-US-AndrewNeural")
DEFAULT_KW = os.environ.get("DEFAULT_KEYWORD", "dark moody abstract")


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(f):
    out = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", f
    ])
    return max(0.2, float(out))


def srt_time(t):
    t = max(0.0, t)
    h = int(t // 3600)
    m = int(t % 3600 // 60)
    s = t % 60
    return f"{h:02}:{m:02}:{s:06.3f}".replace(".", ",")


def split_caption_chunks(text, max_words=4):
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
                "--rate", "+10%",
                "--text", s["text"], "--write-media", out
            ])
            if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0:
                ok = True
                break
            time.sleep(3)
        if not ok:
            from gtts import gTTS
            gTTS(s["text"], lang="en").save(out)
        files.append(out)
    return files


def search(q):
    try:
        r = requests.get(
            "https://pixabay.com/api/videos/",
            params={"key": KEY, "q": q, "per_page": 15, "safesearch": "true"},
            timeout=20
        )
        r.raise_for_status()
        return r.json().get("hits", [])
    except Exception:
        return []


def get_video(kw, i):
    vids = search(kw) or search(DEFAULT_KW) or search("abstract")
    if not vids:
        raise RuntimeError(f"No Pixabay videos found for keyword: {kw}")
    hit = vids[(i * 2) % len(vids)]
    v = hit.get("videos", {})
    large_url = (v.get("large") or {}).get("url")
    medium_url = (v.get("medium") or {}).get("url")
    url = large_url or medium_url
    if not url:
        raise RuntimeError("No downloadable video URL in Pixabay response")

    path = f"raw{i}.mp4"
    resp = requests.get(url, timeout=30)
    resp.raise_for_status()
    with open(path, "wb") as fh:
        fh.write(resp.content)
    return path


voices = make_voices()
t = 0.0
srt_entries = []
clips = []
auds = []
sub_idx = 1

for i, s in enumerate(scenes):
    a = voices[i]
    d = duration(a) + 0.08
    raw = get_video(s.get("keyword", DEFAULT_KW), i)
    c = f"c{i}.mp4"

    # Tek tip koyu/kontrastlı atmosfer + 9:16 dikey kırpma
    vf_chain = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "eq=brightness=-0.06:contrast=1.12:saturation=0.9,"
        "fps=30"
    )
    run([
        "ffmpeg", "-y", "-stream_loop", "-1", "-i", raw, "-t", str(d),
        "-vf", vf_chain,
        "-an", "-c:v", "libx264", "-preset", "veryfast",
        "-pix_fmt", "yuv420p", c
    ])

    pa = f"p{i}.m4a"
    run([
        "ffmpeg", "-y", "-i", a, "-af", "apad", "-t", str(d),
        "-c:a", "aac", "-ar", "44100", "-ac", "2", pa
    ])

    # Sahne metnini kısa alt yazı parçalarına böl
    chunks = split_caption_chunks(s["text"], max_words=4)
    if chunks:
        step = d / len(chunks)
        for j, chunk in enumerate(chunks):
            c_start = t + j * step
            c_end = t + (j + 1) * step
            srt_entries.append(
                f"{sub_idx}\n{srt_time(c_start)} --> {srt_time(c_end)}\n{chunk}\n"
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
            
