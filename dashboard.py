"""
Quran Shorts Dashboard
========================================
A small website that edits config.json (reciter, surah, etc.).

Run on your PC:  double-click 2_start_dashboard.bat  (or: python dashboard.py)
Then open:       http://127.0.0.1:5000

Optional settings in your .env file:
  GITHUB_TOKEN=...       lets the dashboard save config.json straight to GitHub
  GITHUB_REPO=you/repo   e.g. mehroze/quran-shorts-bot
  DASHBOARD_PASSWORD=... asks for a password (use this if you host it online)
"""

import base64
import json
import os
import subprocess
import sys
import threading
from functools import wraps
from pathlib import Path

import requests
from flask import Flask, Response, jsonify, render_template, request, send_from_directory

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import upload_bot as bot

app = Flask(__name__)
BASE = Path(__file__).resolve().parent

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.getenv("GITHUB_REPO", "").strip()
GITHUB_BRANCH = os.getenv("GITHUB_BRANCH", "main").strip()
PASSWORD = os.getenv("DASHBOARD_PASSWORD", "").strip()

test_job = {"running": False, "log": "", "video": None}


# ---------- optional password ----------
def protected(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if PASSWORD:
            auth = request.authorization
            if not auth or auth.password != PASSWORD:
                return Response("Password required", 401,
                                {"WWW-Authenticate": 'Basic realm="Quran Shorts Dashboard"'})
        return f(*a, **kw)
    return wrapper


# ---------- GitHub helpers ----------
def gh_headers():
    return {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}


def github_get_file(path):
    r = requests.get(f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}",
                     headers=gh_headers(), params={"ref": GITHUB_BRANCH}, timeout=20)
    if r.status_code == 200:
        j = r.json()
        return base64.b64decode(j["content"]).decode("utf-8"), j["sha"]
    return None, None


