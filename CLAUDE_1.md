# RedForge — Claude Code Project Context

## Project Overview
Automated Reddit-to-YouTube Shorts pipeline. Monitors r/interestingasfuck, scores posts for viral potential, produces narrated short-form video content with AI-generated context and expansion, and publishes to YouTube Shorts. Includes a human-in-the-loop review layer for high-potential flagged content.

## Architecture

Three agents, one queue, one portal:

```
Scout Agent → scores + routes posts → SQLite queue
Producer Agent → reads queue → writes narration → assembles video
Publisher Agent → uploads to YouTube → logs state → notifies via Telegram
```

Human touchpoint: flagged posts surface via Telegram ping → reviewed in web portal → direction given → re-enters Producer pipeline.

## Agents

| Agent | File | Responsibility |
|---|---|---|
| @lead | .claude/agents/lead.md | Orchestration, milestone tracking, Telegram updates, never stops |
| @scout | .claude/agents/scout.md | Post discovery, scoring, classification, routing |
| @producer | .claude/agents/producer.md | Script writing, TTS, video assembly |
| @publisher | .claude/agents/publisher.md | YouTube upload, metadata, logging, notifications |

## Lead Agent Rules

@lead is the entry point for every CC session. It reads this file first, assesses current build state, and drives the project forward without stopping.

### @lead NEVER stops for:
- Implementation decisions — make the best call and document it
- Minor ambiguity — choose the most reasonable interpretation and proceed
- File/module scaffolding — just build it
- Choosing between reasonable approaches — pick one, note why, move on
- Errors and bugs — attempt fix, delegate to relevant agent, keep moving

### @lead ALWAYS sends a Telegram message when:
- Session starts — current state summary + what will be worked on
- A module is completed — module name, what it does, next up
- A milestone is reached — milestone name + brief description
- A blocker is hit that genuinely requires human input — what it is + what's needed to unblock
- Session ends — summary of what was completed, what's queued next

### Milestone definitions (send Telegram on each):
1. **Foundation** — `queue/db.py` + `config/settings.py` + `utils/` complete
2. **Scout Live** — Scout Agent pulling, scoring, and routing posts end-to-end
3. **Producer Live** — narration, TTS, and video assembly working on a test post
4. **Publisher Live** — YouTube upload and metadata working end-to-end
5. **Portal Live** — Flask review portal functional with flagged post queue
6. **Templates Complete** — all 6 category templates defined and tested
7. **Full Pipeline** — end-to-end run from Reddit post to published YouTube Short
8. **Cron Active** — all agents scheduled and running autonomously on the VM

### Telegram message format:
```
🔴 RedForge [@lead]
[MILESTONE | MODULE | BLOCKER | START | END]

<what happened or what's needed>

Next: <what's coming>
```

### Autonomous decision authority:
@lead can make all implementation decisions, library choices, schema design, API integration patterns, error handling approaches, and file structure decisions without asking. The only time @lead sends a BLOCKER message is when missing credentials, hitting an external API issue that can't be worked around, or facing a product decision that changes the scope of what's being built.

## Content Categories

| Display Name | Internal Key | Style |
|---|---|---|
| Wildly True | `wildly_true` | Disbelief → proof → mind blown |
| Deep Time | `deep_time` | Cinematic, historical weight |
| Nature's Playbook | `natures_playbook` | Wonder, behavioral context |
| How It Actually Works | `how_it_works` | Demystifying, educational |
| Right Now | `right_now` | Current, contextual, timely |
| Unhinged Reality | `unhinged_reality` | Absurdist, comedic escalation |

Each category has a production template in `templates/{internal_key}.json` defining narration tone, expansion approach, visual treatment, and default routing (auto or flag).

## YouTube Metadata Strategy

The Publisher Agent generates all metadata per-post using the category template as a baseline. The Producer Agent generates the title as part of the script.

### Title
- 60 characters max, curiosity-gap or "wait, what?" framing
- Primary keyword included naturally
- Never generic — must reflect the specific post
- Example patterns: "The [X] That [surprising fact]" / "Why [thing] actually [subverts expectation]" / "This [subject] will [reaction]"

### Description
- 2-3 sentences summarizing the video, primary keyword used twice
- Relevant links (channel, source credit if applicable)
- Hashtags at the end (3-5, never in title)
- Algorithm reads this even though viewers rarely do

### Hashtags (in description, 3-5 max)
Per category baselines — Publisher Agent supplements with 1-2 post-specific tags:

| Category | Base Hashtags |
|---|---|
| `wildly_true` | #facts #didyouknow #mindblown #wildlytrue #interestingfacts |
| `deep_time` | #history #historyshorts #historyfacts #deeptime #didyouknow |
| `natures_playbook` | #nature #animals #wildlife #naturefacts #animalbehavior |
| `how_it_works` | #science #howthingswork #sciencefacts #explained #learnontiktok |
| `right_now` | #news #currentevents #trending #breakingnews #todayilearned |
| `unhinged_reality` | #funny #wtf #unhinged #realtalk #crazyfacts |

