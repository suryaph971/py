# YouTube Shorts Team (you = manager)

Three Claude subagents (defined in `../.claude/agents/`) run a repeating cycle:

| Role | Agent | Does | Tools |
|---|---|---|---|
| Content Analyst | `content-analyst` | Scrapes niche videos, finds top hooks/niches, hands them to the optimizer; builds the dashboard + "what went well / do better" report | `research.py`, `analytics.py` |
| Video Editor | `video-editor` | Finds highlight moments in your long videos, cuts 30-45s vertical (1080x1920) Shorts | `highlights.py` (ffmpeg) |
| Optimization Analyst | `youtube-optimizer` | Titles, description, hashtags, tags per Short; queues; uploads **only what you approved** | `publish_queue.py`, `upload.py` |

```
analyst --(hooks, titles, keywords)--> optimizer <--(clips + transcripts)-- editor
   ^                                       |
   |                                  YOU approve
   +----(dashboard + report) <-- uploaded Shorts stats
```
Handoffs are files in `data/handoff/`. The upload step is gated: `publish_queue.py approve` is run by you.

## Setup
1. `cp config.example.json config.json` and set `channel_id` and `niche_keywords`.
2. **YouTube Data API key** (Google Cloud Console -> enable *YouTube Data API v3* -> API key): `export YT_API_KEY=...` (research + stats).
3. **Upload credentials**: create an OAuth *Desktop* client, save as `client_secret.json` here, then
   `pip install google-api-python-client google-auth-oauthlib`. First `upload.py --go` opens a consent screen.
   Until Google audits your API project, uploads are forced to **private**; request the audit for public uploads.
4. Optional: `pip install yt-dlp` to fetch your own video + auto-captions. Needs `ffmpeg` (already common).

## Run a cycle
In Claude Code from the repo root: `/yt-cycle path/to/your_long_video.mp4`, or call the agents one by one:
"use content-analyst to research", "use video-editor on X.mp4", "use youtube-optimizer to queue titles".
You then review: `python tools/publish_queue.py list` -> `approve ID` (or `--all`) -> tell the optimizer to upload.
Dashboard: open `data/reports/dashboard.html`; written report: `data/reports/report-DATE.md`.

## Automation + standup
- `python tools/automate.py` does the no-judgement work: scrape, analyze, channel snapshot + dashboard, cut Shorts from
  any NEW video in `source_dir` (put a same-named .srt/.vtt next to it for transcript-aware picks), then the standup page.
- Windows: `.\schedule_windows.ps1 -Time 09:00` schedules it daily (remove: `schtasks /Delete /TN YouTubeTeam /F`).
- Titles/descriptions and upload need the `youtube-optimizer` agent (an LLM) and your approval, so they are not in the script.
- `python tools/standup.py` writes `data/reports/standup.html`: each agent's status and what they need from you.
  Open it and share your screen in Google Meet. The agents cannot join a call themselves.

## Limits worth knowing
- Only cut videos you own / have rights to. Reusing other creators' footage risks copyright strikes.
- Default API quota is 10,000 units/day; an upload costs 1,600 (~6/day), a search 100.
- Public stats only (views/likes/comments). Watch-time and retention need YouTube Analytics API (OAuth); add later.
- Highlight detection is heuristic (loudness, scene changes, hook words in captions). The editor agent reviews picks.
- `data/`, `config.json`, tokens are git-ignored.
