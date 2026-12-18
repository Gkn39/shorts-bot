import glob, subprocess, textwrap

SCENES = [
    "What if you were born as a baby T-Rex?",
    "You hatch from an egg. Crack! Welcome to the Cretaceous.",
    "Some scientists think baby T-Rexes were fluffy with feathers!",
    "At first, you would eat small animals. Even bugs!",
    "As a teenager, you would grow super fast!",
    "One day, you would be the king! Follow for part two!",
]

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
imgs = sorted(glob.glob("*.jpg"))
print("Gorsel sirasi:", imgs)
assert len(imgs) >= len(SCENES), "6 gorsel bulunamadi"


def run(cmd):
    subprocess.run(cmd, check=True)


def duration(f):
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", f])
    return float(out)


clips = []
for i, (text, img) in enumerate(zip(SCENES, imgs)):
    a, t, c = f"a{i}.mp3", f"t{i}.txt", f"c{i}.mp4"
    run(["edge-tts", "--voice", "en-US-AnaNeural",
         "--text", text, "--write-media", a])
    with open(t, "w") as fh:
        fh.write(textwrap.fill(text, 22))
    d = duration(a) + 0.5
    frames = int(d * 30)
    vf = (
        "scale=2160:3840:force_original_aspect_ratio=increase,"
        "crop=2160:3840,"
        f"zoompan=z='min(1+0.0008*on,1.2)':x='iw/2-(iw/zoom/2)':"
        f"y='ih/2-(ih/zoom/2)':d={frames}:s=1080x1920:fps=30,"
        f"drawtext=fontfile={FONT}:textfile={t}:fontsize=64:"
        "fontcolor=white:box=1:boxcolor=black@0.55:boxborderw=24:"
        "x=(w-text_w)/2:y=h*0.70"
    )
    run(["ffmpeg", "-y", "-i", img, "-i", a, "-vf", vf, "-af", "apad",
         "-t", f"{d:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
         "-r", "30", "-c:a", "aac", "-ar", "44100", "-ac", "2", c])
    clips.append(c)

with open("list.txt", "w") as fh:
    for c in clips:
        fh.write(f"file '{c}'\n")

run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
     "-c", "copy", "dino_video.mp4"])
print("Video hazir: dino_video.mp4")
