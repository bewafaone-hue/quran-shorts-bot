"""
Quran Shorts Bot
================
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
HTTP_HEADERS = {"User-Agent": "QuranShortsBot/1.0"}

# ---------------------------------------------------------------------------
# Reciters. "ummah_id" = id in UmmahAPI, "everyayah" = backup folder name on
# everyayah.com (UmmahAPI's audio links point there too).
# ---------------------------------------------------------------------------
RECITERS = {
    "yasser_al_dosari": {"name": "Yasser Al-Dosari", "ummah_id": 9,
                         "everyayah": "Yasser_Ad-Dussary_128kbps",
                    "mp3quran": (92, "https://cdn.mp3quran.net/audio/yasser-dosari/r1/")},
    "abdul_rahman_al_sudais": {"name": "Abdul Rahman Al-Sudais", "ummah_id": 2, "qurancom_id": 3,
                               "everyayah": "Abdurrahmaan_As-Sudais_192kbps",
                    "mp3quran": (54, "https://cdn.mp3quran.net/audio/abdulrahman-sudais/r1/")},
    "saad_al_ghamdi": {"name": "Saad Al-Ghamdi", "ummah_id": 6,
                       "everyayah": "Ghamadi_40kbps",
                    "mp3quran": (30, "https://cdn.mp3quran.net/audio/saad-ghamdi/r1/")},
    "maher_al_muaiqly": {"name": "Maher Al-Muaiqly", "ummah_id": 5,
                         "everyayah": "MaherAlMuaiqly128kbps",
                    "mp3quran": (102, "https://cdn.mp3quran.net/audio/maher-muaiqly/r1/")},
    "mishary_alafasy": {"name": "Mishary Alafasy", "ummah_id": 1, "qurancom_id": 7,
                        "everyayah": "Alafasy_128kbps",
                    "mp3quran": (123, "https://cdn.mp3quran.net/audio/mishary-alafasy/r1/")},
    "muhammad_al_luhaidan": {"name": "Muhammad Al-Luhaidan", "ummah_id": None, "everyayah": None,
                             "mp3quran": (107, "https://cdn.mp3quran.net/audio/muhammad-luhaidan/r1/")},
    "abdul_basit": {"name": "Abdul Basit Abdul Samad", "ummah_id": 3, "qurancom_id": 2,
                    "everyayah": "Abdul_Basit_Murattal_192kbps",
                    "mp3quran": (51, "https://cdn.mp3quran.net/audio/abdulbasit-abdulsamad/r1/")},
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

# Well-known passages, each with a reciter known for that recitation
# (chosen from what is most shared online for each reciter).
# Used once a day (the evening run). They repeat only after the whole list was used.
FAMOUS = [
    # Muhammad Al-Luhaidan
    (43, 68, 73, "muhammad_al_luhaidan"),    # Az-Zukhruf - "Enter Paradise"
    (40, 38, 40, "muhammad_al_luhaidan"),    # Ghafir - "this worldly life is only enjoyment"
    (33, 23, 24, "muhammad_al_luhaidan"),    # Al-Ahzab - "among the believers are men..."
    (33, 66, 68, "muhammad_al_luhaidan"),    # Al-Ahzab - "the day their faces are turned over in the Fire"
    (69, 19, 24, "muhammad_al_luhaidan"),    # Al-Haqqah - "here, read my record"
    (75, 26, 30, "muhammad_al_luhaidan"),    # Al-Qiyamah - "when the soul reaches the collarbones"
    (32, 15, 17, "muhammad_al_luhaidan"),    # As-Sajdah
    (19, 93, 95, "muhammad_al_luhaidan"),    # Maryam
    (73, 1, 5, "muhammad_al_luhaidan"),      # Al-Muzzammil
    # Yasser Al-Dosari
    (25, 63, 67, "yasser_al_dosari"),        # Al-Furqan - servants of the Most Merciful
    (39, 73, 75, "yasser_al_dosari"),        # Az-Zumar - "those who feared their Lord will be driven to Paradise"
    (39, 53, 54, "yasser_al_dosari"),        # Az-Zumar - do not despair of Allah's mercy
    (1, 1, 7, "yasser_al_dosari"),           # Al-Fatihah
    (93, 1, 11, "yasser_al_dosari"),         # Ad-Duhaa
    (21, 87, 88, "yasser_al_dosari"),        # Dua of Yunus
    # Maher Al-Muaiqly
    (1, 1, 7, "maher_al_muaiqly"),           # Al-Fatihah
    (94, 1, 8, "maher_al_muaiqly"),          # Ash-Sharh
    (67, 1, 5, "maher_al_muaiqly"),          # Al-Mulk opening
    (3, 190, 194, "maher_al_muaiqly"),       # Ali 'Imran - signs for people of understanding
    (59, 21, 24, "maher_al_muaiqly"),        # Al-Hashr - names of Allah
    # Mishary Alafasy
    (55, 1, 13, "mishary_alafasy"),          # Ar-Rahman opening
    (2, 255, 255, "mishary_alafasy"),        # Ayat al-Kursi
    (18, 1, 5, "mishary_alafasy"),           # Al-Kahf opening
    (112, 1, 4, "mishary_alafasy"),          # Al-Ikhlas
    (113, 1, 5, "mishary_alafasy"),          # Al-Falaq
    (114, 1, 6, "mishary_alafasy"),          # An-Nas
    # Abdul Basit Abdul Samad
    (1, 1, 7, "abdul_basit"),                # Al-Fatihah
    (55, 1, 13, "abdul_basit"),              # Ar-Rahman opening
    (97, 1, 5, "abdul_basit"),               # Al-Qadr
    # Abdul Rahman Al-Sudais
    (1, 1, 7, "abdul_rahman_al_sudais"),     # Al-Fatihah
    (13, 28, 29, "abdul_rahman_al_sudais"),  # Ar-Ra'd - hearts find rest
    # Saad Al-Ghamdi
    (2, 285, 286, "saad_al_ghamdi"),         # End of Al-Baqarah
    (36, 1, 9, "saad_al_ghamdi"),            # Ya-Sin opening
]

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
    "watermark_text": "",
    "caption_style": "random",
    "highlight_words": True,
    "famous_daily": True,
    "famous_from_hour": 17,
    "famous_max_duration_seconds": 120,
    "auto_max_video_seconds": 59,     # scheduled (automatic) videos are always shorter than 1 minute
    "famous_title": "{surah} | {reciter} | Beautiful Quran Recitation #shorts #quran",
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
PAUSE_RE = re.compile(r"[\u06D6-\u06DC]")   # small Quranic pause signs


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
        if _UMMAH_DOWN or not rec.get("ummah_id"):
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


def fetch_qurancom(surah, ayah, recitation_id):
    """quran.com: per-word Arabic text, audio link and exact word timings."""
    r = http_get(f"https://api.quran.com/api/v4/verses/by_key/{surah}:{ayah}",
                 params={"words": "true", "audio": recitation_id, "word_fields": "text_uthmani"}).json()
    v = r["verse"]
    words = [w["text_uthmani"] for w in v["words"] if w.get("char_type_name", "word") == "word"]
    audio = v["audio"]
    url = audio["url"]
    if url.startswith("//"):
        url = "https:" + url
    elif not url.startswith("http"):
        url = "https://verses.quran.com/" + url.lstrip("/")
    segs = []
    for seg in audio.get("segments") or []:
        if len(seg) >= 3:
            pos, start, end = seg[-3], seg[-2], seg[-1]
            segs.append((int(pos), start / 1000.0, end / 1000.0))
    return words, url, segs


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


_MP3Q_TIMING = {}


def mp3quran_cut(reciter_key, surah, ayah, path):
    """Cut one ayah out of mp3quran's full-surah recording using their verse timings."""
    read_id, folder = RECITERS[reciter_key]["mp3quran"]
    key = (read_id, surah)
    if key not in _MP3Q_TIMING:
        _MP3Q_TIMING[key] = http_get("https://mp3quran.net/api/v3/ayat_timing",
                                     params={"surah": surah, "read": read_id}).json()
    t = next(x for x in _MP3Q_TIMING[key] if int(x["ayah"]) == ayah)
    start, end = t["start_time"] / 1000.0, t["end_time"] / 1000.0
    if end - start < 0.3:
        raise RuntimeError("timing too short")
    url = f"{folder}{surah:03d}.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", url,
                    "-t", f"{end - start + 0.15:.3f}", "-af", "afade=t=out:st=%.3f:d=0.15" % (end - start),
                    "-c:a", "libmp3lame", "-b:a", "160k", str(path)], check=True, timeout=180)
    if Path(path).stat().st_size < 1000:
        raise RuntimeError("cut failed")


