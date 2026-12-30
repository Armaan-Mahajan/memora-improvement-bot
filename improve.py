#!/usr/bin/env python3
"""memora-improvement-bot: the weekly run's tools (RUNBOOK.md says when to use each).

Like the reel bots' scripts, this never talks to Supabase itself: it prints SQL, the routine runs it with its Supabase
connector (execute_sql on dtyiuknezuzqohdxicbg) and saves each result as JSON for the next step.

  improve.py sql posts | uploads            the SELECT for approved posts (every platform they went to) / the call that
                                            lists the platform's uploads ([--platform], default youtube)
  improve.py todo     --date D --posts posts.json --uploads uploads.json [--perf perf.json] --work W
                                            match posts to the platform's videos (W/matches.json; a match stored in
                                            post_performance is reused, so a renamed video stays matched) and print the
                                            stats calls still needed (windows complete, not yet in post_performance)
  improve.py perf-sql --work W              insert SQL for post_performance from W/stats-*.json (complete windows only)
  improve.py run-sql  --date D --work W --repos BOT,IMPROVE --summary summary.txt
                                            insert SQL for this run's improvement_runs row (the growth report reads it):
                                            the summary, and the weight and feedback.md changes against the last commit
  improve.py analyze  --date D --posts posts.json [--perf perf.json] --work W [--repos BOT,IMPROVE]
                                            the reels made since the last change of format by YouTube's own % viewed, their
                                            median, patterns between groups of them, how their hooks held, line-by-line
                                            retention notes, and one line on the posts before: W/analysis.json and .md.
                                            With --repos, also how the topics from popular videos (research.py) did
  improve.py steer    --date D --work W --repos BOT,IMPROVE [--write]
                                            the assignment weights the evidence supports, within this run's phase
                                            limits; --write puts them in the bot's steering.json
  improve.py check    --date D --repos BOT,IMPROVE
                                            the bot's feedback.md and steering.json against their last commit and the
                                            phase limits, and the public files for figures of ours or how we're doing as a
                                            whole (feedback.md, log/D.md once it's there); exit 1 on any problem
                                            (RUNBOOK.md: fix, never commit past it)
  improve.py phase    --repos BOT,IMPROVE   which phase this run is in, from the number of runs in log/ since the last
                                            change of format

One bot makes everything since the end of December 2026 (memora-outreach-bot; "outreach" is its name in the database). The
learning bot was retired then. Its last Shorts are still read until their numbers are complete, and never compared one by one.

Platforms: config.json "platforms" says which are on and how each is read. Only YouTube is today; the platform is a
column everywhere, so Instagram slots in as two functions of the same shape and a switch (README "Adding Instagram").
The steps that take --platform default to youtube.

Everything numeric (medians, weights) is computed here, deterministically, so a run can't talk itself into a bigger
change than the evidence and the phase allow. The routine writes the feedback.md lines and the report.

One number ranks the posts: YouTube's average percentage viewed, as YouTube gives it. Views, likes, comments, shares and
new subscribers are listed next to it and never calculated with: YouTube's API rules bar new scores made from its numbers
(README "Compare fairly"). Until 2026-12-24 the bot mixed them into a score of its own; don't bring one back.
"""
import argparse, datetime as dt, glob, json, math, os, re, statistics, subprocess, sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, "config.json")))
PT, IST = ZoneInfo("America/Los_Angeles"), ZoneInfo("Asia/Kolkata")
TAG = re.compile(r"\[([^\[\]\n]{1,40})\]")
EVIDENCE = re.compile(r"\[n=(\d+);\s*(\d{4}-\d{2}-\d{2})\]\s*$")
# The repositories are public (README "Rules it works under"): no figure of ours goes into them (a percentage, a multiple, a count of
# views, followers …), nor how the channel or the account as a whole is doing. Seconds and numbers of posts are fine.
COUNT = r"(?:views?|viewers?|likes?|shares?|saves?|comments?|subscribers?|subs|followers?|accounts?|users?|sign-?ups?|impressions?)"
FIGURE = re.compile(rf"\d[\d.,]*\s?(?:[km]\s)?(?:(?:new|more|fewer|registered)\s)?(?:%|×|pts\b|{COUNT}\b)|\d\.\d+x\b"
                    rf"|\b(?:{COUNT}|reach|retention|median|watch time)(?:\s?[:=]|\s(?:is|are|was|were|at|of|from|to|by|now|only|about|fell|rose|went|dropped|grew)\b)+"
                    r"\s?[~≈]?\d[\d.,]*(?![\d.,]*(?:\s?(?:to|-|–)\s?[\d.,]+)?\s?s\b)", re.I)
OVERALL = re.compile(r"\b(?:small|tiny|young|new|little)\s(?:youtube\s|instagram\s)?(?:channel|account)\b|\b(?:small|tiny|young)\s(?:audience|following)\b"
                     r"|\b(?:channel|account)\s(?:is|was|isn't)\s(?:\w+\s){0,2}(?:small|tiny|young|new)\b"
                     r"|\b(?:channel|account|views|subscribers|subs|followers|reach(?=\s(?:is|was|has|went|fell|dropped|rose|grew)\b)|impressions|engagement|watch time)\b"
                     r"[^.;:\n]{0,40}\b(?:fell|falling|down|drop(?:s|ped|ping)?|declin\w+|slump\w*|shr[aiu]nk\w*|halv\w+|stall\w*|stuck|flat|low|lower|weak\w*"
                     r"|poor\w*|bad|badly|worse|slow\w*|struggl\w+|rose|rising|grew|grow\w*|doubl\w+|tripl\w+)\b"
                     r"|\b(?:few|hardly any|barely any|almost no|low)\s(?:views|viewers|subscribers|followers|likes)\b"
                     r"|\b(?:youtube|instagram|yt|ig)\s(?:as a whole|overall|(?:is|was)\s(?:\w+\s){0,2}(?:slow|weak|bad|badly|poorly|flat|struggling|growing))\b", re.I)


