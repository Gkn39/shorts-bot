import os, json, subprocess, requests, time

KEY = os.environ["PIXABAY_KEY"]
scenes, _ = json.JSONDecoder().raw_decode(os.environ["SCENES"].strip())
VOICE = "en-US-AndrewNeural"

def run(cmd):
    subprocess.run(cmd, check=True)

def duration(f):
    out = subprocess.check_output(["ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", f])
    return float(out)

def srt_time(t):
    h = int(t // 3600); m = int(t % 3600 // 60); s = t % 60
    return f"{h:02}:{m:02}:{s:06.3f}".replace(".", ",")

def make_voices():
    files = []
    try:
        for i, s in enumerate(scenes):
            out = f"a{i}.mp3"
            ok = False
            for n in range(3):
                r = subprocess.run(["edge-tts", "--voice", VOICE,
                    "--text", s["text"], "--write-media", out])
                if r.returncode == 0 and os.path.exists(out) and os.path.getsize(out) > 0:
                    ok = True
                    break
                time.sleep(3)
            if not ok:
                raise RuntimeError("edge-tts failed")
            files.append(out)
    except RuntimeError:
        from gtts import gTTS
        files = []
        for i, s in enumerate(scenes):
            out = f"a{i}.mp3"
            gTTS(s["text"], lang="en").save(out)
            files.append(out)
    return files

def search(q):
    r = requests.get("https://pixabay.com/api/videos/",
        params={"key": KEY, "q": q, "per_page": 10, "safesearch": "true"})
    return r.json().get("hits", [])

def get_video(kw, i):
    vids = search(kw) or search("technology")
    v = vids[i % len(vids)]["videos"]
    url = v["large"]["url"] or v["medium"]["url"]
    path = f"raw{i}.mp4"
    with open(path, "wb") as fh:
        fh.write(requests.get(url).content)
    return path

voices = make_voices()
t = 0
srt, clips, auds = [], [], []
for i, s in enumerate(scenes):
    a = voices[i]
    d = duration(a) + 0.15
    raw = get_video(s["keyword"], i)
    c = f"c{i}.mp4"
    run(["ffmpeg", "-y", "-stream_loop", "-1", "-i", raw, "-t", str(d),
         "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
         "-an", "-c:v", "libx264", "-preset", "veryfast",
         "-pix_fmt", "yuv420p", c])
    pa = f"p{i}.m4a"
    run(["ffmpeg", "-y", "-i", a, "-af", "apad", "-t", str(d),
         "-c:a", "aac", "-ar", "44100", "-ac", "2", pa])
    srt.append(f"{i+1}\n{srt_time(t)} --> {srt_time(t+d)}\n{s['text']}\n")
    t += d
    clips.append(c)
    auds.append(pa)

open("subs.srt", "w").write("\n".join(srt))
open("v.txt", "w").write("".join(f"file '{c}'\n" for c in clips))
open("a.txt", "w").write("".join(f"file '{a}'\n" for a in auds))
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "v.txt", "-c", "copy", "v.mp4"])
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "a.txt", "-c:a", "aac", "a.m4a"])
run(["ffmpeg", "-y", "-i", "v.mp4", "-i", "a.m4a",
     "-vf", "subtitles=subs.srt:force_style='FontSize=14,Alignment=2,MarginV=70,Outline=3,Bold=1'",
     "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p",
     "-c:a", "aac", "-shortest", "out.mp4"])