def grab_ayah(reciter_key, surah, ayah, workdir):
    """Download one ayah's audio. Uses quran.com (exact word timings) when the reciter has it."""
    p = Path(workdir) / f"{reciter_key}_{surah:03d}{ayah:03d}.mp3"
    item = {"surah": surah, "ayah": ayah, "audio": str(p)}
    qid = RECITERS[reciter_key].get("qurancom_id")
    if qid:
        try:
            words, url, segs = fetch_qurancom(surah, ayah, qid)
            if not p.exists():
                download(url, p)
            item.update(qc_words=words, segments=segs)
        except Exception as e:
            log(f"quran.com audio failed for {surah}:{ayah} ({e}); using the normal source.")
            item.pop("qc_words", None)
            if p.exists():
                p.unlink()
    rec = RECITERS[reciter_key]
    if not p.exists() and rec.get("everyayah"):
        try:
            download(audio_url(reciter_key, surah, ayah), p)
        except Exception as e:
            if not rec.get("mp3quran"):
                raise
            log(f"Verse audio failed ({e}); cutting it from mp3quran instead.")
    if not p.exists():
        mp3quran_cut(reciter_key, surah, ayah, p)
    item["duration"] = ffprobe_duration(p)
    return item


def pick_famous(cfg, plog, workdir, cap=None):
    """Pick the next famous passage that was not used in the current cycle.
    cap = longest allowed recitation in seconds (automatic runs); None = no 1-minute limit (manual runs).
    Returns (reciter_key, items) or (None, None) if no famous passage fits the cap."""
    used = {tuple(x) for x in plog.get("famous_used", [])}
    choices = [f for f in FAMOUS if (f[0], f[1], f[3]) not in used]
    if not choices:
        log("All famous passages used once - starting a new cycle.")
        plog["famous_used"] = []
        choices = list(FAMOUS)
    random.shuffle(choices)
    max_len = float(cfg.get("famous_max_duration_seconds", 120))
    if cap is not None:
        max_len = min(max_len, cap)
    for surah, a1, a2, reciter_key in choices[:8]:
        items, total = [], 0.0
        for a in range(a1, a2 + 1):
            it = grab_ayah(reciter_key, surah, a, workdir)
            if total + it["duration"] > max_len:
                break
            items.append(it)
            total += it["duration"]
        if items:
            if items[-1]["ayah"] < a2:
                log(f"Famous passage {surah}:{a1}-{a2} trimmed to {surah}:{a1}-{items[-1]['ayah']} "
                    f"({total:.0f}s) to stay under the time limit.")
            return reciter_key, items
        log(f"Famous passage {surah}:{a1} is longer than {max_len:.0f}s by itself - trying another.")
    return None, None


