"""
New Era Trading - Quran Shorts Bot
==================================
Makes one vertical (1080x1920) Quran YouTube Short and uploads it.

How it works (simple version):
  1. Reads your settings from config.json (reciter, surah, etc.)
  2. Picks verses (ayahs) that are NOT already in posted_log.json
  3. Downloads Arabic text + English translation + MP3 audio (UmmahAPI)
  4. Downloads a calm background video (Pexels or Pixabay)
  5. Draws the text as images and joins everything with FFmpeg
  6. Uploads the MP4 to YouTube and writes the verses to posted_log.json

Run it:
  python upload_bot.py              -> make video AND upload
  python upload_bot.py --no-upload  -> make a test video only (saved in output/)
"""

import argparse
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

# Windows consoles sometimes crash when printing Arabic. This prevents that.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "config.json"
LOG_FILE = BASE_DIR / "posted_log.json"
OUTPUT_DIR = BASE_DIR / "output"
FONTS_DIR = BASE_DIR / "fonts"

W, H = 1080, 1920          # Shorts size (9:16)
FPS = 30
HTTP_HEADERS = {"User-Agent": "NewEraTrading-QuranShortsBot/1.0"}

# ---------------------------------------------------------------------------
# Reciters. "ummah_id" = id in UmmahAPI, "everyayah" = backup folder name on
# everyayah.com (UmmahAPI's audio links point there too).
# ---------------------------------------------------------------------------
RECITERS = {
    "yasser_al_dosari": {"name": "Yasser Al-Dosari", "ummah_id": 9,
                         "everyayah": "Yasser_Ad-Dussary_128kbps"},
    "abdul_rahman_al_sudais": {"name": "Abdul Rahman Al-Sudais", "ummah_id": 2,
                               "everyayah": "Abdurrahmaan_As-Sudais_192kbps"},
    "saad_al_ghamdi": {"name": "Saad Al-Ghamdi", "ummah_id": 6,
                       "everyayah": "Ghamadi_40kbps"},
    "maher_al_muaiqly": {"name": "Maher Al-Muaiqly", "ummah_id": 5,
                         "everyayah": "MaherAlMuaiqly128kbps"},
    "mishary_alafasy": {"name": "Mishary Alafasy", "ummah_id": 1,
                        "everyayah": "Alafasy_128kbps"},
    "abdul_basit": {"name": "Abdul Basit Abdul Samad", "ummah_id": 3,
                    "everyayah": "Abdul_Basit_Murattal_192kbps"},
}

# Number of ayahs in each surah (1..114). Total = 6236.
AYAH_COUNTS = [7, 286, 200, 176, 120, 165, 206, 75, 129, 109, 123, 111, 43, 52, 99, 128,
               111, 110, 98, 135, 112, 78, 118, 64, 77, 227, 93, 88, 69, 60, 34, 30, 73,
               54, 45, 83, 182, 88, 75, 85, 54, 53, 89, 59, 37, 35, 38, 29, 18, 45, 60,
               49, 62, 55, 78, 96, 29, 22, 24, 13, 14, 11, 11, 18, 12, 12, 30, 52, 52,
               44, 28, 28, 20, 56, 40, 31, 50, 40, 46, 42, 29, 19, 36, 25, 22, 17, 19,
               26, 30, 20, 15, 21, 11, 8, 8, 19, 5, 8, 8, 11, 11, 8, 3, 9, 5, 4, 7, 3,
               6, 3, 5, 4, 5, 6]

