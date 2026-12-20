"""
Quran Shorts Bot - get your YouTube "refresh token" (one time only)
=================================================================
1. Put the file you downloaded from Google Cloud in this folder and name it
   client_secret.json
2. Double-click 4_get_youtube_token.bat
3. A browser opens -> log in with the Google account that owns your channel -> Allow
4. The three YT_ values are printed AND saved into your .env file.
   Copy them into GitHub Secrets.
"""
import json
import re
import sys
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

BASE = Path(__file__).resolve().parent
SECRET = BASE / "client_secret.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

if not SECRET.exists():
    # accept the long Google file name too
    found = list(BASE.glob("client_secret*.json"))
    if not found:
        sys.exit("client_secret.json not found in this folder. See README step 4.")
    SECRET = found[0]

flow = InstalledAppFlow.from_client_secrets_file(str(SECRET), SCOPES)

# Save the sign-in link to auth_url.txt too (handy if the browser doesn't open)
import webbrowser
_real_get = webbrowser.get
class _SaveAndOpen:
    def open(self, url, *a, **k):
        (BASE / "auth_url.txt").write_text(url, encoding="utf-8")
        try:
            return _real_get().open(url, *a, **k)
        except Exception:
            return False
webbrowser.get = lambda *a, **k: _SaveAndOpen()
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent",
                              success_message="Done! You can close this tab and go back to the black window.")

info = json.loads(SECRET.read_text())
info = info.get("installed") or info.get("web")
values = {"YT_CLIENT_ID": info["client_id"], "YT_CLIENT_SECRET": info["client_secret"],
          "YT_REFRESH_TOKEN": creds.refresh_token}

print("\n=== Copy these 3 values into GitHub > Settings > Secrets and variables > Actions ===\n")
for k, v in values.items():
    print(f"{k} = {v}\n")

# Save into .env for local use
env = BASE / ".env"
text = env.read_text(encoding="utf-8") if env.exists() else (BASE / ".env.example").read_text(encoding="utf-8")
for k, v in values.items():
    if re.search(rf"^{k}=.*$", text, flags=re.M):
        text = re.sub(rf"^{k}=.*$", f"{k}={v}", text, flags=re.M)
    else:
        text += f"\n{k}={v}"
env.write_text(text, encoding="utf-8")
print("Also saved into your .env file.")