def pick_ayahs(cfg, reciter_key, already, workdir, forced=None, cap=None):
    """
    Returns list of dicts: {surah, ayah, audio, duration}.
    Keeps adding consecutive ayahs while total length <= max_duration_seconds.
    """
    max_len = float(cfg.get("max_duration_seconds", 58))
    if cap is not None:
        max_len = min(max_len, cap)      # automatic runs: never 1 minute or longer
    max_n = int(cfg.get("max_ayahs_per_video", 4))

    def grab(surah, ayah):
        return grab_ayah(reciter_key, surah, ayah, workdir)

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
                if cap is not None and total > cap:
                    kept, t = [], 0.0
                    for it in items:
                        if t + it["duration"] > cap:
                            break
                        kept.append(it)
                        t += it["duration"]
                    if kept:
                        log(f"Automatic run: range trimmed to {s}:{kept[0]['ayah']}-{kept[-1]['ayah']} "
                            f"({t:.0f}s) to stay under 1 minute.")
                        return kept
                    log("Automatic run: the first chosen ayah is over 1 minute by itself - picking random ayahs instead.")
                else:
                    if total > max_len + 2:
                        log(f"Note: range is {total:.0f}s long (manual run - no 1-minute limit).")
                    return items
            else:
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

# Caption styles. "random" in config.json picks one per video.
#   done     = colour of words already read      upcoming = words not read yet
#   current  = the word being read now           glow     = soft glow around the current word
#   card     = dark rounded box behind the text  underline = bar under the current word
STYLES = {
    "classic":  {"done": (255, 255, 255, 255), "upcoming": (255, 255, 255, 255), "current": (242, 205, 120, 255),
                 "glow": True, "card": False, "underline": False, "accent": (232, 200, 130)},
    "karaoke":  {"done": (255, 255, 255, 255), "upcoming": (255, 255, 255, 110), "current": (255, 214, 110, 255),
                 "glow": True, "card": False, "underline": False, "accent": (255, 214, 110)},
    "card":     {"done": (245, 245, 245, 255), "upcoming": (245, 245, 245, 255), "current": (255, 205, 105, 255),
                 "glow": False, "card": True, "underline": False, "accent": (255, 205, 105)},
    "minimal":  {"done": (255, 255, 255, 235), "upcoming": (255, 255, 255, 235), "current": (255, 255, 255, 255),
                 "glow": False, "card": False, "underline": True, "accent": (200, 200, 200)},
    "emerald":  {"done": (255, 255, 255, 255), "upcoming": (255, 255, 255, 140), "current": (120, 230, 170, 255),
                 "glow": True, "card": False, "underline": False, "accent": (120, 230, 170)},
}


