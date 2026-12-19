# The 1911 Britannica, Daily

A podcast feed that posts one random article from the 11th edition of the
*Encyclopaedia Britannica* every day, read by a text-to-speech voice. It runs free
on GitHub: a scheduled job makes the episode, and GitHub Pages hosts the feed.

## Setup (about 10 minutes, easiest on a computer)

1. **Make a GitHub account** if you don't have one, then create a new **public**
   repository (for example `eb1911-daily`). Free GitHub Pages needs a public repo.
2. **Upload these files** to it, keeping the folders as they are:
   `make_episode.py`, `requirements.txt`, `README.md`, and
   `.github/workflows/daily.yml`.
   (Some computers hide folders that start with a dot. If uploading in the browser
   skips it, use "Add file → Create new file" and type `.github/workflows/daily.yml`
   as the name, then paste the contents.)
3. **Edit the contact line** near the top of `make_episode.py`
   (`USER_AGENT = ...`) to include your email. Wikimedia asks scripts to say who
   they are.
4. **Run it once by hand:** open the **Actions** tab, choose
   "Daily 1911 Britannica episode", and press **Run workflow**. The first run takes
   a few extra minutes because it builds a list of all ~40,000 articles.
5. **Turn on Pages:** Settings → Pages → "Deploy from a branch" → branch
   `gh-pages`, folder `/ (root)` → Save.
6. **Subscribe:** in your podcast app, add a show by URL:
   `https://YOUR-USERNAME.github.io/YOUR-REPO/feed.xml`
   (Pocket Casts, Overcast, Apple Podcasts and most others can do this.)

After that, a new episode appears every day at 10:17 UTC.

## Changing things

Edit the `python make_episode.py ...` line in `.github/workflows/daily.yml` to add
any of these options:

| Option | Default | What it does |
|---|---|---|
| `--voice` | `en-GB-RyanNeural` | The reading voice. Others: `en-GB-SoniaNeural`, `en-US-GuyNeural`, `en-US-AriaNeural` |
| `--rate` | `+0%` | Reading speed, e.g. `--rate=+10%` |
| `--min-words` / `--max-words` | 300 / 3500 | Skips stubs and book-length articles (3500 words ≈ 23 min) |
| `--keep` | 30 | How many episodes stay in the feed |
| `--title` | "The 1911 Britannica, Daily" | Show name |

**Cover art:** put a square `cover.jpg` (1400–3000 px) in the repo. It's
optional, but Apple Podcasts shows a blank tile without one.

**Time of day:** change the `cron` line. It's in UTC: `17 10 * * *` means 10:17.

## Good to know

- Articles are picked at random and never repeat until all of them have been used.
- The voice comes from `edge-tts`, which uses Microsoft Edge's free online
  read-aloud voices. It isn't an official service, so if it ever stops working,
  the voice step is the part to swap out.
- The text-to-speech voice reads abbreviations (*b.*, *d.*, *q.v.*) and
  Greek or Latin as written, and tables and formulas are left out.
- GitHub turns off scheduled jobs in a repo with no activity for 60 days. If
  episodes stop, open Actions and turn the workflow back on.
