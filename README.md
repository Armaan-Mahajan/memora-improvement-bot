# memora-improvement-bot

The second bot. [memora-outreach-bot](https://github.com/Armaan-Mahajan/memora-outreach-bot) makes everything Memora posts:
five 3D reels a day that each explain one thing: stories with people and reels that show the app, two of one and one of the other on alternate days, and two with only music. It doesn't know how its earlier posts
did. This one closes that loop: once a week it reads how the reels actually performed as YouTube Shorts and steers what's made
next. (A learning bot, memora-teaching-bot, was retired on 28 December 2026: its topics and history moved over.)

It changes three things in the bot every week:

1. **The assignment.** Each day's plan starts from an assignment: what the app makes in the reels that show it, the story
   shapes and the music. This bot tilts it towards what has been working, without starving anything else.
2. **`feedback.md`.** A short file, **20 Markdown lines at most**, that the bot reads before writing a script or
   building a scene. It holds specific, evidenced adjustments ("show the whole tower in the first shot, not a detail: the 3
   reels that did were watched further through"). It's rewritten every week: what still holds stays, what doesn't goes, and
   what's new is added.
3. **Topics.** It adds up to five a week from popular videos (below), and those are the next ones made.

Like the other one, it posts nothing and never touches the real accounts. It reads numbers and edits text.

## Status

Runs every Sunday at 16:40 IST; the first run with numbers was 20 December 2026. YouTube only so far. The SQL files it
needs (below) are applied.

**The first weeks change little, on purpose.** A few weeks of numbers are noisy, so the bot ramps up by run count
(`config.json` "phases"), and `improve.py` enforces it. A change of format starts the count again, because the runs before it
learned about other videos (`format_since`: 28 December 2026, the first day of the new reels on the new YouTube channel):

| runs | phase | assignment weights | new feedback lines |
|---|---|---|---|
| 1–2 | settle | all stay at 1 | 2 at most |
| 3–4 | nudge | 0.85–1.2, ±0.1 a week | 3 |
| 5–8 | lean | 0.7–1.5, ±0.15 a week | 4 |
| 9 on | steady | 0.5–2, ±0.25 a week | 5 |

## Files

- `RUNBOOK.md`: what the weekly routine does, stage by stage.
- `improve.py`: matching posts to Shorts, comparing them, line-by-line retention notes, the weights, and the checks that
  hold each run to its phase. It prints SQL; the routine runs it with the Supabase connector.
- `research.py`: the weekly look at popular videos. It prints the search, holds the week's suggestions to the rules and to
  the bot's list, adds them there, and takes one out again if Armaan says so.
- `config.json`: thresholds, phases, the searches, and which assignment dimensions it steers (`feature`, `shape`, `track`).
  The names inside a dimension (`course`, `puzzle`, `Orbit`, …) are not listed here: they come from the bot's own
  `steering.json`, as last committed. `format_since` is the first day of the current format: only reels made since then are
  compared. `platforms.youtube.since` is the day posting moved to the current channel. The sign-in reads that channel only, so
  a Short from before that day keeps the numbers already stored and is never read again.
- `supabase/`: the functions and tables it uses.
- `log/<date>.md`: one short entry per run: what changed and why, and which topics were added or taken out. Its count sets
  the phase.
- `tests/`: `python3 -m pytest -q tests/` runs the whole flow on made-up data.

In the bot: `reels/steering.json` and `reels/feedback.md`. Its `history.py assign` reads the weights and hands the feedback
lines to the planner with the day's assignment.

## How a weekly run works

A scheduled cloud routine, once a week, with both repositories attached:

1. **Collect.** For every post made since posting moved to the current channel (`outreach_reels` in the memora-outreach
   Supabase project), find its YouTube Short and read its numbers: views, average view duration and percentage viewed, likes, comments, shares, subscribers gained, and the **audience retention curve**. Posts are matched to
   videos by the title recorded when the post was approved, so posting by hand needs no extra step.
2. **Compare fairly.** One number ranks the posts: YouTube's average percentage viewed, as YouTube gives it, next to
   the median of the reels in the current format. Raw view counts are mostly noise. Views, likes, comments, shares and new subscribers
   are listed beside it and never mixed in: YouTube's rules for its API bar new scores made from its numbers
   ([Developer Policies](https://developers.google.com/youtube/terms/developer-policies), III.E) unless you apply for
   [extra terms](https://developers.google.com/youtube/terms/derived-metrics-policy). Posts are compared at the same age
   (each video's own first 7 days, and later its first 28, stored once that window has closed; YouTube Analytics lags 2 to
   3 days, so a window is read the week after it closes) and at a similar length: people watch a smaller share of a longer
   video whatever its shape, so only posts up to 45 s count, and longer ones are listed on their own. So are the reels without a voice,
   which are shorter, and the ones with people, whose number a day is fixed in advance: they never move a weight.
3. **Find what to change.** Two kinds of evidence:
   - **Line by line.** The bot records exactly when every line was spoken and every shot was on, so a dip in the retention
     curve points at a specific line or shot ("line 3 lost the most viewers"). This works from the very first post.
   - **Patterns.** Every reel records its kind (with the app, or with the "If you used Memora" line), what the app made, its
     story shape, track, tone, subject, level and first line. A pattern only counts with at least three posts on each side,
     and only the last 120 days count. The first lines are also listed by the audience still there at 3 seconds.
4. **Steer.** Edit the assignment weights and rewrite `feedback.md`, then commit both to the bot's `main`, so its next daily
   run picks them up.
5. **Look at popular videos** and put topics from them at the front of the bot's list (below).
6. **Report.** Write the week's numbers, what changed and why into a short report for Armaan. It ends with those topics.

## The weekly look at popular videos

Our own numbers only cover topics we've already made, so every run also looks at what other people's short videos are
popular with.

- **The bot looks.** It asks YouTube for the most viewed short videos of the last 30 days on 15 searches (`config.json`),
  such as "math explained", "physics simulation" and "why does ice", and reads the titles and descriptions.
- **It chooses up to five topics** that a moving 3D picture can show, each from videos of which at least one has 100,000 views. Only
  the topic and the kind of question are borrowed; the titles, scripts and pictures are ours. `research.py` refuses what
  we've covered, what's on a list already and what Armaan has taken out before, and points out look-alikes.
- **It adds them itself** (Armaan, 25 December 2026), marked with the day in the bot's `topics.json`. They're the next
  topics made: they take every reel in place of whatever was due, the newest first, until each has been used once.
  The bot's no-repeat rules still hold, and Armaan still approves every post in chat.
- **Armaan can take one out**: the report ends with the numbered list and links to the videos, and a number is enough.
- **Do they work?** Once Shorts on such topics have a full week of numbers, the report sets them beside the others
  from the same weeks: % viewed and views, as YouTube gives them. With so few posts that's a hint, not proof.

What YouTube's rules for its API say about this: listing the most viewed videos is among the uses its
[guide](https://developers.google.com/youtube/terms/developer-policies-guide) calls acceptable. Scores of our own and
adding up other channels' numbers aren't, and neither is keeping titles, names or view counts for more than 30 days
([Developer Policies](https://developers.google.com/youtube/terms/developer-policies), III.E). So the bot works nothing out
from the numbers, and they stay in the report: a topic and the log hold our own words only. The full reasoning is in
memora-outreach-bot, `docs/superpowers/specs/2026-12-23-niche-research-design.md`.

## Rules it works under

- **It only edits the steering files** (the assignment weights and `feedback.md`) and the topic list in the bot's repository.
  Never its code, runbooks, kit, content rules or accuracy contract.
- **Every `feedback.md` line is specific and evidenced:** what to do differently in the script or the scene, what was
  measured behind it, and over how many posts. No generic advice ("make better hooks"), and nothing from fewer than three
  posts except line-level retention notes about a single post.
- **20 lines, hard limit.** Old lines can stay as long as the data still backs them; the file never grows past 20.
- **Nothing gets starved.** The assignment tilt is bounded (weights 0.5–2 at most, and much less in the first weeks):
  every shape and track keeps coming round, so the bot keeps exploring and a slow week can't lock in a bad habit. How many
  reels of each kind are made and the voice aren't steered at all, and topics only by the weekly look at popular videos.
- **Performance never outranks the content rules.** No clickbait, no claims the post doesn't show, minor-safe, accurate.
  If the numbers favour something the rules forbid, the rules win and the report says so.
- **Nothing in git says how we're doing** (Armaan, 25 December 2026). These repositories are public. So no figures (views,
  subscribers, followers, likes, how much people watched, medians), and nothing about how YouTube or Instagram as a whole is
  doing, in any file or commit message. Comparing our own posts in words is fine: "the best performing shape", "the worst
  hook of the four". Figures and trends go to Armaan in the report and stay in the private database (`post_performance`,
  `improvement_runs`). `improve.py check` looks for them in `feedback.md` and the log, and nothing is committed until it
  passes. YouTube's rules ask for much the same: only the channel's owner may see its numbers combined (Developer Policies,
  III.E).
- **The keys never leave the database.** It reads YouTube only through Supabase functions, never reads or prints the
  Vault secrets, and never sets up an OAuth flow of its own.

## How it reaches YouTube

Memora's YouTube access already exists and stays inside Supabase: a read-only OAuth client (Data API v3 and Analytics
API) whose client id, secret and refresh token are in Vault in the memora-outreach project. `SECURITY DEFINER`
functions read Vault, call the APIs from inside the database and return numbers only; `anon` and `authenticated`
can't run them. `public.youtube_weekly_stats()` already serves the weekly growth report with channel totals and the
week's videos.

This bot needs per-video numbers that function doesn't return (each video's own first 7 and 28 days, and the
retention curve), so it has two more functions in the same pattern, and the routine calls them through the Supabase
connector.

## What it needs

- `supabase/improvement_bot.sql` here: `youtube_uploads()` and `youtube_video_stats()` next to `youtube_weekly_stats()`
  (same Vault-backed client, no new OAuth), and the `post_performance` table, so each week reads only new numbers.
- `supabase/youtube_popular.sql` here: `youtube_popular()`, the search for popular short videos (same access).
- In the bot, so a retention dip can be pinned to a line: memora-outreach-bot `reels/supabase/outreach_reels_timeline.sql`
  (when each line was said and each shot was on; recorded when a reel is sent for review).
- The Supabase connector on the routine, to read the post history and call those functions.
- Push access to memora-outreach-bot, for the two steering files and `topics.json` only.
- The growth report: each run writes one row to `improvement_runs` (a short summary and what changed), which the Sunday
  "Memora weekly growth" routine reads.

## Adding Instagram

Ready for it, not built. The platform is a column in `post_performance`, posts are matched per platform from the
verdict's `platforms` column, and `config.json` has Instagram switched off. When Memora goes live on Instagram:

1. Instagram access in Vault, the same way as YouTube, and two functions next to the YouTube ones that return the same
   shapes: `public.instagram_media(since date)` (`{"videos": [{"video", "title", "published", "duration", ...}]}`, where
   `title` is the caption) and `public.instagram_media_stats(ids text[], window_days, lag_days)`
   (`{"window_days", "videos": [{"video", "from", "to", "complete", "totals": {...}}]}`). Instagram has no retention
   curve, so the line-by-line notes stay YouTube-only.
2. Switch `platforms.instagram.enabled` on in `config.json`, run stages 2–4 of RUNBOOK.md once per platform (each in
   its own work folder), and teach `steer` to combine the two analyses.