def font(name, size):
    return ImageFont.truetype(str(FONTS_DIR / name), size,
                              layout_engine=ImageFont.Layout.RAQM if USE_RAQM else ImageFont.Layout.BASIC)


def prepare_arabic(text):
    """With RAQM the font engine shapes the letters. Without it, we shape them ourselves."""
    if USE_RAQM:
        return text, {"direction": "rtl", "language": "ar"}
    import arabic_reshaper
    from bidi.algorithm import get_display
    reshaper = arabic_reshaper.ArabicReshaper({"delete_harakat": False, "support_ligatures": True})
    return get_display(reshaper.reshape(text)), {}


def text_width(draw, text, fnt, **kw):
    box = draw.textbbox((0, 0), text, font=fnt, **kw)
    return box[2] - box[0]


def wrap_words(draw, words, fnt, max_w, arabic=False):
    lines, cur = [], []
    for w in words:
        test = " ".join(cur + [w])
        t, kw = prepare_arabic(test) if arabic else (test, {})
        if cur and text_width(draw, t, fnt, **kw) > max_w:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


def arabic_words(text):
    """Split Arabic into words, keeping small pause marks glued to the word before them."""
    merged = []
    for w in text.split():
        if merged and not re.search(r"[\u0621-\u064A\u0671-\u06D3]", w):
            merged[-1] += w
        else:
            merged.append(w)
    return merged


def fit_words(draw, words, font_name, max_w, max_h, start, minimum, spacing, arabic=False):
    """Biggest font size where the wrapped words fit inside the box. Returns font, lines (lists of words), line height."""
    size = start
    while True:
        fnt = font(font_name, size)
        lines = wrap_words(draw, words, fnt, max_w, arabic)
        line_h = int(size * spacing)
        if len(lines) * line_h <= max_h or size <= minimum:
            return fnt, lines, line_h
        size -= 4


def draw_lines_with_shadow(canvas, lines, fnt, y, line_h, fill, shadow=True):
    """Centered plain (left-to-right) text lines with a soft shadow."""
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d, sd = ImageDraw.Draw(layer), ImageDraw.Draw(shadow_layer)
    for i, line in enumerate(lines):
        w = text_width(d, line, fnt)
        x = (W - w) // 2
        yy = y + i * line_h
        d.text((x, yy), line, font=fnt, fill=fill)
        if shadow:
            sd.text((x + 3, yy + 4), line, font=fnt, fill=(0, 0, 0, 200))
    if shadow:
        canvas.alpha_composite(shadow_layer.filter(ImageFilter.GaussianBlur(6)))
    canvas.alpha_composite(layer)


