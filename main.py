import os, sys, json, asyncio, random, urllib.parse, time
import feedparser, requests, edge_tts
import google.generativeai as genai
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from moviepy.editor import (ImageClip, AudioFileClip, CompositeVideoClip,
                            concatenate_videoclips)

genai.configure(api_key=os.environ["OPENROUTER_API_KEY"])
MODEL = genai.GenerativeModel("gemini-2.5-flash")
VOICE = "hi-IN-MadhurNeural"
FONT = "fonts/NotoSansDevanagari-Bold.ttf"
OUT = "output"
os.makedirs(OUT, exist_ok=True)
os.makedirs("tmp", exist_ok=True)

FEED = "https://news.google.com/rss?hl=hi&gl=IN&ceid=IN:hi"


def get_news(n=8):
    feed = feedparser.parse(FEED)
    return [e.title for e in feed.entries[:n]]


def ask_json(prompt):
    for _ in range(3):
        try:
            r = MODEL.generate_content(prompt)
            t = r.text.strip().strip("`")
            if t.startswith("json"):
                t = t[4:]
            return json.loads(t)
        except Exception as e:
            print("retry", e)
            time.sleep(3)
    raise RuntimeError("gemini failed")


def pick_stories(headlines):
    p = ("ये आज की हिंदी हेडलाइंस हैं:\n" + "\n".join(headlines) +
         "\n\nइनमें से सबसे ज़्यादा ट्रेंडिंग और वीडियो के लायक 3 अलग खबरें चुनो। "
         "सिर्फ़ जेएसओएन दो: {\"stories\": [\"हेडलाइन1\", \"हेडलाइन2\", \"हेडलाइन3\"]}")
    return ask_json(p)["stories"]


def make_script(headline, kind):
    if kind == "short":
        spec = "करीब 40 सेकंड की शॉर्ट वीडियो, 6 सीन, पहला सीन ज़बरदस्त हुक"
    else:
        spec = "करीब 5 मिनट की लॉन्ग वीडियो, 14 सीन, शुरुआत में हुक, फिर पूरा बैकग्राउंड, असर और आगे क्या"
    p = (f"खबर: {headline}\n\nइस पर {spec} की हिंदी स्क्रिप्ट लिखो। सिर्फ़ सच और खबर में दी गई बात, "
         "कोई अफ़वाह या झूठा दावा नहीं। सिर्फ़ जेएसओएन दो इस रूप में: "
         "{\"title\": \"\", \"description\": \"\", \"tags\": [\"\"], "
         "\"scenes\": [{\"narration\": \"हिंदी वॉइसओवर\", "
         "\"image_prompt\": \"English prompt, 2D flat cartoon illustration, vibrant colors, no text\"}]}")
    return ask_json(p)


def make_image(prompt, path, size):
    w, h = size
    q = urllib.parse.quote(prompt + ", 2D flat cartoon style, bold outlines, vibrant")
    url = f"https://image.pollinations.ai/prompt/{q}?width={w}&height={h}&nologo=true&seed={random.randint(1,99999)}"
    for _ in range(3):
        try:
            r = requests.get(url, timeout=120)
            if r.status_code == 200:
                open(path, "wb").write(r.content)
                return
        except Exception as e:
            print("img retry", e)
        time.sleep(5)
    Image.new("RGB", size, (30, 30, 60)).save(path)


async def make_voice(text, path):
    await edge_tts.Communicate(text, VOICE).save(path)


def caption_image(text, size):
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT, int(h * 0.04 if w > h else h * 0.032))
    words, lines, cur = text.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if d.textlength(t, font=f) > w * 0.85:
            lines.append(cur)
            cur = wd
        else:
            cur = t
    lines.append(cur)
    lines = lines[:4]
    lh = f.size + 12
    y = int(h * 0.72) if w < h else int(h * 0.80)
    d.rectangle([0, y - 15, w, y + lh * len(lines) + 15], fill=(0, 0, 0, 150))
    for ln in lines:
        tw = d.textlength(ln, font=f)
        d.text(((w - tw) / 2, y), ln, font=f, fill="white",
               stroke_width=2, stroke_fill="black")
        y += lh
    return np.array(img)


def zoom(clip, size, dur, i):
    w, h = size
    big = clip.resize(lambda t: 1.0 + 0.10 * t / dur if i % 2 == 0 else 1.10 - 0.10 * t / dur)
    return big.set_position("center")


def build_video(data, name, size):
    clips = []
    for i, sc in enumerate(data["scenes"]):
        ip, ap = f"tmp/{name}_{i}.jpg", f"tmp/{name}_{i}.mp3"
        make_image(sc["image_prompt"], ip, size)
        asyncio.run(make_voice(sc["narration"], ap))
        audio = AudioFileClip(ap)
        dur = audio.duration + 0.3
        base = ImageClip(ip).set_duration(dur)
        moving = zoom(base, size, dur, i)
        cap = ImageClip(caption_image(sc["narration"], size)).set_duration(dur)
        scene = CompositeVideoClip([moving, cap], size=size).set_audio(audio)
        clips.append(scene)
    final = concatenate_videoclips(clips, method="compose")
    path = f"{OUT}/{name}.mp4"
    final.write_videofile(path, fps=24, codec="libx264", audio_codec="aac", threads=2)
    json.dump({"title": data["title"], "description": data["description"],
               "tags": data["tags"]},
              open(f"{OUT}/{name}.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)


def main():
    stories = pick_stories(get_news())
    print("stories:", stories)
    build_video(make_script(stories[0], "short"), "short_1", (1080, 1920))
    build_video(make_script(stories[1], "short"), "short_2", (1080, 1920))
    build_video(make_script(stories[2], "long"), "long_1", (1920, 1080))


if __name__ == "__main__":
    main()
