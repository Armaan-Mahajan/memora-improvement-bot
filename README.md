# memora-improvement-bot

The third bot. [memora-outreach-bot](https://github.com/Armaan-Mahajan/memora-outreach-bot) films the real app and cuts it
into reels; [memora-teaching-bot](https://github.com/Armaan-Mahajan/memora-teaching-bot) teaches one visual idea in maths
or physics per post. Neither knows how its earlier posts did. This one closes that loop: once a week it reads how the
posts actually performed and steers what the other two make next.

It changes two things in each bot, and nothing else:

1. **The assignment.** Each bot's daily plan starts from an assignment (which reel types, topics, shapes and voices).
   This bot tilts it towards what has been working, without starving anything else.
2. **`feedback.md`.** A short file, **20 Markdown lines at most**, that each bot reads before writing a script or
   building a scene. It holds specific, evidenced adjustments ("open on the moving picture, not the question: the 3
   reels that did had 1.6× the average % viewed"). The bot rewrites it every week: it keeps what still holds, drops
   what doesn't, and adds what's new.

Like the other two, it posts nothing and never touches the real accounts. It reads numbers and edits text.

## status

Design stage: this README is the plan, nothing is built yet. YouTube comes first; Instagram follows once Memora's
Instagram goes live.

## How a weekly run works

A scheduled cloud routine, once a week, with all three repositories attached:

1. **Collect.** For every post in the bots' history (`teaching_posts` and `outreach_reels` in the memora-outreach
   Supabase project), find its YouTube Short and read its numbers live: views, average view duration and percentage
   viewed, likes, comments, shares, subscribers gained, and the **audience retention curve**. Posts are matched to
   videos by the title recorded when the post was approved, so posting by hand needs no extra step.
2. **Compare fairly.** A new channel's raw view counts are mostly noise, so each post is scored against the channel's
   own median, at the same age (each video's numbers are read for the same window after it went up, e.g. its first
   7 days, so nothing needs snapshotting), on rates rather than totals: how much of the video people watch, and
   shares, likes and subscribers per view. YouTube Analytics lags 2 to 3 days, so posts younger than that wait a week.
3. **Find what to change.** Two kinds of evidence:
   - **Line by line.** Each bot knows exactly when every voice line was spoken, so a dip in the retention curve points
     at a specific line or scene ("line 3 lost 28 % of viewers in two seconds"). This works from the very first post.
   - **Patterns.** Every post records its type, topic, shape, voice, hook, length, delivery tags and posting day.
     A pattern only counts with enough posts behind it, and older posts weigh less as the channel grows.
4. **Steer.** Edit each bot's assignment weights and rewrite its `feedback.md`, then commit both to that bot's `main`,
   so the bot's next daily run picks them up.
5. **Report.** Write the week's numbers, what changed and why into a short report for Armaan.

## Rules it works under

- **It only edits the steering files** (the assignment weights and `feedback.md`) in the other two repositories. Never
  their code, runbooks, kit, content rules or accuracy contract.
- **Every `feedback.md` line is specific and evidenced:** what to do differently in the script or the scene, and the
  numbers behind it, with how many posts. No generic advice ("make better hooks"), and nothing from fewer than three
  posts except line-level retention notes about a single post.
- **20 lines, hard limit.** Old lines can stay as long as the data still backs them; the file never grows past 20.
- **Nothing gets starved.** The assignment tilt is bounded: every reel type, shape and voice keeps a minimum share, so
  the bots keep exploring and a slow week can't lock in a bad habit.
- **Performance never outranks the content rules.** No clickbait, no claims the post doesn't show, minor-safe, accurate.
  If the numbers favour something the rules forbid, the rules win and the report says so.
- **No raw analytics in git.** These repositories are public, so retention curves and per-post numbers are read live
  from YouTube and never committed. The repositories only hold the conclusions.
- **The keys never leave the database.** It reads YouTube only through Supabase functions, never reads or prints the
  Vault secrets, and never sets up an OAuth flow of its own.

## How it reaches YouTube

Memora's YouTube access already exists and stays inside Supabase: a read-only OAuth client (Data API v3 and Analytics
API) whose client id, secret and refresh token are in Vault in the memora-outreach project. `SECURITY DEFINER`
functions read Vault, call the APIs from inside the database and return numbers only; `anon` and `authenticated`
can't run them. `public.youtube_weekly_stats()` already serves the weekly growth report with channel totals and the
week's videos.

This bot needs per-video numbers that function doesn't return (a chosen date window per video, and the retention
curve), so it gets one more function in the same pattern, proposed as SQL for Armaan to apply, and calls it with the
service role.

## What it needs

- One new in-database function next to `youtube_weekly_stats()`, returning per-video metrics for a date window and the
  audience retention curve. Same Vault-backed client, no new OAuth.
- The memora-outreach service role, to read the post history and call that function.
- Push access to memora-outreach-bot and memora-teaching-bot, for the two steering files only.
- Later: Instagram numbers through the same Vault-and-function pattern, once Memora is on Instagram.
