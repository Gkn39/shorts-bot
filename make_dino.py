import glob, math, random, struct, subprocess, wave

# Gorsellerin dosya adina gore sirasi: 0,1,2,3,4,5
# Sahne sirasi: yumurta, civciv, tuylu, bocek, agac, kral
ORDER = [5, 0, 1, 2, 4, 3]

SCENES = [
    ("You are about to be born... as a baby T-Rex!",
     ["YOU'RE ABOUT", "TO BE BORN", "AS A T-REX!"]),
    ("Crack! Welcome to the dinosaur world!",
     ["CRACK!", "WELCOME TO THE", "DINO WORLD!"]),
    ("Scientists think baby T-Rexes might have been fluffy!",
     ["BABY T-REXES", "MIGHT HAVE", "BEEN FLUFFY!"]),
    ("Hungry? Chase your first snack! A beetle!",
     ["HUNGRY?", "CHASE YOUR", "FIRST SNACK!"]),
    ("Whoa! You are growing so fast!",
     ["WHOA!", "YOU'RE GROWING", "SO FAST!"]),
    ("Soon you will be the king! Comment what I should be born as next!",
     ["SOON YOU'RE", "THE KING!", "COMMENT WHAT", "I SHOULD BE", "BORN AS NEXT!"]),
]
HOOK_TITLE = "BORN AS A T-REX?"
VOICE = "en-US-AnaNeural"
RATE = "+12%"
PITCH = "+4Hz"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

imgs = sorted(glob.glob("*.jpg"))
print("Bulunan gorseller:", imgs)
assert len(imgs) >= 6, "6 gorsel bulunamadi"
imgs = [imgs[i] for i in ORDER]


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(f):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", f])
    return float(out)


def fit_size(text):
    return max(64, min(104, int(940 / (0.78 * max(len(text), 1)))))


def motion(i, frames):
    kind = i % 3
    if kind == 0:
        return (f"zoompan=z='min(1.0+0.0016*on,1.3)':x='iw/2-(iw/zoom/2)':"
                f"y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30")
    if kind == 1:
        return (f"zoompan=z='max(1.3-0.0016*on,1.0)':x='iw/2-(iw/zoom/2)':"
                f"y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30")
    return (f"zoompan=z=1.25:x='(iw-iw/zoom)*on/{frames}':"
            f"y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30")


clips, durs = [], []
for i, ((speech, chunks), img) in enumerate(zip(SCENES, imgs)):
    a, c = f"a{i}.mp3", f"c{i}.mp4"
    run(["edge-tts", "--voice", VOICE, f"--rate={RATE}", f"--pitch={PITCH}",
         "--text", speech, "--write-media", a])
    d = duration(a) + 0.25
    frames = int(d * 30) + 2
    durs.append(d)

    total = sum(len(x) for x in chunks)
    t0 = 0.0
    draws = []
    for k, ch in enumerate(chunks):
        t1 = t0 + d * len(ch) / total
        tf = f"t{i}_{k}.txt"
        with open(tf, "w") as fh:
            fh.write(ch)
        color = "yellow" if k % 2 == 0 else "white"
        draws.append(
            f"drawtext=fontfile={FONT}:textfile={tf}:fontsize={fit_size(ch)}:"
            f"fontcolor={color}:borderw=9:bordercolor=black:"
            f"shadowx=4:shadowy=4:shadowcolor=black@0.6:"
            f"x=(w-text_w)/2:y=h*0.66:enable='between(t,{t0:.2f},{t1:.2f})'")
        t0 = t1

    if i == 0:
        with open("hook.txt", "w") as fh:
            fh.write(HOOK_TITLE)
        draws.append(
            f"drawtext=fontfile={FONT}:textfile=hook.txt:fontsize=84:"
            "fontcolor=white:borderw=9:bordercolor=0xE63946:"
            "x=(w-text_w)/2:y=h*0.09:enable='between(t,0,2.6)'")

    vf = ("scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,"
          + motion(i, frames) + "," + ",".join(draws))
    run(["ffmpeg", "-y", "-i", img, "-i", a, "-vf", vf,
         "-af", "volume=1.4,apad", "-t", f"{d:.2f}",
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30",
         "-c:a", "aac", "-ar", "44100", "-ac", "2", c])
    clips.append(c)

with open("list.txt", "w") as fh:
    for c in clips:
        fh.write(f"file '{c}'\n")
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
     "-c", "copy", "joined.mp4"])

# ---- Muzik + efekt (ucretsiz, kodla uretilir) ----
SR = 44100
total_len = sum(durs)
n = int(total_len * SR) + SR
buf = [0.0] * n


def add_tone(start, length, freq, amp, decay=6.0):
    s0 = int(start * SR)
    for k in range(int(length * SR)):
        if s0 + k >= n:
            break
        t = k / SR
        env = math.exp(-decay * t) * min(1.0, t * 200)
        buf[s0 + k] += amp * env * (
            math.sin(2 * math.pi * freq * t)
            + 0.3 * math.sin(4 * math.pi * freq * t))


notes = [523.25, 659.25, 783.99, 880.0, 783.99, 659.25, 587.33, 659.25]
bass = [130.81, 130.81, 174.61, 196.0]
beat = 0.25
step = 0
t = 0.0
while t < total_len:
    add_tone(t, 0.4, notes[step % len(notes)], 0.16)
    if step % 4 == 0:
        add_tone(t, 0.6, bass[(step // 4) % len(bass)], 0.22, decay=3.0)
    step += 1
    t += beat

cut = 0.0
for i, d in enumerate(durs):
    if i > 0:
        for k in range(int(0.12 * SR)):
            tt = k / SR
            f = 900 - 5000 * tt
            idx = int(cut * SR) + k
            if idx < n:
                buf[idx] += 0.35 * math.sin(2 * math.pi * f * tt) * (1 - tt / 0.12)
    if i == 1:
        random.seed(1)
        for k in range(int(0.25 * SR)):
            idx = int(cut * SR) + k
            if idx < n:
                buf[idx] += 0.5 * (random.random() * 2 - 1) * math.exp(-18 * k / SR)
    cut += d

peak = max(1e-9, max(abs(x) for x in buf))
with wave.open("bed.wav", "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(b"".join(
        struct.pack("<h", int(max(-1, min(1, x / peak)) * 30000)) for x in buf))

run(["ffmpeg", "-y", "-i", "joined.mp4", "-i", "bed.wav",
     "-filter_complex",
     "[1:a]volume=0.22[m];[0:a][m]amix=inputs=2:duration=first:normalize=0[a]",
     "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac",
     "-shortest", "dino_video.mp4"])
print("Video hazir:", round(duration("dino_video.mp4"), 1), "sn")