def public_problems(text):
    """what may not stand in a public file: a figure of ours, or how the channel or the account as a whole is doing. A net for the
    plain cases; the rule itself is the runbook's"""
    found = (("a figure", FIGURE), ("how the channel or the account as a whole is doing", OVERALL))
    return [f"{what} (“{m[0].strip()}”), but this repository is public: that belongs in the report" for what, rx in found if (m := rx.search(text))]


def load(p, default=None):
    if not p or not os.path.exists(p) or not open(p).read().strip(): return [] if default is None else default
    d = json.load(open(p))
    if isinstance(d, list) and len(d) == 1 and isinstance(d[0], dict) and len(d[0]) == 1:   # [{"fn": {...}}] from execute_sql
        d = next(iter(d[0].values()))
    if isinstance(d, str): d = json.loads(d)
    return d


def day(s): return dt.date.fromisoformat(str(s)[:10])
def ts(s): return dt.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
def iso_seconds(d):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?", d or "")
    if not m: return None
    dd, h, mi, s = (float(x) if x else 0 for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + s
def key(p): return f"{p['bot']}:{p['run_date']}:{int(p['post_no'])}"
def median(xs): return statistics.median(xs) if xs else None


# ── sql ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
POSTS_SQL = """select 'teaching' as bot, t.run_date, t.post_no, t.slug, t.topic_slug as topic, t.subject, t.level,
       to_jsonb(t)->>'shape' as shape, t.title as hook, t.seconds,
       t.platforms, to_jsonb(t)->'timeline' as timeline, t.decided_at
from public.teaching_posts t
where t.status = 'approved' and t.platforms is not null and t.run_date > current_date - %(days)d
union all
select 'outreach', r.run_date, r.reel_no, r.slug, r.topic, r.topic_subject, r.topic_level,
       substring(r.format_summary from '^\\[([a-z-]+)\\]'), r.hook, r.seconds,
       r.platforms, to_jsonb(r)->'timeline', r.decided_at
from public.outreach_reels r
where r.status = 'approved' and r.platforms is not null and r.run_date > current_date - %(days)d
order by run_date, bot, post_no;"""


def platform_cfg(name):
    pc = CFG["platforms"].get(name)
    if not pc: sys.exit(f"unknown platform {name!r} (config.json platforms)")
    if not pc.get("enabled"): sys.exit(f"{name} is switched off in config.json (README \"Adding Instagram\")")
    return pc


def cmd_sql(a):
    if a.what == "posts": print(POSTS_SQL % {"days": CFG["history_days"]})
    else: print(f"select {platform_cfg(a.platform)['uploads_fn']}(current_date - {CFG['history_days'] + 10});")


# ── todo: match posts to Shorts, list the stats calls still needed ───────────────────────────────────────────────────
def norm_title(t): return re.sub(r"\s+", " ", (t or "").casefold()).strip()
def bare_title(t): return re.sub(r"\s+", " ", re.sub(r"#\w+", " ", (t or "").casefold())).strip()
def words(t): return set(re.findall(r"[a-z0-9']+", bare_title(t)))


def posted_title(p, platform):
    """What the post went out as on that platform (verdict's platforms column), or None if it didn't go there."""
    pl = p.get("platforms") or {}
    if isinstance(pl, str): pl = json.loads(pl)
    t = (pl.get(platform) or {}).get(CFG["platforms"][platform]["title_key"])
    return t or (p.get("yt_title") if platform == "youtube" else None)


def match(posts, uploads, platform="youtube", stored=None):
    """posts → videos, one to one. A match already stored in post_performance wins (so a renamed video stays matched);
    then the same title as posted, else the same title without hashtags, else ≥ 80 % of the words in common and
    published within 10 days after the run date. Returns {post key: video}, [unmatched post keys]."""
    vids = [v for v in uploads if v.get("privacy", "public") == "public"]
    out, used = {}, set()
    for p in posts:
        mid = (stored or {}).get(key(p))
        if mid and posted_title(p, platform):
            v = next((v for v in uploads if v["video"] == mid), None) or {"video": mid, "title": None, "published": stored[key(p) + "@published"]}
            out[key(p)] = v; used.add(mid)
    T = lambda p: posted_title(p, platform)
    for test in (lambda p, v: norm_title(T(p)) == norm_title(v["title"]),
                 lambda p, v: bare_title(T(p)) == bare_title(v["title"]),
                 lambda p, v: (lambda A, B: A and B and len(A & B) / len(A | B) >= 0.8)(words(T(p)), words(v["title"]))
                              and 0 <= (ts(v["published"]).astimezone(IST).date() - day(p["run_date"])).days <= 10):
        for p in posts:
            if key(p) in out or not T(p): continue
            cands = [v for v in vids if v["video"] not in used and test(p, v)]
            if cands:   # the closest in time to the run date
                v = min(cands, key=lambda v: abs((ts(v["published"]).astimezone(IST).date() - day(p["run_date"])).days))
                out[key(p)] = v; used.add(v["video"])
    return out, [key(p) for p in posts if key(p) not in out and T(p)]


def window_ready(published, window, today):
    d0 = ts(published).astimezone(PT).date()
    return d0 + dt.timedelta(days=window - 1) <= today - dt.timedelta(days=CFG["lag_days"])


def cmd_todo(a):
    pc = platform_cfg(a.platform); today = day(a.date); posts = load(a.posts); uploads = load(a.uploads, {})
    if isinstance(uploads, dict):
        if uploads.get("error"): sys.exit(f"{pc['uploads_fn']} returned an error: {json.dumps(uploads['error'])}")
        uploads = uploads.get("videos", [])
    perf = [r for r in load(a.perf) if r.get("platform", "youtube") == a.platform]
    have = {(r["media_id"], int(r["window_days"])) for r in perf}
    stored = {}
    for r in perf:
        k = f"{r['bot']}:{r['run_date']}:{int(r['post_no'])}"
        stored[k] = r["media_id"]; stored[k + "@published"] = r.get("published_at")
    # the sign-in reads one channel. A post from before the platform's `since` was on another: it keeps the match and the numbers
    # already stored, and isn't looked for or read again
    here = [p for p in posts if str(p["run_date"])[:10] >= pc.get("since", "")]
    m, unmatched = match(here, uploads, a.platform, stored); reading = list(m.values())
    m = {**match([p for p in posts if p not in here], [], a.platform, stored)[0], **m}
    os.makedirs(a.work, exist_ok=True)
    json.dump({"platform": a.platform, "matches": m, "unmatched": unmatched}, open(os.path.join(a.work, "matches.json"), "w"), indent=1)
    calls = []
    for w in CFG["windows"]:
        need = [v["video"] for v in reading if (v["video"], w) not in have and window_ready(v["published"], w, today)]
        for i in range(0, len(need), CFG["batch"]):
            ids = ", ".join(f"'{x}'" for x in need[i:i + CFG["batch"]])
            calls.append(f"select {pc['stats_fn']}(array[{ids}], {w}, {CFG['lag_days']});")
    print(f"-- {len(reading)} of {sum(1 for p in here if posted_title(p, a.platform))} {a.platform} post(s) matched; unmatched: {', '.join(unmatched) or 'none'}", file=sys.stderr)
    print(f"-- {len(calls)} call(s); save each result as {a.work}/stats-<n>.json", file=sys.stderr)
    print("\n".join(calls))


# ── stats → rows ─────────────────────────────────────────────────────────────────────────────────────────────────────
def stats_rows(work):
    """Complete windows from W/stats-*.json, as post_performance-shaped dicts (media_id, window_days, …)."""
    M = load(os.path.join(work, "matches.json"), {}); m = M.get("matches", {}); platform = M.get("platform", "youtube")
    by_video = {v["video"]: k for k, v in m.items()}
    rows = []
    for f in sorted(glob.glob(os.path.join(work, "stats-*.json"))):
        d = load(f, {})
        if d.get("error"): print(f"{f}: error {json.dumps(d['error'])} (skipped)", file=sys.stderr); continue
        for v in d.get("videos", []):
            if not v.get("complete") or v["video"] not in by_video: continue
            t = v.get("totals") or {}
            if t.get("error"): print(f"{f}: {v['video']} totals error {t}", file=sys.stderr); continue
            if t.get("views") is None or not v.get("retention"):   # past the lag but not processed yet: the
                print(f"{f}: {v['video']} has no numbers yet (Analytics still processing); read again next week", file=sys.stderr)
                continue                                           # row would be stored empty for good
            ret = v.get("retention")
            ret = [[r.get("elapsedVideoTimeRatio"), r.get("audienceWatchRatio"), r.get("relativeRetentionPerformance")]
                   for r in ret] if isinstance(ret, list) else None
            bot, rd, no = by_video[v["video"]].split(":")
            rows.append({"bot": bot, "run_date": rd, "post_no": int(no), "platform": platform, "media_id": v["video"],
                         "published_at": v.get("published"), "window_days": int(d.get("window_days") or 0),
                         "window_from": v["from"], "window_to": v["to"], "duration_s": iso_seconds(v.get("duration")),
                         "views": t.get("views"), "avg_view_s": t.get("averageViewDuration"),
                         "avg_view_pct": t.get("averageViewPercentage"), "likes": t.get("likes"), "comments": t.get("comments"),
                         "shares": t.get("shares"), "subs_gained": t.get("subscribersGained"), "retention": ret})
    return rows


def sqlv(v):
    if v is None: return "NULL"
    if isinstance(v, (int, float)): return repr(v) if not (isinstance(v, float) and math.isnan(v)) else "NULL"
    s = str(v)
    if not re.fullmatch(r"[A-Za-z0-9_:.+\- ]*", s): sys.exit(f"unexpected characters in a value for post_performance: {s!r}")
    return "'" + s + "'"


def cmd_perf_sql(a):
    rows = stats_rows(a.work)
    if not rows: print("-- nothing to store"); return
    cols = ["bot", "run_date", "post_no", "platform", "media_id", "published_at", "window_days", "window_from", "window_to",
            "duration_s", "views", "avg_view_s", "avg_view_pct", "likes", "comments", "shares", "subs_gained", "retention"]
    vals = []
    for r in rows:
        ret = "NULL" if r["retention"] is None else "'" + json.dumps(r["retention"], separators=(",", ":")) + "'::jsonb"
        vals.append("(" + ", ".join([sqlv(r[c]) for c in cols[:-1]] + [ret]) + ")")
    print(f"insert into public.post_performance ({', '.join(cols)})\nvalues\n  " + ",\n  ".join(vals) +
          "\non conflict (platform, media_id, window_days) do nothing\nreturning bot, run_date, post_no, window_days;")


# ── analyze ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def w_at(curve, x):
    """audience watch ratio at elapsed ratio x (linear between points; the ends held)."""
    pts = sorted((p[0], p[1]) for p in curve if p[0] is not None and p[1] is not None)
    if not pts: return None
    if x <= pts[0][0]: return pts[0][1]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if x <= x1: return y0 + (y1 - y0) * (x - x0) / (x1 - x0) if x1 > x0 else y1
    return pts[-1][1]


NUMERIC = ("duration_s", "views", "avg_view_s", "avg_view_pct", "likes", "comments", "shares", "subs_gained")


def numeric(r):
    """execute_sql hands numeric columns back as strings ("44.9"): make them numbers again."""
    r = dict(r)
    for k in NUMERIC:
        if isinstance(r.get(k), str): r[k] = float(r[k])
    if isinstance(r.get("retention"), str): r["retention"] = json.loads(r["retention"])
    return r


def timeline(p):
    tl = p.get("timeline") or {}
    return json.loads(tl) if isinstance(tl, str) else tl


def seconds(p, r=None):
    """how long the post is: the bot's own figure, else YouTube's (rounded, up to a second longer)."""
    return float(p.get("seconds") or timeline(p).get("seconds") or (r or {}).get("duration_s") or 0)


def is_new(p):
    """made in the bot's current format: only these are compared, and only they count as evidence for its weights"""
    return p["bot"] in CFG["format_since"] and str(p["run_date"])[:10] >= CFG["format_since"][p["bot"]]


def first_line(p):
    """the hook as it's said: the reel's first line (else the title on its cover)"""
    lines = timeline(p).get("lines") or []
    return (lines[0].get("text") if lines else None) or p.get("hook") or ""


def silent(p): return timeline(p).get("kind") == "music"


def peopled(p): return timeline(p).get("kind") == "story" or timeline(p).get("shape") == "story"          # a story with people in it, as they are now and as they were until 2026-12-30


def comparable(p, r):
    """Posts whose % viewed can be compared: a closed 7-day window, enough viewers for a percentage to mean something, and
    no longer than a reel of ours normally is. People watch a smaller share of a longer video whatever its shape, so the reels
    without a voice, which are shorter, and the stories, which are longer, are not among them: each has a list of its own."""
    return bool(r) and not silent(p) and not peopled(p) and (r.get("views") or 0) >= CFG["min_views"] and r.get("avg_view_pct") is not None \
        and seconds(p, r) <= CFG["compare_up_to_s"]


def features(p):
    """what a reel can be compared by. The names are the bot's own, from the record it keeps of each reel (its timeline)."""
    tl, n = timeline(p), len(re.findall(r"[\w']+", first_line(p)))
    f = {"kind": tl.get("kind"), "feature": tl.get("feature"), "shape": p.get("shape") or tl.get("shape"), "track": tl.get("track"),
         "tone": tl.get("tone"), "subject": p.get("subject"), "level": p.get("level"),
         "hook_words": None if not n else "≤7" if n <= 7 else "8-10" if n <= 10 else "11+"}
    return {k: v for k, v in f.items() if v}


def line_notes(p, r):
    """Where viewers left, per voice line and per shot: lines that lost ≥ min_drop of the audience at
    ≥ times_typical the post's typical rate. Plus the audience left at 3 s and at the end."""
    tl = timeline(p); curve, dur = r.get("retention"), r.get("duration_s") or tl.get("seconds")
    if not curve or not dur: return None
    w = lambda t: w_at(curve, min(1.0, max(0.0, t / dur)))
    out = {"at_3s": round(w(3.0), 3), "at_end": round(w(dur), 3), "start": round(w(0), 3), "lines": [], "scenes": []}
    for kind, items, label in (("lines", tl.get("lines") or [], lambda i, l: l.get("text")),
                               ("scenes", tl.get("scenes") or [], lambda i, s: s.get("id"))):
        spans = []
        for i, it in enumerate(items):
            t0, t1 = (it["at"], it["at"] + it["dur"]) if kind == "lines" else (it["from"], it["to"])
            t1 = min(t1, dur)
            if t1 - t0 < 0.3: continue
            drop = w(t0) - w(t1); spans.append((i, t0, t1, drop, drop / (t1 - t0), label(i, it)))
        typical = median([s[4] for s in spans if s[4] > 0]) or 0
        for i, t0, t1, drop, rate, text in spans:
            flag = drop >= CFG["line_flag"]["min_drop"] and typical > 0 and rate >= CFG["line_flag"]["times_typical"] * typical
            out[kind].append({"n": i + 1, "from": round(t0, 2), "to": round(t1, 2), "lost": round(drop, 3),
                              "x_typical": round(rate / typical, 1) if typical else None, "flag": flag, "text": text})
    return out


LISTED = (("view_pct", "avg_view_pct"), ("views", "views"), ("likes", "likes"), ("comments", "comments"),
          ("shares", "shares"), ("new_subscribers", "subs_gained"))      # per post, as YouTube gives them; the first one ranks


def picked_topics(R):
    """{bot: {topic: the day it was added from the weekly look at popular videos}}, from the marks research.py leaves in topics.json"""
    out = {}
    for bot, rp in CFG["repos"].items():
        p = os.path.join(R[bot], rp["topics"])
        T = json.load(open(p, encoding="utf-8"))["topics"] if os.path.exists(p) else []
        out[bot] = {t["slug"]: str(t["research"])[:10] for t in T if t.get("research")}
    return out


def medians(xs):
    """how many Shorts, their median % viewed and their median views: as YouTube counts them, never divided by one another"""
    pct, views = ([x["r7"][k] for x in xs] for k in ("avg_view_pct", "views")); return {"posts": len(xs), "median_view_pct": median(pct), "median_views": median(views)}


def say(m): return f"{m['posts']} Short(s)" + ("" if m["median_view_pct"] is None else f", median % viewed {round(m['median_view_pct'], 1)}, median views {round(m['median_views'])}")


def beside_the_rest(compared):
    """The Shorts on topics from popular videos next to the others made since the first of them. None before the first one has a full week."""
    popular = [x for x in compared if x["research"]]
    if not popular: return None
    since = min(str(x["post"]["run_date"])[:10] for x in popular)
    return {"popular": medians(popular), "others": medians([x for x in compared if not x["research"] and str(x["post"]["run_date"])[:10] >= since]), "since": since}


def post_table(xs):
    """The posts, best % viewed first, with YouTube's other numbers beside it."""
    n = lambda v: "" if v is None else int(v) if float(v).is_integer() else v
    md = ["| post | hook | % viewed | views | likes | comments | shares | new subscribers | features |", "|---" * 9 + "|"]
    for x in sorted(xs, key=lambda x: -x["r7"]["avg_view_pct"]):
        md.append(f"| {x['key']} | {(x['hook'] or '')[:50]} | {x['r7']['avg_view_pct']} | "
                  + " | ".join(str(n(x["r7"].get(k))) for _, k in LISTED[1:]) + " | "
                  + ", ".join(f"{k}={v}" for k, v in x["features"].items()) + (", topic from popular videos" if x["research"] else "") + " |")
    return md + [""]


def cmd_analyze(a):
    today = day(a.date); posts = load(a.posts)
    platform = load(os.path.join(a.work, "matches.json"), {}).get("platform", "youtube")
    rows = {(r["media_id"], int(r["window_days"])): numeric(r) for r in load(a.perf) if r.get("platform", "youtube") == platform}
    for r in stats_rows(a.work): rows[(r["media_id"], r["window_days"])] = r     # this run's fresh reads
    m = load(os.path.join(a.work, "matches.json"), {}).get("matches", {})
    marks = picked_topics(repos(a.repos)) if a.repos else {}
    res = {"date": a.date, "platform": platform, "bots": {}}
    md = [f"# Analysis {a.date} ({platform})", "", f"Posts that went to {platform}: {sum(1 for p in posts if posted_title(p, platform))}; "
          f"matched to a video: {len(m)}.", ""]
    made = [{"key": key(p), "slug": p.get("slug"), "hook": first_line(p), "video": m[key(p)]["video"], "published": m[key(p)]["published"],
             "features": features(p), "r7": rows.get((m[key(p)]["video"], 7)), "r28": rows.get((m[key(p)]["video"], 28)), "post": p} for p in posts if key(p) in m]
    for x in made: x["compared"] = comparable(x["post"], x["r7"])
    before = medians([x for x in made if x["compared"] and not is_new(x["post"])])       # both bots' posts in the older formats: one line, nothing more
    for bot, since in CFG["format_since"].items():
        P = [x for x in made if x["post"]["bot"] == bot and is_new(x["post"])]
        for x in P:
            x["research"] = marks.get(bot, {}).get(x["post"].get("topic"), "9999") <= str(x["post"]["run_date"])[:10]
            x["retention"] = line_notes(x["post"], x["r7"]) if x["r7"] else None
        compared = [x for x in P if x["compared"]]
        longer = [x for x in P if x["r7"] and x["r7"].get("avg_view_pct") is not None and not silent(x["post"]) and not peopled(x["post"]) and seconds(x["post"], x["r7"]) > CFG["compare_up_to_s"]]
        quiet, people = ([x for x in P if which(x["post"]) and x["r7"] and x["r7"].get("avg_view_pct") is not None and (x["r7"].get("views") or 0) >= CFG["min_views"]]
                         for which in (silent, peopled))
        now = medians(compared); hooks = sorted((x for x in P if x["retention"]), key=lambda x: -x["retention"]["at_3s"])
        med_3s = median([x["retention"]["at_3s"] for x in hooks])
        # patterns: groups with ≥ min_posts compared posts, in dimensions where at least two groups have that many
        patterns, of_dim = {}, {}
        for dim in sorted({d for x in compared for d in x["features"]}):
            groups = {}
            for x in compared:
                if dim in x["features"]: groups.setdefault(x["features"][dim], []).append(x["r7"]["avg_view_pct"])
            ok = {g: s for g, s in groups.items() if len(s) >= CFG["min_posts"]}
            if len(ok) >= 2 or (dim in CFG["dimensions"].get(bot, []) and ok):
                patterns[dim] = {g: {"n": len(s), "median_view_pct": round(median(s), 1)} for g, s in sorted(groups.items())}
                of_dim[dim] = median([v for s in groups.values() for v in s])     # what the app made is weighed among the app reels only
        searched = beside_the_rest(compared)
        new = [x for x in P if x["r7"] and today - day(x["r7"]["window_to"]) <= dt.timedelta(days=7 + CFG["lag_days"])]
        res["bots"][bot] = {"since": since, "posts": len(P), "compared": len(compared), "median_view_pct": now["median_view_pct"], "median_at_3s": med_3s,
                            "before": before, "patterns": patterns, "median_of": of_dim, "research": searched,
                            "per_post": [{k: x.get(k) for k in ("key", "slug", "hook", "video", "features", "compared", "research")} |
                                         {f"{n}_7d": (x["r7"] or {}).get(k) for n, k in LISTED} |
                                         {"views_28d": (x["r28"] or {}).get("views"), "retention": x.get("retention"),
                                          "new_this_week": x in new} for x in P]}
        md += [f"## Reels since {since}", "",
               f"{len(P)} matched post(s), {len(compared)} compared: a complete 7-day window, ≥ {CFG['min_views']} views, up to {CFG['compare_up_to_s']} s long. "
               f"These: {say(now)}, median audience left at 3 s {med_3s}. Before the change of format, both bots: {say(before)}.", ""]
        if compared: md += post_table(compared)
        if longer:
            md += [f"Longer posts (over {CFG['compare_up_to_s']} s): not compared, since a longer video is watched to a smaller share "
                   "whatever its shape.", ""] + post_table(longer)
        if people:
            md += [f"Reels with people (a story, 55 to 80 s): {say(medians(people))}. Look at them beside each other, not beside the reels above: a longer "
                   "video is watched to a smaller share. No weight moves with them.", ""] + post_table(people)
        if quiet:
            md += [f"Reels without a voice (only music, 15 to 28 s): {say(medians(quiet))}. Look at them beside each other, not beside the reels above: a shorter "
                   "video is watched to a bigger share.", ""] + post_table(quiet)
        if searched: md += [f"Topics from popular videos: {say(searched['popular'])}. The others since {searched['since']}: {say(searched['others'])}.", ""]
        if patterns:
            md += [f"Patterns (each group's median % viewed; only groups of ≥ {CFG['min_posts']} posts count):", ""]
            for dim, g in patterns.items():
                md.append(f"- {dim}: " + "; ".join(f"{k} {v['median_view_pct']} (n={v['n']})" for k, v in g.items()))
            md.append("")
        else:
            md += [f"No patterns yet: no dimension has two groups of ≥ {CFG['min_posts']} compared posts.", ""]
        if hooks: md += ["Hooks, by the audience still there at 3 s:", ""] + [f"- {x['retention']['at_3s']}: \"{x['hook']}\" ({x['key']})" for x in hooks] + [""]
        for x in new:
            rt = x.get("retention")
            if not rt: md.append(f"- {x['key']} ({x['slug']}): no retention curve or no timeline"); continue
            md.append(f"- {x['key']} ({x['slug']}): audience at 3 s {rt['at_3s']} (median {med_3s}), at the end {rt['at_end']}")
            for kind, what in (("lines", "line"), ("scenes", "shot")):
                for s in rt[kind]:
                    if s["flag"]: md.append(f"  - {what} {s['n']} ({s['from']}–{s['to']} s) lost {round(100 * s['lost'])} pts, {s['x_typical']}× its typical rate: \"{s['text']}\"")
        md.append("")
    os.makedirs(a.work, exist_ok=True)
    json.dump(res, open(os.path.join(a.work, "analysis.json"), "w"), indent=1, ensure_ascii=False, default=str)
    open(os.path.join(a.work, "analysis.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


# ── phases, steering, checks ─────────────────────────────────────────────────────────────────────────────────────────
def repos(s):
    o, i = (os.path.expanduser(x) for x in s.split(","))
    return {"outreach": o, "improve": i}


def prior_runs(improve, date=None):
    """earlier runs since the bot's last change of format: a new format starts from the first phase again"""
    since = min(CFG["format_since"].values()); days = [os.path.basename(f)[:-3] for f in glob.glob(os.path.join(improve, "log", "*.md"))]
    return len([d for d in days if d >= since and d != date])


def phase_for(improve, date=None):
    n = prior_runs(improve, date) + 1
    for ph in CFG["phases"]:
        if ph["until_run"] is None or n <= ph["until_run"]: return n, ph
    return n, CFG["phases"][-1]


def cmd_phase(a):
    R = repos(a.repos); n, ph = phase_for(R["improve"], a.date)
    print(json.dumps({"run": n, **ph}, indent=1))


def git_show(repo, path):
    r = subprocess.run(["git", "-C", repo, "show", f"HEAD:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def read_weights(text, dims):
    try: raw = (json.loads(text).get("weights") or {}) if text else {}
    except ValueError: raw = {}
    return {d: {n: float((raw.get(d) or {}).get(n, 1)) for n in names} for d, names in dims.items()}


def steered(repo, bot):
    """{dimension: [names]} this bot lets us steer. The names are the ones in its own steering.json at its last commit,
    so a type or shape it renames is followed here instead of living in a second list that falls behind (2026-12-23)."""
    try: w = json.loads(git_show(repo, CFG["repos"][bot]["steering"]) or "{}").get("weights") or {}
    except ValueError: w = {}
    return {d: list(w.get(d) or {}) for d in CFG["dimensions"][bot]}


def cmd_steer(a):
    R = repos(a.repos); n, ph = phase_for(R["improve"], a.date)
    A = load(os.path.join(a.work, "analysis.json"), {})
    out = {"run": n, "phase": ph["name"], "bots": {}}
    for bot in CFG["dimensions"]:
        dims = steered(R[bot], bot)
        path = os.path.join(R[bot], CFG["repos"][bot]["steering"])
        cur = read_weights(open(path).read() if os.path.exists(path) else None, dims)
        st = (A.get("bots") or {}).get(bot) or {}; pats = st.get("patterns") or {}
        new, why = {}, []
        for d, names in dims.items():
            new[d] = {}; med = (st.get("median_of") or {}).get(d)
            for name in names:
                g = (pats.get(d) or {}).get(name)
                if g and med and g["n"] >= CFG["min_posts"]:       # this group's median against all of them, pulled to 1 while n is small
                    target = math.exp(math.log(max(g["median_view_pct"] / med, 1e-3)) * g["n"] / (g["n"] + CFG["shrink_k"]))
                else:
                    target = cur[d][name]          # no evidence either way: leave it
                target = min(ph["weight_max"], max(ph["weight_min"], target))
                step = max(-ph["step"], min(ph["step"], target - cur[d][name]))
                w = round(round((cur[d][name] + step) / 0.05) * 0.05, 2)   # between the current weight and the target
                new[d][name] = w
                if abs(w - cur[d][name]) > 1e-9:
                    why.append({"change": f"{d} {name}: {cur[d][name]:g} → {w:g}"}      # the log is public: it takes this and the
                               | ({"posts": g["n"], "median_view_pct": g["median_view_pct"], "median_of_all": round(med, 1)}   # number of posts
                                  if g and med else {"why": "phase limits"}))
        out["bots"][bot] = {"weights": new, "changes": why}
        if a.write:
            doc = json.load(open(path)) if os.path.exists(path) else {}
            doc["weights"] = new
            if why: doc["updated"] = a.date
            open(path, "w").write(json.dumps(doc, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"run {n}, phase {ph['name']}: {ph['why']}", file=sys.stderr)


def feedback_problems(text, old, ph, date):
    lines = text.splitlines(); bad = []
    if len(lines) > CFG["feedback"]["max_lines"]: bad.append(f"{len(lines)} lines: {CFG['feedback']['max_lines']} at most, the heading included")
    if not lines or not lines[0].startswith("# "): bad.append("the first line must stay the '# ' heading")
    old_set = set((old or "").splitlines())
    added = [l for l in lines[1:] if l.strip() and l not in old_set]
    if len(added) > ph["new_lines"]: bad.append(f"{len(added)} new or changed lines: this run ({ph['name']}) allows {ph['new_lines']}")
    for l in lines[1:]:
        if not l.strip(): continue
        if not l.startswith("- "): bad.append(f"not a '- ' bullet: {l[:60]}"); continue
        if len(l) > CFG["feedback"]["max_chars"]: bad.append(f"longer than {CFG['feedback']['max_chars']} characters: {l[:60]}…")
        m = EVIDENCE.search(l)
        if not m: bad.append(f"no evidence tag '[n=<posts>; <date>]' at the end: {l[:60]}"); continue
        if l in added and m.group(2) != date: bad.append(f"a new line's evidence tag must carry today's date ({date}): {l[:60]}")
        if int(m.group(1)) < CFG["min_posts"] and not re.search(r"\b(lines?|scenes?)\b|\d\s?s\b", l[:m.start()]):
            bad.append(f"n={m.group(1)} is fewer than {CFG['min_posts']} posts: only a line- or scene-level retention note may rest on fewer: {l[:60]}")
        if not re.search(r"\d", l[:m.start()]): bad.append(f"no number behind it (over how many posts, or which line and seconds): {l[:60]}")
        bad += [f"{p}: {l[:60]}" for p in public_problems(l[:m.start()])]
    return bad


def cmd_check(a):
    R = repos(a.repos); n, ph = phase_for(R["improve"], a.date); bad = []
    for bot in CFG["dimensions"]:
        dims, rp = steered(R[bot], bot), CFG["repos"][bot]
        fb = os.path.join(R[bot], rp["feedback"])
        if os.path.exists(fb):
            bad += [f"{bot} {rp['feedback']}: {b}" for b in feedback_problems(open(fb).read(), git_show(R[bot], rp["feedback"]), ph, a.date)]
        else: bad.append(f"{bot}: {rp['feedback']} is missing")
        sp = os.path.join(R[bot], rp["steering"])
        try: doc = json.load(open(sp))
        except (OSError, ValueError) as e: bad.append(f"{bot} {rp['steering']}: unreadable ({e})"); continue
        extra = set((doc.get("weights") or {})) - set(dims)
        if extra: bad.append(f"{bot} {rp['steering']}: dimensions it doesn't steer: {sorted(extra)}")
        old, now = read_weights(git_show(R[bot], rp["steering"]), dims), read_weights(json.dumps(doc), dims)
        for d, names in dims.items():
            unknown = set((doc.get("weights") or {}).get(d) or {}) - set(names)
            if unknown: bad.append(f"{bot} {d}: unknown names {sorted(unknown)}")
            for name in names:
                w, w0 = now[d][name], old[d][name]
                if not (ph["weight_min"] - 1e-9 <= w <= ph["weight_max"] + 1e-9) and abs(w - w0) > 1e-9:
                    bad.append(f"{bot} {d} {name} = {w:g}: this run ({ph['name']}) keeps weights in {ph['weight_min']:g}–{ph['weight_max']:g}")
                if abs(w - w0) > ph["step"] + 1e-9:
                    bad.append(f"{bot} {d} {name}: {w0:g} → {w:g} moves more than {ph['step']:g} in one run ({ph['name']})")
    log = os.path.join("log", f"{a.date}.md"); there = os.path.exists(os.path.join(R["improve"], log))
    if there:                            # but not research.py's numbered rows: a topic's own numbers aren't ours, and it checks them itself
        bad += [f"{log}: {p}: {l[:60]}" for l in open(os.path.join(R["improve"], log), encoding="utf-8").read().splitlines()
                if not re.match(r"\d+\. \{", l) for p in public_problems(l)]
    print(f"run {n}, phase {ph['name']}: {ph['why']}")
    if bad: print("NOT READY TO COMMIT"); [print("  - " + b) for b in bad]; sys.exit(1)
    print("feedback.md and steering.json are ok" + f", and so is {log}" * there)


def q(v):
    """A SQL string in printable ASCII only (anything else becomes chr(<code point>)): the trip into an execute_sql call
    mangles non-ASCII and backslashes (the reel bots' reel_sql.py / teach_sql.py, confirmed 2026-10-14)."""
    if v is None: return "NULL"
    parts, run = [], []
    for ch in str(v):
        if " " <= ch <= "~" and ch != "\\": run.append("''" if ch == "'" else ch)
        else:
            if run: parts.append("'" + "".join(run) + "'"); run = []
            parts.append(f"chr({ord(ch)})")
    if run or not parts: parts.append("'" + "".join(run) + "'")
    return parts[0] if len(parts) == 1 else "(" + " || ".join(parts) + ")"


def cmd_run_sql(a):
    R = repos(a.repos); n, ph = phase_for(R["improve"], a.date)
    A = load(os.path.join(a.work, "analysis.json"), {})
    summary = open(a.summary, encoding="utf-8").read().strip()
    if not summary or len(summary) > 1500: sys.exit("summary: 1-1500 characters (the growth report quotes it)")
    changes = {"run": n, "phase": ph["name"], "platform": A.get("platform", "youtube"), "bots": {}}
    for bot in CFG["dimensions"]:
        dims, rp = steered(R[bot], bot), CFG["repos"][bot]
        old = read_weights(git_show(R[bot], rp["steering"]), dims)
        sp = os.path.join(R[bot], rp["steering"])
        now = read_weights(open(sp).read() if os.path.exists(sp) else None, dims)
        w = [{"dim": d, "name": k, "from": old[d][k], "to": now[d][k]} for d in dims for k in dims[d] if abs(old[d][k] - now[d][k]) > 1e-9]
        fp = os.path.join(R[bot], rp["feedback"])
        new_lines = [l for l in (open(fp).read().splitlines() if os.path.exists(fp) else []) if l.startswith("- ")]
        old_lines = [l for l in (git_show(R[bot], rp["feedback"]) or "").splitlines() if l.startswith("- ")]
        st = (A.get("bots") or {}).get(bot) or {}
        changes["bots"][bot] = {"posts": st.get("posts"), "compared": st.get("compared"), "weights": w,
                                "feedback_added": [l for l in new_lines if l not in old_lines],
                                "feedback_dropped": [l for l in old_lines if l not in new_lines],
                                "feedback_lines": len(new_lines)}
    print("insert into public.improvement_runs (run_date, summary, changes)\nvalues (" + q(a.date) + "::date, " + q(summary) +
          ", " + q(json.dumps(changes, ensure_ascii=False)) + "::jsonb)\non conflict (run_date) do update set summary = excluded.summary, "
          "changes = excluded.changes, created_at = now()\nreturning run_date, length(summary) as summary_chars;")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sql"); s.add_argument("what", choices=["posts", "uploads"]); s.add_argument("--platform", default="youtube")
    t = sub.add_parser("todo"); t.add_argument("--date", required=True); t.add_argument("--posts", required=True)
    t.add_argument("--platform", default="youtube")
    t.add_argument("--uploads", required=True); t.add_argument("--perf"); t.add_argument("--work", required=True)
    p = sub.add_parser("perf-sql"); p.add_argument("--work", required=True)
    n = sub.add_parser("analyze"); n.add_argument("--date", required=True); n.add_argument("--posts", required=True)
    n.add_argument("--perf"); n.add_argument("--work", required=True); n.add_argument("--repos")
    st = sub.add_parser("steer"); st.add_argument("--date", required=True); st.add_argument("--work", required=True)
    st.add_argument("--repos", required=True); st.add_argument("--write", action="store_true")
    c = sub.add_parser("check"); c.add_argument("--date", required=True); c.add_argument("--repos", required=True)
    ph = sub.add_parser("phase"); ph.add_argument("--repos", required=True); ph.add_argument("--date")
    rs = sub.add_parser("run-sql"); rs.add_argument("--date", required=True); rs.add_argument("--work", required=True)
    rs.add_argument("--repos", required=True); rs.add_argument("--summary", required=True)
    a = ap.parse_args()
    {"sql": cmd_sql, "todo": cmd_todo, "perf-sql": cmd_perf_sql, "analyze": cmd_analyze, "steer": cmd_steer,
     "check": cmd_check, "phase": cmd_phase, "run-sql": cmd_run_sql}[a.cmd](a)


if __name__ == "__main__":
    main()