def github_put_file(path, text, message):
    _, sha = github_get_file(path)
    body = {"message": message, "branch": GITHUB_BRANCH,
            "content": base64.b64encode(text.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    r = requests.put(f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}",
                     headers=gh_headers(), json=body, timeout=20)
    if r.status_code not in (200, 201):
        raise RuntimeError(f"GitHub said {r.status_code}: {r.text[:200]}")


# ---------- pages ----------
@app.route("/")
@protected
def index():
    return render_template("index.html", github=bool(GITHUB_TOKEN and GITHUB_REPO), repo=GITHUB_REPO)


@app.route("/api/options")
@protected
def options():
    reciters = [{"key": "random", "name": "Random (different each video)"}] + \
               [{"key": k, "name": v["name"]} for k, v in bot.RECITERS.items()]
    surahs = [{"number": i + 1, "name": n, "ayahs": bot.AYAH_COUNTS[i]} for i, n in enumerate(bot.SURAH_NAMES)]
    styles = [{"key": "random", "name": "Random (different each video)"}] + \
             [{"key": k, "name": k.capitalize()} for k in bot.STYLES]
    return jsonify(reciters=reciters, surahs=surahs, styles=styles)


@app.route("/api/config", methods=["GET"])
@protected
def get_config():
    cfg = bot.load_config()
    source = "local file"
    if GITHUB_TOKEN and GITHUB_REPO:
        try:
            text, _ = github_get_file("config.json")
            if text:
                cfg = {**bot.DEFAULT_CONFIG, **json.loads(text)}
                source = "GitHub"
        except Exception as e:
            source = f"local file (GitHub error: {e})"
    plog = bot.load_posted_log()
    return jsonify(config=cfg, source=source, posted_count=len(plog["posted"]),
                   recent=plog["posted"][-10:][::-1])


@app.route("/api/config", methods=["POST"])
@protected
def save_config():
    new = request.get_json(force=True)
    cfg = bot.load_config()
    allowed = ["reciter", "surah", "ayah_start", "ayah_end", "max_duration_seconds",
               "caption_style", "highlight_words", "famous_daily",
               "watermark_text", "overlay_darkness", "background_themes", "upload_enabled",
               "title", "description", "hashtags", "privacy_status"]
    for k in allowed:
        if k in new:
            cfg[k] = new[k]
    # basic checks
    if cfg["reciter"] != "random" and cfg["reciter"] not in bot.RECITERS:
        return jsonify(ok=False, message="Unknown reciter"), 400
    if cfg["surah"] not in ("random", None, ""):
        s = int(cfg["surah"])
        if not 1 <= s <= 114:
            return jsonify(ok=False, message="Surah must be 1-114"), 400
        for k in ("ayah_start", "ayah_end"):
            if cfg.get(k):
                cfg[k] = max(1, min(int(cfg[k]), bot.AYAH_COUNTS[s - 1]))
    else:
        cfg["surah"], cfg["ayah_start"], cfg["ayah_end"] = "random", None, None

    text = json.dumps(cfg, indent=2, ensure_ascii=False)
    bot.CONFIG_FILE.write_text(text, encoding="utf-8")
    msg = "Saved to config.json on this computer."
    if GITHUB_TOKEN and GITHUB_REPO:
        try:
            github_put_file("config.json", text, "Dashboard: update config.json")
            msg += " Also saved to GitHub - the next scheduled video will use it."
        except Exception as e:
            msg += f" GitHub save FAILED: {e}"
    else:
        msg += " Remember to push config.json to GitHub (GitHub Desktop: Commit + Push)."
    return jsonify(ok=True, message=msg)


# ---------- test video (runs on this computer) ----------
def run_test(args):
    test_job.update(running=True, log="", video=None)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.Popen([sys.executable, str(BASE / "upload_bot.py"), "--no-upload", *args],
                            cwd=BASE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace", env=env)
    for line in proc.stdout:
        test_job["log"] += line.replace("\r", "\n")
    proc.wait()
    latest = BASE / "output" / "latest.txt"
    if proc.returncode == 0 and latest.exists():
        test_job["video"] = latest.read_text(encoding="utf-8").strip()
    test_job["log"] += f"\nFinished (exit code {proc.returncode})."
    test_job["running"] = False


@app.route("/api/test", methods=["POST"])
@protected
def start_test():
    if test_job["running"]:
        return jsonify(ok=False, message="A test is already running.")
    d = request.get_json(force=True) or {}
    args = []
    if d.get("reciter"):
        args += ["--reciter", d["reciter"]]
    if d.get("caption_style"):
        args += ["--style", d["caption_style"]]
    args += ["--mode", "famous" if d.get("test_famous") else "normal"]
    if d.get("surah") not in (None, "", "random"):
        args += ["--surah", str(d["surah"])]
        if d.get("ayah_start"):
            args += ["--ayah-start", str(d["ayah_start"]), "--ayah-end", str(d.get("ayah_end") or d["ayah_start"])]
    threading.Thread(target=run_test, args=(args,), daemon=True).start()
    return jsonify(ok=True, message="Test video started...")


@app.route("/api/test/status")
@protected
def test_status():
    return jsonify(running=test_job["running"], log=test_job["log"][-6000:], video=test_job["video"])


@app.route("/output/<path:name>")
@protected
def output_file(name):
    return send_from_directory(BASE / "output", name)


# ---------- run the real bot on GitHub now ----------
@app.route("/api/run-github", methods=["POST"])
@protected
def run_github():
    if not (GITHUB_TOKEN and GITHUB_REPO):
        return jsonify(ok=False, message="Add GITHUB_TOKEN and GITHUB_REPO to .env first.")
    r = requests.post(f"https://api.github.com/repos/{GITHUB_REPO}/actions/workflows/schedule.yml/dispatches",
                      headers=gh_headers(), json={"ref": GITHUB_BRANCH}, timeout=20)
    if r.status_code == 204:
        return jsonify(ok=True, message="Started! Watch it in your repo's Actions tab (takes 2-4 minutes).")
    return jsonify(ok=False, message=f"GitHub said {r.status_code}: {r.text[:200]}")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    print(f"\n  Quran Shorts Dashboard\n  Open http://127.0.0.1:{port} in your browser\n")
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=port, debug=False)
