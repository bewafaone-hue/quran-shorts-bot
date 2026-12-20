# Quran Shorts Bot — The Quran Hub

Makes a vertical Quran YouTube Short (1080x1920) and uploads it 3 times a day.
Each Short has a calm background, Arabic text, the English translation, the surah name and the reciter.
A small web dashboard lets you choose the reciter and the verses.

---

## What's in the folder

```
quran-shorts-bot/
├── 1_setup.bat                  ← double-click first (installs everything)
├── 2_start_dashboard.bat        ← opens the control page in your browser
├── 3_make_test_video.bat        ← makes a test video, no upload
├── 4_get_youtube_token.bat      ← connects your YouTube channel (one time)
├── 5_post_now_from_this_pc.bat  ← makes AND uploads one video from your PC
├── upload_bot.py                ← the bot (makes + uploads the video)
├── dashboard.py                 ← the control page (Flask)
├── templates/index.html         ← how the control page looks
├── get_youtube_token.py         ← used by 4_get_youtube_token.bat
├── config.json                  ← your settings (the dashboard edits this)
├── posted_log.json              ← verses already posted (never repeated)
├── fonts/                       ← Amiri Quran (Arabic) + Lato (English), free OFL fonts
├── .env.example                 ← template for your secret keys
└── .github/workflows/schedule.yml  ← GitHub runs the bot 3x per day
```

---

## Part 1 — Get your free keys

### A. Background video key (Pixabay or Pexels)
Pexels paused new API keys in late 2026, so use **Pixabay** (free):
1. Sign up at https://pixabay.com and log in.
2. Open https://pixabay.com/api/docs/ — your key is shown in the "Parameters" section (`key`). Copy it.
3. Put it in `.env` as `PIXABAY_API_KEY=` and in GitHub Secrets as `PIXABAY_API_KEY`.
(If you already have a Pexels key, `PEXELS_API_KEY` still works and is tried first.)

### B. YouTube access (Google Cloud)
1. Go to https://console.cloud.google.com/ and create a new project, e.g. `Quran Shorts`.
2. Menu → **APIs & Services → Library** → search **YouTube Data API v3** → **Enable**.
3. **APIs & Services → OAuth consent screen** (also called "Google Auth Platform"):
   - User type: **External**. App name: `Quran Shorts Bot`. Add your email.
   - Under **Audience / Test users**, add the Gmail that owns your YouTube channel.
   - Then click **Publish app** (set status to **In production**).
     *Why:* while the app is in "Testing", Google expires your login after 7 days and the bot stops.
     You will see an "unverified app" warning when you log in — that's normal for your own app. Click **Advanced → Go to Quran Shorts Bot**.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID**
   - Application type: **Desktop app** → Create → **Download JSON**.
5. Rename the downloaded file to `client_secret.json` and put it in the bot folder.
   (It is listed in `.gitignore`, so it will NOT be uploaded to GitHub.)

---

## Part 2 — Run it on your Windows PC

1. Install **Python 3.11 or newer** from https://www.python.org/downloads/
   → tick **"Add python.exe to PATH"** on the first screen.
2. Double-click **`1_setup.bat`**. It installs the packages and FFmpeg (using `winget`).
   If it installed FFmpeg, close the window when it's done.
3. Open the new **`.env`** file with Notepad and paste your Pexels key after `PEXELS_API_KEY=`. Save.
4. Double-click **`3_make_test_video.bat`**. After 1–2 minutes the `output` folder opens with your test MP4.
5. Double-click **`4_get_youtube_token.bat`** → a browser opens → log in → **Allow**.
   The window prints `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN` and also saves them in `.env`.
   Keep this window open — you'll copy these into GitHub next.
6. Double-click **`2_start_dashboard.bat`**. Your browser opens **http://127.0.0.1:5000**.
   - Pick a reciter (or **Random**), pick verses (or **Random**), click **Save settings**.
   - Click **Make test video (no upload)** to see a preview right in the page.

> Windows note: on your PC the Arabic uses a simpler text engine and the **Amiri** font.
> On GitHub (the real uploads) it uses the full engine and the **Amiri Quran** font, which looks best.

---

## Part 3 — Put it on GitHub so it runs by itself