SURAH_NAMES = ["Al-Fatihah", "Al-Baqarah", "Ali 'Imran", "An-Nisa", "Al-Ma'idah", "Al-An'am",
               "Al-A'raf", "Al-Anfal", "At-Tawbah", "Yunus", "Hud", "Yusuf", "Ar-Ra'd",
               "Ibrahim", "Al-Hijr", "An-Nahl", "Al-Isra", "Al-Kahf", "Maryam", "Taha",
               "Al-Anbya", "Al-Hajj", "Al-Mu'minun", "An-Nur", "Al-Furqan", "Ash-Shu'ara",
               "An-Naml", "Al-Qasas", "Al-'Ankabut", "Ar-Rum", "Luqman", "As-Sajdah",
               "Al-Ahzab", "Saba", "Fatir", "Ya-Sin", "As-Saffat", "Sad", "Az-Zumar",
               "Ghafir", "Fussilat", "Ash-Shuraa", "Az-Zukhruf", "Ad-Dukhan", "Al-Jathiyah",
               "Al-Ahqaf", "Muhammad", "Al-Fath", "Al-Hujurat", "Qaf", "Adh-Dhariyat",
               "At-Tur", "An-Najm", "Al-Qamar", "Ar-Rahman", "Al-Waqi'ah", "Al-Hadid",
               "Al-Mujadila", "Al-Hashr", "Al-Mumtahanah", "As-Saf", "Al-Jumu'ah",
               "Al-Munafiqun", "At-Taghabun", "At-Talaq", "At-Tahrim", "Al-Mulk", "Al-Qalam",
               "Al-Haqqah", "Al-Ma'arij", "Nuh", "Al-Jinn", "Al-Muzzammil", "Al-Muddaththir",
               "Al-Qiyamah", "Al-Insan", "Al-Mursalat", "An-Naba", "An-Nazi'at", "'Abasa",
               "At-Takwir", "Al-Infitar", "Al-Mutaffifin", "Al-Inshiqaq", "Al-Buruj",
               "At-Tariq", "Al-A'la", "Al-Ghashiyah", "Al-Fajr", "Al-Balad", "Ash-Shams",
               "Al-Layl", "Ad-Duhaa", "Ash-Sharh", "At-Tin", "Al-'Alaq", "Al-Qadr",
               "Al-Bayyinah", "Az-Zalzalah", "Al-'Adiyat", "Al-Qari'ah", "At-Takathur",
               "Al-'Asr", "Al-Humazah", "Al-Fil", "Quraysh", "Al-Ma'un", "Al-Kawthar",
               "Al-Kafirun", "An-Nasr", "Al-Masad", "Al-Ikhlas", "Al-Falaq", "An-Nas"]

assert len(AYAH_COUNTS) == 114 and sum(AYAH_COUNTS) == 6236