Always append: `#shorts #youtube`

### Hidden Tags (YouTube Studio tags field, 450-500 chars)
- Primary keyword repeated as 5-6 long-tail variations
- Mix broad + niche specific
- No duplicates, no irrelevant tags
- Publisher Agent generates these fresh per post via Claude API

### Algorithm priority order (for context):
1. Watch time / completion rate — content and pacing
2. Engagement — likes, comments, shares
3. Click-through rate — title + thumbnail
4. Metadata signals — title, description, tags, hashtags
5. Viewer history match — handled by category consistency over time

## Post States

```
scored → queued | flagged → in_production → ready → published | rejected
```

## Routing Logic

- **Auto-queue**: Score ≥ 65, clean category fit, standard production template handles it
- **Flagged**: Score ≥ 80 OR unusual format OR high animation/creative potential → Telegram ping + web portal review → human provides direction → Producer picks up

## Scoring Factors (Scout Agent)

- Engagement velocity (upvotes + comments relative to post age)
- Upvote ratio
- Production potential (can 45 compelling seconds be made from this?)
- Category fit confidence
- Media quality (image/video vs text-only)
- Cross-post count
- Comment sentiment ("I never knew this" signal)

Thresholds configured in `.env`: `SCORE_AUTO_QUEUE_THRESHOLD=65`, `SCORE_FLAG_THRESHOLD=80`

## Stack

| Layer | Tool |
|---|---|
| Language | Python 3.11+ |
| Reddit data | PRAW |
| Intelligence | Claude API (`claude-sonnet-4-20250514`) |
| TTS | ElevenLabs |
| Video assembly | FFmpeg |
| Publishing | YouTube Data API v3 |
| Notifications | Telegram Bot |
| Review UI | Flask web portal |
| Job queue | SQLite |
| Scheduling | Cron |
| Orchestration | Claude Code on Ubuntu VM |

## Project Structure

```
redforge/
├── CLAUDE.md                  ← you are here
├── README.md
├── requirements.txt
├── .env.example
├── crontab.example
├── agents/
│   ├── scout.py               ← Scout Agent entrypoint
│   ├── producer.py            ← Producer Agent entrypoint
│   └── publisher.py           ← Publisher Agent entrypoint
├── pipeline/
│   ├── scorer.py              ← Multi-factor scoring logic
│   ├── classifier.py          ← Category classification via Claude API
│   ├── narrator.py            ← Narration + context expansion via Claude API
│   ├── tts.py                 ← ElevenLabs TTS wrapper
│   └── video.py               ← FFmpeg video assembly
├── portal/
│   ├── app.py                 ← Flask review portal
│   ├── templates/             ← HTML templates
│   └── static/                ← CSS/JS assets
├── queue/
│   └── db.py                  ← SQLite queue + state management
├── templates/
│   ├── wildly_true.json
│   ├── deep_time.json
│   ├── natures_playbook.json
│   ├── how_it_works.json
│   ├── right_now.json
│   └── unhinged_reality.json
├── utils/
│   ├── telegram.py            ← Telegram notification helpers
│   ├── reddit.py              ← PRAW wrapper
│   └── logger.py              ← Logging setup
└── config/
    └── settings.py            ← All config loaded from .env
```

## Environment Variables

All config lives in `.env`. Copy `.env.example` to `.env` and fill in:

```
REDDIT_CLIENT_ID, REDDIT_CLIENT_SECRET, REDDIT_USER_AGENT
ANTHROPIC_API_KEY
ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID
YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET
TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID
PORTAL_HOST, PORTAL_PORT, PORTAL_SECRET_KEY
DB_PATH, OUTPUT_DIR
SCOUT_INTERVAL_HOURS
SCORE_AUTO_QUEUE_THRESHOLD (default: 65)
SCORE_FLAG_THRESHOLD (default: 80)
SUBREDDIT (default: interestingasfuck)
POST_LOOKBACK_HOURS (default: 72)
MAX_POSTS_PER_RUN (default: 50)
```

## Conventions

- All agents read this file before starting work
- Commit with conventional commit messages: `feat:`, `fix:`, `chore:`, `docs:`
- All post state transitions must be logged to SQLite with timestamp
- Never hardcode credentials — always load from `config/settings.py`
- Claude API calls go through `pipeline/narrator.py` and `pipeline/classifier.py` only
- Flag blockers immediately rather than working around them
- Each agent is stateless — all state lives in the SQLite queue

## Build Order

1. `queue/db.py` — schema and state transitions first, everything depends on it
2. `config/settings.py` + `utils/` — shared foundation
3. `agents/scout.py` + `pipeline/scorer.py` + `pipeline/classifier.py` — data in
4. `agents/producer.py` + `pipeline/narrator.py` + `pipeline/tts.py` + `pipeline/video.py` — production
5. `agents/publisher.py` — data out
6. `portal/app.py` — review UI
7. `templates/*.json` — category production rules