1. Create a **new private repository** on GitHub, e.g. `quran-shorts-bot` (don't add a README).
2. Open **GitHub Desktop** → **File → Add local repository** → choose the bot folder
   → it offers to "create a repository" → yes → **Publish repository** → pick the repo / keep **Private**.
   (Check that `.env` and `client_secret.json` are **not** in the list of files — they shouldn't be.)
3. On GitHub, open the repo → **Settings → Secrets and variables → Actions → New repository secret**.
   Add these 4 secrets (name must match exactly):

   | Secret name | Where it comes from |
   |---|---|
   | `PIXABAY_API_KEY` | Pixabay API docs page (or `PEXELS_API_KEY` if you have one) |
   | `YT_CLIENT_ID` | printed by `4_get_youtube_token.bat` |
   | `YT_CLIENT_SECRET` | printed by `4_get_youtube_token.bat` |
   | `YT_REFRESH_TOKEN` | printed by `4_get_youtube_token.bat` |

4. Repo → **Settings → Actions → General → Workflow permissions** → select **Read and write permissions** → Save.
   (The bot needs this to save `posted_log.json` after each upload.)
5. Repo → **Actions** tab → **Quran Shorts Bot** → **Run workflow**. Wait 2–4 minutes.
   - Green check = uploaded. Click the run to see the YouTube link in the log.
   - The finished MP4 is also attached to the run for 3 days (under "Artifacts").
6. That's it. It now runs at **8:15 AM, 12:30 PM and 7:15 PM CST** every day.

**Daylight saving:** GitHub uses UTC. In summer (CDT) the times become 9:15 AM, 1:30 PM and 8:15 PM Houston time.
To keep the same clock time in summer, change the hours in `schedule.yml` to `13`, `17` and `0`.

**Important:** the bot commits `posted_log.json` to GitHub after each upload. Before you change anything on your PC,
click **Fetch origin → Pull** in GitHub Desktop, so you have the latest log.

---

## Part 4 — How the dashboard talks to the bot

The bot on GitHub reads `config.json` **from the repo**. There are two ways to get your dashboard changes there:

**Easy way:** after you click Save, open GitHub Desktop → **Commit** → **Push**.

**Automatic way (recommended):** let the dashboard save straight to GitHub.
1. GitHub → your profile picture → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Repository access: **Only select repositories** → your bot repo.
   Permissions: **Contents: Read and write**, **Actions: Read and write**.
3. Put these in your `.env`:
   ```
   GITHUB_TOKEN=github_pat_xxxxxxxx
   GITHUB_REPO=yourname/quran-shorts-bot
   ```
4. Restart the dashboard. Now **Save settings** updates GitHub directly, and a green
   **Post one now (GitHub)** button appears to trigger a real upload immediately.

---

## Part 5 — Host the dashboard online (free) — optional

So you can change the reciter from your phone.

**Recommended: Render.com (free plan)**
1. Sign up at https://render.com with your GitHub account.
2. **New → Web Service** → pick your bot repo.
3. Settings:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn dashboard:app --bind 0.0.0.0:$PORT`
4. **Environment** → add `GITHUB_TOKEN`, `GITHUB_REPO`, and **`DASHBOARD_PASSWORD`** (very important online).
5. Deploy. Render gives you a link like `https://quran-shorts.onrender.com`.
   To use your own domain: Render → Settings → Custom Domain → add your subdomain,
   then add the CNAME record it shows in your domain's DNS.

Online, use **Save settings** and **Post one now**. The "Make test video" button needs FFmpeg and is meant for your PC.
(The free Render plan sleeps when unused, so the first page load can take ~30 seconds.)

**Tech stack in plain words:** the page is plain HTML/CSS/JavaScript (`templates/index.html`).
It talks to a small Python program (Flask, `dashboard.py`) that reads and writes `config.json` —
on your PC, or on GitHub through GitHub's API.

---

## Posting a Short manually (any time, from PC or phone)

1. Go to **github.com/bewafaone-hue/quran-shorts-bot** → **Actions** tab.
2. On the left click **Post a Short now**.
3. Click the grey **Run workflow** button (top right). A form opens:
   - **What to post:** `normal` (verses) or `famous` (next famous recitation from the list).
   - **Reciter:** `from-settings` uses config.json; or pick one (`random`, `muhammad_al_luhaidan`, …). Ignored for `famous`.
   - **Surah / From ayah / To ayah:** leave empty for random. Example: Surah `36`, From `1`, To `5`.
   - **Caption style:** `from-settings`, `random`, `classic`, `karaoke`, `card`, `minimal`, `emerald`.
4. Click the green **Run workflow**. It takes about 2–4 minutes.
5. Click the new run to watch it. A green check = posted. The YouTube link is in the log line `Uploaded! https://youtube.com/shorts/...`.
   The video file is also under **Artifacts** for 3 days.

Already-posted verses are always skipped. If you ask for a range that was already posted, the bot picks random verses from that surah instead.
Avoid running it at the same minute as a scheduled post (8:15 AM, 12:30 PM, 7:15 PM) — it simply waits its turn if you do.

**From your PC instead (not recommended):** `5_post_now_from_this_pc.bat` also uploads, but it updates only the
posted_log.json on your PC, so GitHub's list of posted verses won't know about it.

## Captions, highlighting and the famous recitation

- **Caption styles** (`caption_style`): `classic`, `karaoke`, `card`, `minimal`, `emerald`, or `random`.
  They are defined in `STYLES` near the middle of `upload_bot.py` — colours are easy to change there.
- **Word highlight** (`highlight_words`): the word being recited lights up.
  Exact timing (from quran.com) for Mishary Alafasy, Abdul Basit and Al-Sudais; estimated for the others.
- **Famous recitation** (`famous_daily`): the evening run (after 5 PM Houston time) posts one of 33 well-known
  recitations — e.g. Muhammad Al-Luhaidan (Az-Zukhruf 68-73, Al-Haqqah, Al-Ahzab), Yasser Al-Dosari (Al-Furqan 63-67,
  Az-Zumar 73-75), Maher Al-Muaiqly (Al-Fatihah, Ash-Sharh), Mishary (Ar-Rahman). The list is `FAMOUS` in `upload_bot.py`.
  Al-Luhaidan's audio is cut verse-by-verse from mp3quran.net full-surah recordings using their verse timings.
- **Watermark** (`watermark_text`): empty = no watermark.

## Settings in `config.json`

| Setting | Meaning |
|---|---|
| `reciter` | `random`, `muhammad_al_luhaidan`, `yasser_al_dosari`, `abdul_rahman_al_sudais`, `saad_al_ghamdi`, `maher_al_muaiqly`, `mishary_alafasy`, `abdul_basit` |
| `surah` | `random` or a number 1–114 |
| `ayah_start` / `ayah_end` | a fixed range (only used once — after it's posted, the bot goes back to random in that surah) |
| `caption_style` | `random`, `classic`, `karaoke`, `card`, `minimal`, `emerald` |
| `famous_daily` | `true` = evening post is a famous recitation |
| `max_duration_seconds` | longest video. The bot adds up to 4 ayahs in a row while staying under this |
| `background_themes` | words searched on Pexels |
| `overlay_darkness` | 0.0 = no darkening, 0.9 = very dark |
| `upload_enabled` | `false` = pause uploads without turning off GitHub |
| `title` | can use `{surah}`, `{ref}` (like 2:255) and `{reciter}` |

---

## Good to know

- **Videos stuck on "Private"?** For years YouTube locked uploads from new, un-audited API projects to Private.
  Google's newest docs say this restriction was lifted, but if your first upload shows "Locked (private)",
  fill in the YouTube API audit form: https://support.google.com/youtube/contact/yt_api_form
  (Do your first run, then check YouTube Studio.)
- **Same title every video:** the title you chose is used as-is. YouTube sometimes ranks repeated identical titles lower;
  you can add `{surah}` to the title in the dashboard to make each one unique.
- **Sources:** text + audio from UmmahAPI (https://ummahapi.com). If it is down, the bot automatically uses
  alquran.cloud (text, Sahih International) and everyayah.com (audio) instead. Backgrounds from Pexels
  (credit added to the description automatically).
- **GitHub free minutes:** each run takes about 3–4 minutes. 3 runs/day ≈ 360 minutes/month,
  well under the 2,000 free minutes for private repos.
- **Please review** the first few videos yourself to make sure the text and audio match.

---