def make_header_png(path, surah, reciter_name, watermark, accent=(232, 200, 130)):
    """Top title (surah + reciter) and optional watermark. Stays on screen the whole video."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    draw_lines_with_shadow(img, [f"Surah {SURAH_NAMES[surah - 1]}"], font("Lato-Bold.ttf", 50), 200, 60, accent + (255,))
    d.line([(W // 2 - 90, 278), (W // 2 + 90, 278)], fill=accent + (180,), width=3)
    draw_lines_with_shadow(img, [f"Recited by {reciter_name}"], font("Lato-Italic.ttf", 36), 298, 44, (235, 235, 235, 235))
    # ---- WATERMARK: text comes from "watermark_text" in config.json (empty = no watermark) ----
    if watermark:
        draw_lines_with_shadow(img, [watermark], font("Lato-Bold.ttf", 30), 1560, 36, (255, 255, 255, 150))
    img.save(path)


def word_timeline(item, n_words):
    """Start time (seconds, inside this ayah's audio) of each word.
    Exact from quran.com when available, otherwise estimated from word length."""
    segs = item.get("segments")
    if segs and item.get("qc_words") and len(item["qc_words"]) == n_words:
        starts = [None] * n_words
        for pos, st, _en in segs:
            if 1 <= pos <= n_words and starts[pos - 1] is None:
                starts[pos - 1] = st
        last = 0.0
        for i in range(n_words):                 # fill any gaps
            if starts[i] is None:
                starts[i] = last
            last = starts[i]
        return starts, True
    dur = item["duration"]
    lead = min(0.35, dur * 0.05)
    usable = max(0.5, dur * 0.95 - lead)
    words = item["words"]
    weights = [len(HARAKAT_RE.sub("", w)) + 1.5 for w in words]
    total = sum(weights)
    starts, t = [], lead
    for wgt in weights:
        starts.append(t)
        t += usable * wgt / total
    return starts, False


def render_ayah_frames(item, style, highlight, workdir):
    """Draw the text for one ayah. Returns [(png_path, seconds), ...] covering the ayah's audio."""
    words = item["words"]
    img0 = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d0 = ImageDraw.Draw(img0)
    max_w = W - 160
    arabic_font = "AmiriQuran-Regular.ttf" if USE_RAQM else "Amiri-Regular.ttf"
    afont, alines, aline_h = fit_words(d0, words, arabic_font, max_w, 560, 96, 46, 1.75, arabic=True)
    efont, elines_w, eline_h = fit_words(d0, item["english"].split(), "Lato-Regular.ttf", max_w, 380, 46, 28, 1.35)
    elines = [" ".join(l) for l in elines_w]
    gap = 70
    block_h = len(alines) * aline_h + gap + len(elines) * eline_h + 70
    top = 420 + max(0, (1080 - block_h) // 2)

    # Position every Arabic word (right-to-left)
    space = text_width(d0, " ", afont) or int(afont.size * 0.28)
    baseline = d0.textbbox((0, 0), prepare_arabic("ا")[0], font=afont, **prepare_arabic("ا")[1])[3]
    boxes = []   # (shaped_text, kw, x, y, w)
    for li, line in enumerate(alines):
        shaped = [prepare_arabic(PAUSE_RE.sub("", w)) for w in line]
        widths = [text_width(d0, t, afont, **kw) for t, kw in shaped]
        line_w = sum(widths) + space * (len(line) - 1)
        x_right = (W + line_w) // 2
        y = top + li * aline_h
        for (t, kw), w, raw in zip(shaped, widths, line):
            boxes.append((t, kw, x_right - w, y, w, PAUSE_RE.findall(raw)))
            x_right -= w + space

    mfont = font("AmiriQuran-Regular.ttf" if USE_RAQM else "Amiri-Regular.ttf", max(26, int(afont.size * 0.6)))

    # Base layer: card, shadows, English, verse number
    base = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if style["card"]:
        card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(card).rounded_rectangle([50, top - 50, W - 50, top + block_h + 10], radius=40, fill=(0, 0, 0, 120))
        base.alpha_composite(card)
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    for t, kw, x, y, w, _m in boxes:
        sd.text((x + 3, y + 4), t, font=afont, fill=(0, 0, 0, 200), **kw)
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
    ey = top + len(alines) * aline_h + gap
    draw_lines_with_shadow(base, elines, efont, ey, eline_h, (225, 225, 225, 255))
    draw_lines_with_shadow(base, [f"[ {item['surah']}:{item['ayah']} ]"], font("Lato-Bold.ttf", 34),
                           ey + len(elines) * eline_h + 30, 40, style["accent"] + (230,))

    def frame(current):
        img = base.copy()
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dl = ImageDraw.Draw(layer)
        for i, (t, kw, x, y, w, marks) in enumerate(boxes):
            if current < 0:
                fill = style["done"]
            elif i < current:
                fill = style["done"]
            elif i == current:
                fill = style["current"]
            else:
                fill = style["upcoming"]
            dl.text((x, y), t, font=afont, fill=fill, **kw)
            if marks:   # pause sign (e.g. \u06da) drawn small, above the end of the word
                mt, mkw = prepare_arabic("\u00a0" + marks[0])     # no-break space = invisible base
                mw = text_width(dl, mt, mfont, **mkw)
                dl.text((x - mw // 2, y - int(afont.size * 0.05)), mt, font=mfont, fill=style["accent"] + (235,), **mkw)
        if current >= 0 and (style["glow"] or style["underline"]):
            t, kw, x, y, w, _m = boxes[current]
            if style["glow"]:
                pad = 40
                gl = Image.new("RGBA", (w + 2 * pad, aline_h + 2 * pad), (0, 0, 0, 0))
                ImageDraw.Draw(gl).text((pad, pad), t, font=afont, fill=style["current"][:3] + (170,), **kw)
                img.alpha_composite(gl.filter(ImageFilter.GaussianBlur(12)), (max(0, x - pad), max(0, y - pad)))
            if style["underline"]:
                uy = y + baseline + int(afont.size * 0.22)
                dl.rounded_rectangle([x, uy, x + w, uy + 6], radius=3, fill=style["accent"] + (255,))
        img.alpha_composite(layer)
        return img

    dur = item["duration"]
    stem = Path(workdir) / f"t_{item['surah']}_{item['ayah']}"
    if not highlight:
        p = f"{stem}_all.png"
        frame(-1).save(p)
        return [(p, dur)], False
    starts, exact = word_timeline(item, len(boxes))
    frames = []
    if starts[0] > 0.05:
        p = f"{stem}_pre.png"
        frame(-1).save(p)
        frames.append((p, starts[0]))
    for i, st in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else dur
        if end - st <= 0.01:
            continue
        p = f"{stem}_{i:03d}.png"
        frame(i).save(p)
        frames.append((p, end - st))
    return frames, exact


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
    total = sum(i["duration"] for i in items) + tail

    # 2) Text track: every caption picture with how long it stays on screen
    frames = [f for i in items for f in i["frames"]]
    p_last, d_last = frames[-1]
    frames[-1] = (p_last, d_last + tail)
    txt_list = Path(workdir) / "text_list.txt"
    lines = []
    for p, d in frames:
        lines.append(f"file '{Path(p).as_posix()}'\nduration {max(d, 0.034):.3f}\n")
    lines.append(f"file '{Path(frames[-1][0]).as_posix()}'\n")
    txt_list.write_text("".join(lines), encoding="utf-8")

    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stats"]
    if background:
        cmd += ["-stream_loop", "-1", "-i", background]
    else:
        cmd += ["-f", "lavfi", "-i", f"color=c=0x0d1321:s={W}x{H}:r={FPS}"]
    cmd += ["-i", str(audio), "-loop", "1", "-i", header_png,
            "-f", "concat", "-safe", "0", "-i", str(txt_list)]
    f = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},"
         f"drawbox=x=0:y=0:w=iw:h=ih:color=black@{darkness}:t=fill,vignette=PI/5[bg]",
         f"[3:v]fps={FPS},format=rgba,setsar=1[txt]",
         "[2:v]format=rgba,fade=t=in:st=0:d=0.6:alpha=1[hdr]",
         "[bg][hdr]overlay=0:0:shortest=1[b1]",
         "[b1][txt]overlay=0:0:eof_action=repeat,format=yuv420p[v]"]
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
def is_famous_run(cfg, mode):
    if mode in ("famous", "normal"):
        return mode == "famous"
    if not cfg.get("famous_daily", True):
        return False
    try:
        from zoneinfo import ZoneInfo
        hour = dt.datetime.now(ZoneInfo("America/Chicago")).hour
    except Exception:
        hour = (dt.datetime.utcnow().hour - 6) % 24
    return hour >= int(cfg.get("famous_from_hour", 17))   # the evening run


def main():
    ap = argparse.ArgumentParser(description="Quran Shorts Bot")
    ap.add_argument("--no-upload", action="store_true", help="Make the video only (test mode)")
    ap.add_argument("--reciter", help="Override reciter key (or 'random')")
    ap.add_argument("--surah", help="Override surah number")
    ap.add_argument("--ayah-start", type=int)
    ap.add_argument("--ayah-end", type=int)
    ap.add_argument("--mode", choices=["auto", "normal", "famous"], default="auto",
                    help="famous = a well-known passage by its famous reciter (auto: the evening run)")
    ap.add_argument("--style", help="Caption style: " + ", ".join(STYLES) + " or random")
    ap.add_argument("--manual", action="store_true",
                    help="Manual run (GitHub 'Run workflow' button): no 1-minute limit. "
                         "Without it (scheduled runs) every video is kept under 1 minute.")
    args = ap.parse_args()

    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise SystemExit("FFmpeg not found. On Windows run: winget install --id Gyan.FFmpeg -e  (then reopen the window)")

    cfg = load_config()
    plog = load_posted_log()
    plog.setdefault("famous_used", [])
    already = posted_set(plog)
    log(f"Already posted: {len(already)} ayahs. Arabic shaping engine: {'RAQM' if USE_RAQM else 'basic + reshaper'}")

    famous = (not args.surah) and is_famous_run(cfg, args.mode)
    style_name = args.style or cfg.get("caption_style", "random")
    if style_name not in STYLES:
        style_name = random.choice(list(STYLES))
    style = STYLES[style_name]
    highlight = bool(cfg.get("highlight_words", True))

    # Scheduled (automatic) runs: whole video under 1 minute (0.8 s end pause included).
    # GitHub tells us how the run started: "schedule" = automatic, "workflow_dispatch" = Run workflow button.
    manual = args.manual or os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
    cap = None if manual else float(cfg.get("auto_max_video_seconds", 59)) - 1.0
    log("Length limit: " + ("none (manual run)" if cap is None else f"under 1 minute (recitation up to {cap:.0f}s)"))

    OUTPUT_DIR.mkdir(exist_ok=True)
    workdir = tempfile.mkdtemp(prefix="quranshort_")
    try:
        items = None
        if famous:
            reciter_key, items = pick_famous(cfg, plog, workdir, cap)
            if items:
                log("Famous recitation of the day")
            else:
                log("No famous passage fits under 1 minute - posting regular verses instead.")
                famous = False
        if not items:
            reciter_key = choose_reciter(cfg, args.reciter)
            forced = None
            if args.surah:
                forced = {"surah": args.surah, "ayah_start": args.ayah_start, "ayah_end": args.ayah_end}
            items = pick_ayahs(cfg, reciter_key, already, workdir, forced, cap)
        reciter_name = RECITERS[reciter_key]["name"]
        surah = items[0]["surah"]
        ref = f"{surah}:{items[0]['ayah']}" + (f"-{items[-1]['ayah']}" if len(items) > 1 else "")
        log(f"Reciter: {reciter_name} | Verses: Surah {SURAH_NAMES[surah - 1]} {ref} | Caption style: {style_name}")

        exact_all = True
        for i in items:
            arabic, i["english"] = fetch_ayah_text(i["surah"], i["ayah"])
            i["words"] = i.get("qc_words") or arabic_words(arabic)
            i["frames"], exact = render_ayah_frames(i, style, highlight, workdir)
            exact_all = exact_all and exact
        if highlight:
            log("Word highlight timing: " + ("exact (quran.com)" if exact_all else "estimated"))
        header = str(Path(workdir) / "header.png")
        make_header_png(header, surah, reciter_name, cfg.get("watermark_text", ""), style["accent"])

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
        title_tpl = cfg.get("famous_title") if famous and cfg.get("famous_title") else cfg["title"]
        title = title_tpl.replace("{surah}", f"Surah {SURAH_NAMES[surah - 1]}" if famous else SURAH_NAMES[surah - 1]) \
                         .replace("{ref}", ref).replace("{reciter}", reciter_name)
        log("Uploading to YouTube...")
        vid = upload_to_youtube(out, title, description, tags, cfg.get("privacy_status", "public"),
                                cfg.get("category_id", "22"))
        log(f"Uploaded! https://youtube.com/shorts/{vid}")

        today = dt.datetime.utcnow().isoformat(timespec="seconds") + "Z"
        for i in items:
            plog["posted"].append({"surah": i["surah"], "ayah": i["ayah"], "reciter": reciter_key,
                                   "video_id": vid, "date": today, **({"famous": True} if famous else {})})
        if famous:
            plog["famous_used"].append([items[0]["surah"], items[0]["ayah"], reciter_key])
        if bg_info:
            plog["backgrounds"].append(bg_info["id"])
        save_posted_log(plog)
        log("posted_log.json updated.")
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    main()
