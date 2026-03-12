# RedForge — Repo Structure Reference

Use this as a checklist when pushing to GitHub or cloning to the VM.
Every file listed here should exist before handing off to the agent factory.

---

## Root

| File | Status | Purpose |
|---|---|---|
| `CLAUDE.md` | ✅ required | Agent context — all agents read this first |
| `README.md` | ✅ required | Project overview and setup instructions |
| `requirements.txt` | ✅ required | Python dependencies |
| `.env.example` | ✅ required | Environment variable template |
| `.gitignore` | ✅ required | Excludes .env, db, output, logs |
| `crontab.example` | ✅ required | Cron schedule for all three agents |

---

## agents/

Entrypoints for each agent. Invoked by cron and by @lead.

| File | Purpose |
|---|---|
| `agents/scout.py` | Pulls Reddit posts, scores, classifies, routes to queue or flags |
| `agents/producer.py` | Reads queue, generates script, TTS, assembles video |
| `agents/publisher.py` | Uploads to YouTube, writes metadata, logs state, notifies |

---

## pipeline/

Core logic modules. Called by agents, never run directly.

| File | Purpose |
|---|---|
| `pipeline/scorer.py` | Multi-factor scoring: velocity, ratio, media quality, production potential |
| `pipeline/classifier.py` | Claude API call — classifies post into internal category key |
| `pipeline/narrator.py` | Claude API call — generates narration script + context expansion |
| `pipeline/tts.py` | ElevenLabs wrapper — text → audio file |
| `pipeline/video.py` | FFmpeg wrapper — audio + background + captions → final video |

---

## queue/

| File | Purpose |
|---|---|
| `queue/db.py` | SQLite schema, state transitions, all queue read/write operations |

States: `scored → queued | flagged → in_production → ready → published | rejected`

---

## config/

| File | Purpose |
|---|---|
| `config/settings.py` | Loads all env vars, exposes as typed config object to rest of app |

---

## utils/

| File | Purpose |
|---|---|
| `utils/reddit.py` | PRAW wrapper — authenticated client, post fetching helpers |
| `utils/telegram.py` | Telegram bot wrapper — send milestone, module, blocker, start, end messages |
| `utils/logger.py` | Logging setup — consistent format across all agents and pipeline modules |

---

## templates/

One JSON per content category. Loaded by Producer Agent at script generation time.

| File | Category | Default Routing |
|---|---|---|
| `templates/wildly_true.json` | Wildly True | auto |
| `templates/deep_time.json` | Deep Time | auto |
| `templates/natures_playbook.json` | Nature's Playbook | auto |
| `templates/how_it_works.json` | How It Actually Works | auto |
| `templates/right_now.json` | Right Now | flag |
| `templates/unhinged_reality.json` | Unhinged Reality | flag |

Each template contains: narration tone/pacing/style, title patterns, base hashtags, hidden tags seed, visual treatment rules, flag triggers.

---

## portal/

| File | Purpose |
|---|---|
| `portal/app.py` | Flask app — review UI for flagged posts |
| `portal/templates/` | HTML templates for portal pages |
| `portal/static/` | CSS/JS assets for portal |

---

## .claude/agents/ (created by agent factory on VM, not in repo)

These are generated locally by running agent-factory. Do NOT commit to repo.

| File | Invoke |
|---|---|
| `.claude/agents/lead.md` | @lead — entry point every session |
| `.claude/agents/scout.md` | @scout — post discovery |
| `.claude/agents/producer.md` | @producer — content production |
| `.claude/agents/publisher.md` | @publisher — YouTube publishing |

---

## Runtime directories (git-ignored, created on first run)

| Path | Purpose |
|---|---|
| `output/` | Assembled video files ready for upload |
| `logs/` | Agent and pipeline logs |
| `queue/redforge.db` | SQLite database |
| `.env` | Live environment variables |

---

## Agent Factory Inputs (run these on the VM after clone)

```
# Run 1
Name: lead
Role: architect
Task: Orchestrate the RedForge pipeline build — delegate to @scout, @producer,
and @publisher agents by module, follow the build order in CLAUDE.md, track
progress, send Telegram milestone updates, and never stop for implementation
decisions

# Run 2
Name: scout
Role: backend
Task: Monitor r/interestingasfuck via Reddit API, score posts for viral potential
using engagement velocity, upvote ratio, media quality, and production potential,
classify into content categories, and route to auto-queue or flag for human review
via Telegram

# Run 3
Name: producer
Role: backend
Task: Receive queued Reddit posts, load category template, generate narration
script and context expansion via Claude API, produce TTS audio via ElevenLabs,
assemble final video with FFmpeg, output ready-to-publish package

# Run 4
Name: publisher
Role: backend
Task: Take completed video packages, generate YouTube metadata including title
description tags and hashtags per category template, upload via YouTube Data
API v3, log published state to SQLite queue, send completion notification via
Telegram
```

---

## Setup Sequence on VM

```bash
# 1. Clone
git clone https://github.com/root-homie-anon/redforge.git
cd redforge

# 2. Install dependencies
pip install -r requirements.txt --break-system-packages

# 3. Configure environment
cp .env.example .env
# Fill in all credentials

# 4. Run agent factory x4 (lead, scout, producer, publisher)
bash ~/ai-dev-toolkit/agent-factory/create-agent.sh redforge $(pwd)

# 5. Initialize queue
python queue/db.py --init

# 6. Start portal
python portal/app.py

# 7. Add cron jobs
crontab crontab.example

# 8. Start first CC session — @lead takes it from here
```
