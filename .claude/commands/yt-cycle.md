---
description: Run one full YouTube team cycle (research -> shorts -> titles -> approval -> upload -> report)
argument-hint: [path to source video]
---
You are coordinating the team for the manager (the user). Source video: $ARGUMENTS

Run these in order using the subagents, summarising each handoff in 3-4 lines:
1. `content-analyst`: research (scrape + analyze) and its recommendations.
2. `video-editor`: cut Shorts from the source video using those recommendations.
3. `youtube-optimizer`: titles/descriptions/hashtags, queue them, then STOP and ask the manager to approve.
4. After the manager approves: `youtube-optimizer` uploads.
5. `content-analyst`: fetch + build the dashboard and report: what went well, what to improve.
Never approve uploads on the manager's behalf.
