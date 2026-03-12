# RedForge

Automated Reddit-to-YouTube Shorts pipeline. Monitors r/interestingasfuck, scores posts for viral potential, produces narrated short-form video content with AI-generated context, and publishes to YouTube Shorts.

## Architecture

```
Scout Agent → scores + routes posts → SQLite queue
Producer Agent → reads queue → narration → TTS → video → ZapCap captions
Publisher Agent → uploads to YouTube → logs state → notifies via Telegram
```

Human review layer: flagged posts surface via Telegram → reviewed in Flask portal → direction given → re-enters Producer pipeline.

## Stack

| Layer | Tool |
|---|---|
| Language | Python 3.11+ |
| Reddit data | PRAW |
| Intelligence | Claude API (claude-sonnet-4-20250514) |
| TTS | ElevenLabs |
| Captions | ZapCap API (Hormozi 1 template) |
| Video assembly | FFmpeg |
| Publishing | YouTube Data API v3 |
| Notifications | Telegram Bot |
| Review UI | Flask |
| Job queue | SQLite (WAL mode) |
| Scheduling | Cron |

## Project Structure

```
redforge/
├── agents/
│   ├── scout.py            # Post discovery, scoring, classification, routing
│   ├── producer.py         # Script generation, TTS, video assembly, captioning
│   └── publisher.py        # YouTube upload, metadata, notifications
├── pipeline/
│   ├── scorer.py           # Multi-factor viral scoring (0-100)
│   ├── classifier.py       # Claude API category classification
│   ├── narrator.py         # Claude API narration script generation
│   ├── tts.py              # ElevenLabs TTS wrapper
│   ├── video.py            # FFmpeg video assembly (1080x1920)
│   ├── captions.py         # ZapCap API animated caption overlay
│   ├── metadata.py         # YouTube description, tags, hashtags via Claude
│   └── youtube.py          # YouTube Data API v3 upload with OAuth2
├── portal/
│   ├── app.py              # Flask review portal
│   └── templates/          # Dashboard, detail, queue views
├── jobqueue/
│   └── db.py               # SQLite schema, state machine, CRUD
├── templates/              # 6 category production templates (JSON)
├── config/
│   └── settings.py         # Typed config from .env
├── utils/
│   ├── logger.py           # Dual output logging (stderr + file)
│   ├── telegram.py         # Notification helpers
│   └── reddit.py           # PRAW wrapper
├── .env.example
├── requirements.txt
├── crontab.example
└── .gitignore
```

## Setup

```bash
pip install -r requirements.txt --break-system-packages
cp .env.example .env
# Fill in API keys
python3 jobqueue/db.py --init
```

## Content Categories

| Category | Key | Default Routing |
|---|---|---|
| Wildly True | `wildly_true` | auto |
| Deep Time | `deep_time` | auto |
| Nature's Playbook | `natures_playbook` | auto |
| How It Actually Works | `how_it_works` | auto |
| Right Now | `right_now` | flag |
| Unhinged Reality | `unhinged_reality` | flag |

## Post States

```
scored → queued | flagged → in_production → ready → published | rejected
```

## Current Status

**All 7 build steps complete.** Pipeline tested end-to-end with simulated input.

| Component | Status |
|---|---|
| SQLite queue + state machine | Tested |
| Config + utils | Tested |
| Scorer (5-factor viral scoring) | Tested |
| Classifier (Claude API) | Tested |
| Narrator (Claude API) | Tested |
| TTS (ElevenLabs) | Tested (quota dependent) |
| Video assembly (FFmpeg) | Tested |
| ZapCap captions (Hormozi 1) | Tested |
| Metadata generator (Claude API) | Tested |
| YouTube uploader | Built, needs OAuth setup |
| Flask review portal | Tested |
| Category templates (6/6) | Complete |
| Telegram notifications | Built, needs bot token |

**Waiting on:** Reddit API credentials, ElevenLabs quota reset, YouTube OAuth, Telegram bot setup.