DEFAULT_CONFIG = {
    "reciter": "random",
    "surah": "random",
    "ayah_start": None,
    "ayah_end": None,
    "max_duration_seconds": 58,
    "max_ayahs_per_video": 4,
    "background_themes": ["rain on window night", "night sky stars", "clouds sky",
                          "calm ocean waves", "foggy forest", "misty mountains"],
    "overlay_darkness": 0.55,
    "watermark_text": "New Era Trading",
    "upload_enabled": True,
    "title": "Peaceful Quran Recitation | Daily Reminder #shorts #quran",
    "description": ("Listen to this peaceful Quran recitation and take a moment to reflect. "
                    "Subscribe for daily Quranic reminders and recitations to bring peace to your day."),
    "hashtags": ["#shorts", "#quran", "#quranrecitation", "#islam", "#quranverses", "#allah",
                 "#muslim", "#islamicreminder", "#dailyreminder", "#tilawah",
                 "#qurantranslation", "#holyquran"],
    "privacy_status": "public",
    "category_id": "22",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def log(msg):
    print(f"[{dt.datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_FILE.exists():
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8")))
    return cfg


def load_posted_log():
    """posted_log.json -> {"posted": [...], "backgrounds": [...]}"""
    if not LOG_FILE.exists():
        return {"posted": [], "backgrounds": []}
    data = json.loads(LOG_FILE.read_text(encoding="utf-8") or "{}")
    if isinstance(data, list):                      # very old format = plain list
        data = {"posted": data}
    data.setdefault("posted", [])
    data.setdefault("backgrounds", [])
    return data


def save_posted_log(data):
    LOG_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def posted_set(data):
    return {f"{p['surah']}:{p['ayah']}" for p in data["posted"]}


def http_get(url, **kw):
    """GET with 3 retries."""
    last = None
    for attempt in range(3):
        try:
            r = requests.get(url, headers={**HTTP_HEADERS, **kw.pop("headers", {})},
                             timeout=kw.pop("timeout", 30), **kw)
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code} for {url}")
            if r.status_code in (400, 401, 403, 404):
                break
        except requests.RequestException as e:
            last = e
        time.sleep(2 * (attempt + 1))
    raise last


def download(url, path):
    r = http_get(url, stream=True, timeout=120)
    with open(path, "wb") as f:
        for chunk in r.iter_content(1 << 16):
            f.write(chunk)
    if Path(path).stat().st_size < 1000:
        raise RuntimeError(f"Downloaded file too small: {url}")
    return path


def ffprobe_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


# ---------------------------------------------------------------------------
# Quran text + audio
# ---------------------------------------------------------------------------
ARABIC_RE = re.compile(r"[\u0600-\u06FF]")
HARAKAT_RE = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")


def _walk(obj):
    """Yield (key, value) for every item inside nested JSON."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k, v
            yield from _walk(v)
    elif isinstance(obj, list):
        for v in obj:
            yield None, v
            yield from _walk(v)


def _clean_translation(t):
    t = re.sub(r"<sup[^>]*>.*?</sup>", "", t or "", flags=re.S)   # remove footnote numbers
    t = re.sub(r"<[^>]+>", "", t)                # remove other HTML tags
    t = re.sub(r"\[\d+\]", "", t)                 # remove [1] footnote marks
    return re.sub(r"\s+", " ", t).strip()


def strip_basmala(text, surah, ayah):
    """Some sources put 'Bismillah...' in front of ayah 1. The audio does not, so remove it."""
    if ayah != 1 or surah in (1, 9):
        return text
    words = text.split()
    if len(words) > 4:
        plain = HARAKAT_RE.sub("", " ".join(words[:4])).replace("\u0671", "\u0627")
        if plain.startswith("بسم"):
            return " ".join(words[4:])
    return text


_UMMAH_DOWN = False   # if UmmahAPI fails once, skip it for the rest of this run (saves time)


def fetch_ayah_text(surah, ayah):
    """Returns (arabic, english). Tries UmmahAPI first, then alquran.cloud."""
    global _UMMAH_DOWN
    try:
        if _UMMAH_DOWN:
            raise RuntimeError("skipped")
        data = http_get(f"https://ummahapi.com/api/quran/surah/{surah}/ayah/{ayah}").json()
        arabic, english = None, None
        for k, v in _walk(data):
            key = (k or "").lower()
            if english is None and "sahih" in key:
                if isinstance(v, str):
                    english = v
                elif isinstance(v, dict):
                    english = v.get("text") or v.get("translation")
            if arabic is None and isinstance(v, str) and ARABIC_RE.search(v) and \
                    key in ("text", "arabic", "uthmani", "text_uthmani", "arabic_text", "verse"):
                arabic = v
        if arabic and english:
            return strip_basmala(arabic.strip(), surah, ayah), _clean_translation(english)
        log("UmmahAPI text format not recognized, using backup source...")
    except Exception as e:
        _UMMAH_DOWN = True
        log(f"UmmahAPI text failed ({e}), using backup source...")

    data = http_get(f"https://api.alquran.cloud/v1/ayah/{surah}:{ayah}/editions/quran-uthmani,en.sahih").json()
    arabic = data["data"][0]["text"]
    english = data["data"][1]["text"]
    return strip_basmala(arabic.strip(), surah, ayah), _clean_translation(english)


def audio_url(reciter_key, surah, ayah):
    """Find the MP3 link for one ayah. UmmahAPI first, everyayah.com as backup."""
    global _UMMAH_DOWN
    rec = RECITERS[reciter_key]
    try:
        if _UMMAH_DOWN:
            raise RuntimeError("skipped")
        data = http_get(f"https://ummahapi.com/api/quran/audio/{surah}/{ayah}").json()
        for _, v in _walk(data):
            if isinstance(v, dict):
                rid = v.get("id", v.get("reciter_id", v.get("reciterId")))
                if str(rid) == str(rec["ummah_id"]):
                    for kk, vv in v.items():
                        if isinstance(vv, str) and vv.startswith("http") and ".mp3" in vv:
                            return vv
    except Exception as e:
        if not _UMMAH_DOWN:
            log(f"UmmahAPI audio lookup failed ({e}), using everyayah.com")
        _UMMAH_DOWN = True
    return f"https://everyayah.com/data/{rec['everyayah']}/{surah:03d}{ayah:03d}.mp3"


# ---------------------------------------------------------------------------
# Choosing verses
# ---------------------------------------------------------------------------
def choose_reciter(cfg, override=None):
    key = override or cfg.get("reciter", "random")
    if key in (None, "", "random"):
        key = random.choice(list(RECITERS))
    if key not in RECITERS:
        raise SystemExit(f"Unknown reciter '{key}'. Use one of: random, {', '.join(RECITERS)}")
    return key


def pick_ayahs(cfg, reciter_key, already, workdir, forced=None):
    """
    Returns list of dicts: {surah, ayah, audio, duration}.
    Keeps adding consecutive ayahs while total length <= max_duration_seconds.
    """
    max_len = float(cfg.get("max_duration_seconds", 58))
    max_n = int(cfg.get("max_ayahs_per_video", 4))

    def grab(surah, ayah):
        p = Path(workdir) / f"{surah:03d}{ayah:03d}.mp3"
        if not p.exists():
            download(audio_url(reciter_key, surah, ayah), p)
        return {"surah": surah, "ayah": ayah, "audio": str(p), "duration": ffprobe_duration(p)}

    # --- Specific range from config / dashboard ---
    surah_cfg = forced.get("surah") if forced else cfg.get("surah")
    a_start = forced.get("ayah_start") if forced else cfg.get("ayah_start")
    a_end = forced.get("ayah_end") if forced else cfg.get("ayah_end")
    if surah_cfg not in (None, "", "random"):
        s = int(surah_cfg)
        if a_start:
            a_start = int(a_start)
            a_end = int(a_end or a_start)
            a_end = min(a_end, AYAH_COUNTS[s - 1])
            wanted = [a for a in range(a_start, a_end + 1) if f"{s}:{a}" not in already]
            if wanted == list(range(a_start, a_end + 1)):
                log(f"Using your chosen range {s}:{a_start}-{a_end}")
                items = [grab(s, a) for a in wanted]
                total = sum(i["duration"] for i in items)
                if total > max_len + 2:
                    log(f"WARNING: range is {total:.0f}s long (Shorts work best under 60s).")
                return items
            log(f"Range {s}:{a_start}-{a_end} was already posted (fully or partly). Picking random ayahs instead.")
            surah_choices = [s]
        else:
            surah_choices = [s]
    else:
        surah_choices = list(range(1, 115))

    # --- Random pick ---
    for attempt in range(40):
        s = random.choice(surah_choices)
        free = [a for a in range(1, AYAH_COUNTS[s - 1] + 1) if f"{s}:{a}" not in already]
        if not free:
            if len(surah_choices) == 1:
                log(f"All ayahs in surah {s} are posted. Switching to any surah.")
                surah_choices = list(range(1, 115))
            continue
        start = random.choice(free)
        try:
            first = grab(s, start)
        except Exception as e:
            log(f"Audio not available for {s}:{start} ({e}), trying another...")
            continue
        if first["duration"] > max_len:
            continue                      # this ayah alone is too long for a Short
        items, total = [first], first["duration"]
        a = start + 1
        while len(items) < max_n and a <= AYAH_COUNTS[s - 1] and f"{s}:{a}" not in already:
            try:
                nxt = grab(s, a)
            except Exception:
                break
            if total + nxt["duration"] > max_len:
                break
            items.append(nxt)
            total += nxt["duration"]
            a += 1
        return items
    raise RuntimeError("Could not find unposted ayahs that fit the time limit.")


# ---------------------------------------------------------------------------
# Background video (Pexels)
# ---------------------------------------------------------------------------
def fetch_background(cfg, used_ids, workdir):
    """Background video: tries Pexels (PEXELS_API_KEY), then Pixabay (PIXABAY_API_KEY)."""
    themes = cfg.get("background_themes") or DEFAULT_CONFIG["background_themes"]
    if os.getenv("PEXELS_API_KEY", "").strip():
        result = _pexels_background(themes, used_ids, workdir)
        if result[0]:
            return result
    if os.getenv("PIXABAY_API_KEY", "").strip():
        result = _pixabay_background(themes, used_ids, workdir)
        if result[0]:
            return result
    log("No background video available (no PEXELS_API_KEY / PIXABAY_API_KEY, or both failed) -> plain dark background.")
    return None, None


def _pexels_background(themes, used_ids, workdir):
    key = os.getenv("PEXELS_API_KEY", "").strip()
    for _ in range(4):
        theme = random.choice(themes)
        try:
            r = http_get("https://api.pexels.com/videos/search",
                         headers={"Authorization": key},
                         params={"query": theme, "orientation": "portrait",
                                 "size": "medium", "per_page": 40, "page": random.randint(1, 3)})
            vids = [v for v in r.json().get("videos", [])
                    if v.get("height", 0) > v.get("width", 1) and v.get("duration", 0) >= 6
                    and v["id"] not in used_ids]
            if not vids:
                continue
            v = random.choice(vids)
            files = [f for f in v["video_files"]
                     if f.get("file_type") == "video/mp4" and f.get("height") and f["height"] >= f.get("width", 0)]
            if not files:
                continue
            good = [f for f in files if f["height"] >= 1600]
            f = min(good, key=lambda x: x["height"]) if good else max(files, key=lambda x: x["height"])
            path = Path(workdir) / "background.mp4"
            log(f"Background: '{theme}' (Pexels video {v['id']}, {f['width']}x{f['height']})")
            download(f["link"], path)
            credit = f"Background video: {v.get('user', {}).get('name', 'Pexels')} on Pexels"
            return str(path), {"id": v["id"], "credit": credit}
        except Exception as e:
            log(f"Pexels problem ({e}), retrying...")
    return None, None


def _pixabay_background(themes, used_ids, workdir):
    """Pixabay has mostly landscape videos; FFmpeg crops the middle to 9:16 automatically."""
    key = os.getenv("PIXABAY_API_KEY", "").strip()
    for _ in range(4):
        theme = random.choice(themes)
        try:
            r = http_get("https://pixabay.com/api/videos/",
                         params={"key": key, "q": theme, "video_type": "film", "safesearch": "true",
                                 "per_page": 50, "page": random.randint(1, 2)})
            hits = [h for h in r.json().get("hits", [])
                    if f"pb{h['id']}" not in used_ids and h.get("duration", 0) >= 6]
            if not hits:
                continue
            # Prefer vertical videos when there are any
            vertical = [h for h in hits if any(v.get("height", 0) > v.get("width", 1)
                                               for v in h.get("videos", {}).values())]
            h = random.choice(vertical or hits)
            files = [v for v in h.get("videos", {}).values() if v.get("url")]
            if not files:
                continue
            good = [v for v in files if min(v["width"], v["height"]) >= 1080]
            f = min(good, key=lambda v: v["width"] * v["height"]) if good else \
                max(files, key=lambda v: v["width"] * v["height"])
            path = Path(workdir) / "background.mp4"
            log(f"Background: '{theme}' (Pixabay video {h['id']}, {f['width']}x{f['height']})")
            download(f["url"], path)
            return str(path), {"id": f"pb{h['id']}", "credit": f"Background video: {h.get('user', 'Pixabay')} on Pixabay"}
        except Exception as e:
            log(f"Pixabay problem ({e}), retrying...")
    return None, None


# ---------------------------------------------------------------------------
# Drawing the text (Pillow)
# ---------------------------------------------------------------------------
USE_RAQM = features.check("raqm")   # proper Arabic shaping engine (Linux / GitHub Actions)


def font(name, size):
    return ImageFont.truetype(str(FONTS_DIR / name), size,
                              layout_engine=ImageFont.Layout.RAQM if USE_RAQM else ImageFont.Layout.BASIC)


def prepare_arabic(line):
    """With RAQM the font engine shapes the letters. Without it, we shape them ourselves."""
    if USE_RAQM:
        return line, {"direction": "rtl", "language": "ar"}
    import arabic_reshaper
    from bidi.algorithm import get_display
    reshaper = arabic_reshaper.ArabicReshaper({"delete_harakat": False, "support_ligatures": True})
    return get_display(reshaper.reshape(line)), {}


def text_width(draw, text, fnt, **kw):
    box = draw.textbbox((0, 0), text, font=fnt, **kw)
    return box[2] - box[0]


def wrap_words(draw, words, fnt, max_w, arabic=False):
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        t, kw = prepare_arabic(test) if arabic else (test, {})
        if cur and text_width(draw, t, fnt, **kw) > max_w:
            lines.append(" ".join(cur))
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(" ".join(cur))
    return lines


def fit_text(draw, text, font_name, max_w, max_h, start, minimum, spacing, arabic=False):
    """Find the biggest font size where the wrapped text fits inside the box."""
    words = text.split()
    if arabic:
        # Keep small pause marks (like ۚ) glued to the word before them
        merged = []
        for w in words:
            if merged and not re.search(r"[\u0621-\u064A\u0671-\u06D3]", w):
                merged[-1] += w
            else:
                merged.append(w)
        words = merged
    size = start
    while True:
        fnt = font(font_name, size)
        lines = wrap_words(draw, words, fnt, max_w, arabic)
        line_h = int(size * spacing)
        if len(lines) * line_h <= max_h or size <= minimum:
            return fnt, lines, line_h
        size -= 4


def draw_lines_with_shadow(canvas, lines, fnt, y, line_h, fill, arabic=False, shadow=True):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d, sd = ImageDraw.Draw(layer), ImageDraw.Draw(shadow_layer)
    for i, line in enumerate(lines):
        t, kw = prepare_arabic(line) if arabic else (line, {})
        w = text_width(d, t, fnt, **kw)
        x = (W - w) // 2
        yy = y + i * line_h
        d.text((x, yy), t, font=fnt, fill=fill, **kw)
        if shadow:
            sd.text((x + 3, yy + 4), t, font=fnt, fill=(0, 0, 0, 200), **kw)
    if shadow:
        canvas.alpha_composite(shadow_layer.filter(ImageFilter.GaussianBlur(6)))
    canvas.alpha_composite(layer)


def make_header_png(path, surah, reciter_name, watermark):
    """Top title (surah + reciter) and the watermark. Stays on screen the whole video."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    gold = (232, 200, 130, 255)
    f1 = font("Lato-Bold.ttf", 50)
    f2 = font("Lato-Italic.ttf", 36)
    title = f"Surah {SURAH_NAMES[surah - 1]}"
    draw_lines_with_shadow(img, [title], f1, 200, 60, gold)
    d.line([(W // 2 - 90, 278), (W // 2 + 90, 278)], fill=(232, 200, 130, 180), width=3)
    draw_lines_with_shadow(img, [f"Recited by {reciter_name}"], f2, 298, 44, (235, 235, 235, 235))
    # ---- WATERMARK: text comes from "watermark_text" in config.json ----
    if watermark:
        fw = font("Lato-Bold.ttf", 30)
        draw_lines_with_shadow(img, [watermark], fw, 1560, 36, (255, 255, 255, 150))
    img.save(path)


def make_ayah_png(path, arabic, english, surah, ayah):
    """Arabic in the middle, English under it, verse number below."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    max_w = W - 160
    # Arabic (top part of the safe zone)
    # Amiri Quran needs the RAQM engine; the basic engine (often on Windows) needs Amiri Regular
    arabic_font = "AmiriQuran-Regular.ttf" if USE_RAQM else "Amiri-Regular.ttf"
    afont, alines, aline_h = fit_text(d, arabic, arabic_font, max_w, 560,
                                      start=96, minimum=46, spacing=1.75, arabic=True)
    # English
    efont, elines, eline_h = fit_text(d, english, "Lato-Regular.ttf", max_w, 380,
                                      start=46, minimum=28, spacing=1.35)
    gap = 70
    block_h = len(alines) * aline_h + gap + len(elines) * eline_h
    top = 420 + max(0, (1080 - block_h) // 2)        # center inside y=420..1500
    draw_lines_with_shadow(img, alines, afont, top, aline_h, (255, 255, 255, 255), arabic=True)
    ey = top + len(alines) * aline_h + gap
    draw_lines_with_shadow(img, elines, efont, ey, eline_h, (225, 225, 225, 255))
    ref_y = ey + len(elines) * eline_h + 30
    draw_lines_with_shadow(img, [f"[ {surah}:{ayah} ]"], font("Lato-Bold.ttf", 34),
                           ref_y, 40, (232, 200, 130, 230))
    img.save(path)


# ---------------------------------------------------------------------------
# FFmpeg: join everything
# ---------------------------------------------------------------------------
def build_video(items, header_png, background, out_path, darkness, workdir):
    tail = 0.8                                   # small pause at the end
    # 1) Join the per-ayah MP3s into one audio file
    list_file = Path(workdir) / "audio_list.txt"
    list_file.write_text("".join(f"file '{Path(i['audio']).as_posix()}'\n" for i in items), encoding="utf-8")
    audio = Path(workdir) / "audio.m4a"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
                    "-i", str(list_file), "-af", f"apad=pad_dur={tail}", "-c:a", "aac", "-b:a", "192k",
                    str(audio)], check=True)
    # Real durations after joining (keeps text in sync with the voice)
    total = sum(i["duration"] for i in items) + tail

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stats"]
    if background:
        cmd += ["-stream_loop", "-1", "-i", background]
    else:
        cmd += ["-f", "lavfi", "-i", f"color=c=0x0d1321:s={W}x{H}:r={FPS}"]
    cmd += ["-i", str(audio), "-loop", "1", "-i", header_png]
    seg_durs = [i["duration"] for i in items]
    seg_durs[-1] += tail
    for i, d in zip(items, seg_durs):
        cmd += ["-loop", "1", "-t", f"{d:.3f}", "-framerate", str(FPS), "-i", i["png"]]

    f = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},"
         f"drawbox=x=0:y=0:w=iw:h=ih:color=black@{darkness}:t=fill,vignette=PI/5[bg]"]
    labels = []
    for n, d in enumerate(seg_durs):
        idx = 3 + n
        fade = min(0.35, d / 4)
        f.append(f"[{idx}:v]format=rgba,fade=t=in:st=0:d={fade:.2f}:alpha=1,"
                 f"fade=t=out:st={d - fade:.3f}:d={fade:.2f}:alpha=1,setsar=1[s{n}]")
        labels.append(f"[s{n}]")
    f.append(f"{''.join(labels)}concat=n={len(labels)}:v=1:a=0,format=rgba[txt]")
    f.append("[2:v]format=rgba,fade=t=in:st=0:d=0.6:alpha=1[hdr]")
    f.append("[bg][hdr]overlay=0:0:shortest=1[b1]")
    f.append("[b1][txt]overlay=0:0:eof_action=pass,format=yuv420p[v]")

    cmd += ["-filter_complex", ";".join(f), "-map", "[v]", "-map", "1:a",
            "-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
            "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out_path)]
    log("Rendering video with FFmpeg...")
    subprocess.run(cmd, check=True)
    return total


# ---------------------------------------------------------------------------
# YouTube upload
# ---------------------------------------------------------------------------
def upload_to_youtube(video_path, title, description, tags, privacy, category_id):
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    need = ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
    missing = [n for n in need if not os.getenv(n)]
    if missing:
        raise SystemExit(f"Missing YouTube secrets: {', '.join(missing)}")
    creds = Credentials(None, refresh_token=os.getenv("YT_REFRESH_TOKEN"),
                        client_id=os.getenv("YT_CLIENT_ID"),
                        client_secret=os.getenv("YT_CLIENT_SECRET"),
                        token_uri="https://oauth2.googleapis.com/token",
                        scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)
    body = {
        "snippet": {"title": title[:100], "description": description[:4900],
                    "tags": tags, "categoryId": str(category_id)},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False},
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log(f"Uploading... {int(status.progress() * 100)}%")
    return resp["id"]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="New Era Trading - Quran Shorts Bot")
    ap.add_argument("--no-upload", action="store_true", help="Make the video only (test mode)")
    ap.add_argument("--reciter", help="Override reciter key (or 'random')")
    ap.add_argument("--surah", help="Override surah number")
    ap.add_argument("--ayah-start", type=int)
    ap.add_argument("--ayah-end", type=int)
    args = ap.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("FFmpeg not found. On Windows run: winget install --id Gyan.FFmpeg -e  (then reopen the window)")

    cfg = load_config()
    plog = load_posted_log()
    already = posted_set(plog)
    log(f"Already posted: {len(already)} ayahs. Arabic shaping engine: {'RAQM' if USE_RAQM else 'basic + reshaper'}")

    reciter_key = choose_reciter(cfg, args.reciter)
    reciter_name = RECITERS[reciter_key]["name"]
    log(f"Reciter: {reciter_name}")

    forced = None
    if args.surah:
        forced = {"surah": args.surah, "ayah_start": args.ayah_start, "ayah_end": args.ayah_end}

    OUTPUT_DIR.mkdir(exist_ok=True)
    workdir = tempfile.mkdtemp(prefix="quranshort_")
    try:
        items = pick_ayahs(cfg, reciter_key, already, workdir, forced)
        surah = items[0]["surah"]
        ref = f"{surah}:{items[0]['ayah']}" + (f"-{items[-1]['ayah']}" if len(items) > 1 else "")
        log(f"Verses: Surah {SURAH_NAMES[surah - 1]} {ref}")

        for i in items:
            i["arabic"], i["english"] = fetch_ayah_text(i["surah"], i["ayah"])
            i["png"] = str(Path(workdir) / f"text_{i['ayah']}.png")
            make_ayah_png(i["png"], i["arabic"], i["english"], i["surah"], i["ayah"])
        header = str(Path(workdir) / "header.png")
        make_header_png(header, surah, reciter_name, cfg.get("watermark_text", ""))

        bg, bg_info = fetch_background(cfg, set(plog["backgrounds"][-60:]), workdir)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        out = OUTPUT_DIR / f"quran_{surah:03d}_{items[0]['ayah']:03d}_{stamp}.mp4"
        length = build_video(items, header, bg, out, float(cfg.get("overlay_darkness", 0.55)), workdir)
        log(f"Video ready: {out} ({length:.1f}s)")

        # Save a preview picture (used by the dashboard)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(min(2.5, length / 2)), "-i", str(out),
                        "-frames:v", "1", "-vf", "scale=360:-1", str(OUTPUT_DIR / "latest_preview.jpg")])
        (OUTPUT_DIR / "latest.txt").write_text(out.name, encoding="utf-8")

        upload = cfg.get("upload_enabled", True) and not args.no_upload
        if not upload:
            log("Test mode: video NOT uploaded and NOT added to posted_log.json.")
            return

        tags_line = " ".join(cfg.get("hashtags", []))
        description = (f"{cfg['description']}\n\n"
                       f"Surah {SURAH_NAMES[surah - 1]} ({ref})\n"
                       f"Reciter: {reciter_name}\n"
                       + (f"{bg_info['credit']}\n" if bg_info else "")
                       + f"\n{tags_line}")
        tags = [t.lstrip("#") for t in cfg.get("hashtags", [])] + [reciter_name, f"Surah {SURAH_NAMES[surah - 1]}"]
        title = cfg["title"].replace("{surah}", SURAH_NAMES[surah - 1]).replace("{ref}", ref).replace("{reciter}", reciter_name)
        log("Uploading to YouTube...")
        vid = upload_to_youtube(out, title, description, tags, cfg.get("privacy_status", "public"),
                                cfg.get("category_id", "22"))
        log(f"Uploaded! https://youtube.com/shorts/{vid}")

        today = dt.datetime.utcnow().isoformat(timespec="seconds") + "Z"
        for i in items:
            plog["posted"].append({"surah": i["surah"], "ayah": i["ayah"], "reciter": reciter_key,
                                   "video_id": vid, "date": today})
        if bg_info:
            plog["backgrounds"].append(bg_info["id"])
        save_posted_log(plog)
        log("posted_log.json updated.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()
