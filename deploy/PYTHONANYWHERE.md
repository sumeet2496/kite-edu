# Put Kite online for free (PythonAnywhere)

- **Cost:** ₹0, and no card is needed.
- **Always on:** the link works even when your laptop is off.
- **Address:** `https://YOURNAME.pythonanywhere.com`, chosen by your username.
- **Data:** students' accounts are kept on PythonAnywhere's disk.
- **Time:** about 20 minutes.

You'll need a release zip containing the version of Kite you intend to publish. Do not upload secrets or `.env`
files. If the project has uncommitted changes, review and save the intended release first; the existing zip may
not include your latest work.

## 1. Make the account
1. Go to **pythonanywhere.com** → **Pricing & signup** → **Create a Beginner account** (free).
2. Your username becomes your web address, so choose it carefully. For example, `kiteindia` gives `kiteindia.pythonanywhere.com`.
3. Confirm your email.

## 2. Upload Kite
1. Open the **Files** tab → **Upload a file** → choose `kite-pythonanywhere.zip`.
2. Open the **Consoles** tab → **Bash**. Paste these lines one at a time (each takes a few seconds):
```bash
unzip -oq kite-pythonanywhere.zip -d kite
python3.12 -m venv ~/.venvs/kite
~/.venvs/kite/bin/pip install -q -r kite/requirements-pythonanywhere.txt
~/.venvs/kite/bin/python kite/scripts/make_env.py $USER
```
If `python3.12` isn't found, use the newest version PythonAnywhere lists (for example `python3.13`) in all the steps below.

Before creating or reloading the web app, finish Supabase setup:
1. In your Supabase project's SQL Editor, run `kite/supabase/migrations/0001_auth_and_student_profiles.sql` from the release.
2. In the PythonAnywhere **Files** tab, edit `/home/YOURNAME/kite/.env` and set `SUPABASE_URL`,
   `SUPABASE_PUBLISHABLE_KEY`, and `SUPABASE_SECRET_KEY` using values from your Supabase project.
   The secret key belongs only in this server-side `.env`; never put it in the zip or browser code.
3. Keep `KITE_AUTH_BACKEND=supabase` and `KITE_PAYMENTS=off`. The production app will not start until the
   Supabase settings are configured. Use a newly rotated secret key, not one shared in chat or committed files.

## 3. Create the website
1. Open the **Web** tab → **Add a new web app** → Next → **Manual configuration** → **Python 3.12** → Next.
2. Under **Virtualenv**, enter `/home/YOURNAME/.venvs/kite`, with your username in place of YOURNAME.
3. Click the **WSGI configuration file** link (it ends in `_wsgi.py`). **Delete everything in it** and paste:
```python
import sys
sys.path.insert(0, "/home/YOURNAME/kite")
from kite.wsgi import application
```
   Replace YOURNAME, then click **Save**.
4. Back on the **Web** tab, turn on **Force HTTPS**.
5. Click the green **Reload** button. The first load takes about 20 seconds while Kite builds its college database.
6. Open **https://YOURNAME.pythonanywhere.com**. Kite is live.

The free PythonAnywhere address works without changing your DNS. If you want your own domain, PythonAnywhere
requires a paid account: add the custom website in the **Web** tab, then follow the CNAME target shown there
in your domain provider's DNS settings. PythonAnywhere recommends using `www.yourdomain.com`; a naked
`yourdomain.com` cannot use a CNAME, so configure it to redirect to `www` at your DNS/registrar provider.
Enable HTTPS after DNS resolves, then set `KITE_PUBLIC_URL` in `kite/.env` to the final HTTPS domain and reload.

## 4. Daily reminders and backups
**Tasks** tab → add a daily task at any time, with this command:
```
/home/YOURNAME/.venvs/kite/bin/python /home/YOURNAME/kite/scripts/daily.py
```
It sends due reminders and saves a backup in `/home/YOURNAME/kite-data/backups`. The last 14 backups are kept.

## 5. Keep it alive (important)
PythonAnywhere's free plan asks you to confirm every **3 months**. You'll get an email. Open the **Web** tab and click **"Run until 3 months from today"**. If you forget, the site pauses (your data is kept) until you click it.

## Updating Kite later
Upload the new `kite-pythonanywhere.zip` in **Files**, then run this in a **Bash** console:
```bash
unzip -oq kite-pythonanywhere.zip -d kite
```
Then click **Reload** on the Web tab. Your students' data and settings are kept, because they live outside the code folder.

## Good to know
- **Admin console:** `https://YOURNAME.pythonanywhere.com/admin.html`. To get its token, run `grep ADMIN ~/kite/.env` in a Bash console.
- **Password-reset emails:** free PythonAnywhere accounts can only reach an approved list of websites, so email providers may be blocked. Until you upgrade or move hosts, a student who forgets their password can't reset it alone.
- **Gemini:** Kite works fully without it. If you want to add one, put a **new** key in `~/kite/.env` as `GEMINI_API_KEY=...` and click Reload.
- **Limits:** the free plan is fine for a launch and the first few thousand students. When you outgrow it, the same files run on the paid plan ($5/month) or on any server (see `FREE_HOSTING.md`).
