#!/usr/bin/env python3
"""The weekly topic search (RUNBOOK.md "After the report"): which subjects take off on small channels right now.

Armaan looks up two searches on YouTube Studio's Research page and pastes what it shows. Studio itself says which Shorts
got far more views than their channel usually gets, so nothing here reads other channels' numbers through our YouTube
access or works out such a figure (YouTube's API rules bar both). The run sorts the Shorts by subject; this script counts.

  research.py ask   --date D --repos OUT,TEACH,IMPROVE --work W
                      the request that ends the weekly report: this week's search for each bot. Leaves a bot out once the
                      topics picked for it have had their chance and did no better than its others (W/analysis.json)
  research.py check --date D --repos OUT,TEACH,IMPROVE --work W
                      reads W/research/: <bot>-took-off.txt and <bot>-all.txt (the pasted text), <bot>.json (its Shorts as
                      {"search", "took_off": [[title, channel, subject], …], "others": […]}), suggestions.json and, for
                      topics already on a list, used.json. Prints the numbered list to send, or what's wrong (exit 1)
  research.py add   --date D --repos OUT,TEACH,IMPROVE --work W --pick 1,3 | none
                      writes the topics Armaan named, and no others, into the bots' topics.json, and what came of the
                      search into log/D.md. Both bots use a marked topic first, at most one a day
  research.py stop  --date D --repos OUT,TEACH,IMPROVE --why "…"
                      stops asking until a search is pasted again

suggestions.json: [{"bot": "teaching" | "outreach", "theme": <the subject, as in the lists>, "like": [<one to three titles
that took off with the same question>], "topic": {<a new topic>} | "<slug of one already on that bot's list>",
"not_the_same_as": [<slugs that look alike and were compared>]}, …]
"""
import argparse, datetime as dt, glob, json, os, re, sys, unicodedata

from improve import CFG, IST, day, load, repos

C = CFG["research"]
NAME = {"teaching": "learning bot", "outreach": "outreach bot"}
LISTS = (("took_off", "took-off", "that took off"), ("others", "all", "others"))
NEEDS = {"teaching": ("slug", "subject", "tier", "level", "visual", "formats", "topic", "claim"),
         "outreach": ("subject", "topic", "slug", "level", "notes")}      # the rest of an outreach topic is always the same
ONE_OF = {"teaching": ("subject", "tier", "level", "visual"), "outreach": ("subject", "level")}      # as used in the bot's own list
SIZE = {"topic": (8, 80), "claim": (10, 250), "notes": (60, 400)}
MARK, OFF, PASSED = "Topic research: ", "Topic research: off. ", "Passed over: "


def fail(*problems):
    print("NOT READY"); [print("  - " + p) for p in problems]; sys.exit(1)


# ── the bots' topic lists and the log ────────────────────────────────────────────────────────────────────────────────
def list_path(R, bot): return os.path.join(R[bot], CFG["repos"][bot]["topics"])
def log_path(R, date): return os.path.join(R["improve"], "log", f"{date}.md")
def read(p): return open(p, encoding="utf-8").read()


def log_lines(R, start):
    """(date, the rest of the line) for every log line that starts so, oldest first"""
    return [(os.path.basename(f)[:-3], l[len(start):].strip()) for f in sorted(glob.glob(os.path.join(R["improve"], "log", "*.md")))
            for l in read(f).splitlines() if l.startswith(start)]


def add_to_log(R, date, lines):
    if not os.path.exists(log_path(R, date)): fail(f"there is no log/{date}.md: --date is the day of the run that asked, and only a run writes a log")
    text = read(log_path(R, date))
    open(log_path(R, date), "w", encoding="utf-8").write(text.rstrip("\n") + "\n" + "\n".join(lines) + "\n")


# ── ask, stop ────────────────────────────────────────────────────────────────────────────────────────────────────────
def no_help(r):
    """The picked topics had their chance (enough Shorts with a full week, and others to set beside them) and were neither
    watched further nor seen more."""
    return bool(r) and r["posts"] >= C["enough_posts"] and r["others"] >= CFG["min_posts"] \
        and r["median_view_pct"] <= r["others_median_view_pct"] and r["median_views"] <= r["others_median_views"]


def cmd_ask(a):
    last = (log_lines(repos(a.repos), MARK) or [("", "")])[-1]
    if (MARK + last[1]).startswith(OFF.strip()):
        print(f"Topic search: off since {last[0]} ({(MARK + last[1])[len(OFF):].rstrip('.')}). Paste a search here any time to start it again."); return
    A, week, ask = load(os.path.join(a.work, "analysis.json"), {}).get("bots") or {}, day(a.date).toordinal() // 7, []   # weeks start on Sunday
    for bot, searches in C["searches"].items():
        r = (A.get(bot) or {}).get("research")
        if no_help(r):
            print(f"I've stopped asking for the {NAME[bot]}'s search: its {r['posts']} Shorts on picked topics were neither watched further nor "
                  f"seen more than its {r['others']} others since {r['since']}.\n")
        else: ask.append((searches[week % len(searches)], NAME[bot]))
    if not ask: return
    (first, who), rest = ask[0], ask[1:]
    steps = [f"In YouTube Studio, open Insights in the left menu, then Research at the top. Set these filters, or the closest there are: "
             f"{C['filters']}, Outlier Score: {C['took_off']}.",
             f"Search **{first}** (for the {who}). Scroll down a few times, select everything on the page, copy it and paste it here.",
             "Take off the Outlier Score filter, nothing else, and paste that page too."]
    steps += [f"Put the filter back and do the same two pastes for **{s}** (for the {w})." for s, w in rest]
    print("**This week's topic search** (optional, about 5 minutes, on a computer)\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1)) +
          f"\n\nA screenshot works if the text won't copy. I'll compare the lists and send back up to {C['at_most']} topics to choose from. "
          "If you skip it, nothing changes. If Studio has no such page, tell me and I'll stop asking.")


def cmd_stop(a):
    add_to_log(repos(a.repos), a.date, [OFF + re.sub(r"\s+", " ", a.why).strip().rstrip(".") + "."])
    print("stopped: the next runs mention it in one line and ask for nothing")


# ── the pasted lists ─────────────────────────────────────────────────────────────────────────────────────────────────
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-"})
def plain(s): return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(s)).translate(QUOTES).casefold()).strip()


def found(work, bot):
    """The bot's two lists and what's wrong with them: every Short has to be in the text Armaan pasted, once, with a subject."""
    at = lambda name: os.path.join(work, "research", name)
    f = load(at(f"{bot}.json"), {})
    if not f: return None, []
    bad, seen = [] if str(f.get("search") or "").strip() else [f"{bot}.json: which search was it?"], set()
    for k, name, label in LISTS:
        rows = f[k] = f.get(k) or []; p = at(f"{bot}-{name}.txt")
        text = plain(read(p)) if os.path.exists(p) else ""
        if len(rows) < C["min_shorts"]: bad.append(f"{NAME[bot]}: {len(rows)} Shorts {label}; it takes at least {C['min_shorts']} to compare")
        for x in rows:
            if not (isinstance(x, list) and len(x) == 3 and all(isinstance(v, str) and v.strip() for v in x)):
                bad.append(f"{bot}.json {k}: a Short needs its title, channel and subject: {x}"); continue
            who = (plain(x[0]), plain(x[1]))
            if not all(w in text for w in who): bad.append(f"{bot}.json {k}: not in the pasted text ({bot}-{name}.txt): {x[0]} | {x[1]}")
            if who in seen: bad.append(f"{bot}.json {k}: listed twice (a Short that took off isn't one of the others): {x[0]} | {x[1]}")
            seen.add(who)
    return f, bad


def about(rows, theme): return [x for x in rows if len(x) == 3 and plain(x[2]) == plain(theme)]


def evidence(f, theme):
    """How often the subject turns up among the Shorts that took off and among the others, and why that isn't enough (or None)."""
    hits, rest = about(f["took_off"], theme), about(f["others"], theme)
    e = {"n": len(hits), "of": len(f["took_off"]), "channels": len({plain(x[1]) for x in hits}), "others": len(rest), "of_others": len(f["others"])}
    if plain(theme) in ("other", "others", "none", ""): why = "not a subject"
    elif not hits: why = "no Short that took off is about this"
    elif e["channels"] < C["min_channels"]: why = f"took off on {e['channels']} channel{'s' * (e['channels'] != 1)}; it takes {C['min_channels']}"
    elif e["n"] * e["of_others"] < C["times_as_common"] * e["others"] * e["of"]:
        why = f"about as common among the others ({e['others']} of {e['of_others']}) as among those that took off ({e['n']} of {e['of']})"
    else: why = None
    return e, why


# ── a suggested topic ────────────────────────────────────────────────────────────────────────────────────────────────
STOP = set("a an the and or but of to in on at for with from by is are was be it its this that these those you your i we our so than as into "
           "up out about how what why when it's vs not no does do doesn't don't can can't has have one two every same any all only just which "
           "where who then them they their there more most much many very if else off over under between without within each other another "
           "still never always really exactly".split())


def words(t):
    s = plain(f"{t['topic']} {t['slug'].replace('-', ' ')}")
    return {re.sub(r"ies$", "y", w) if w.endswith("ies") else re.sub(r"(?<=[a-z]{3})s$", "", w) for w in re.findall(r"[a-z0-9']+", s) if w not in STOP and len(w) > 2}


def look_alikes(t, others):
    """Topics that share at least two of their main words, and two in five of the shorter one's. A net for the obvious ones:
    on the bots' own lists it finds about half of the topics known to be the same (2026-12-24), so the run reads both lists."""
    A = words(t)
    return [o for o in others if o["slug"] != t["slug"] and len(A & words(o)) >= max(2, 0.4 * min(len(A), len(words(o))))]


def names(slug, bot, T):
    """the topic's name in either bot's list: an outreach topic lists the learning bot's versions of it under "teaching" """
    if bot == "outreach": return {slug} | {x for o in T["outreach"] if o["slug"] == slug for x in o.get("teaching") or []}
    return {slug} | {o["slug"] for o in T["outreach"] if slug in (o.get("teaching") or [])}


def new_topic_problems(t, bot, T, earlier, compared):
    bad = []
    extra = set(t) - set(NEEDS[bot]) - ({"famous"} if bot == "teaching" else set())
    if extra: bad.append(f"fields it doesn't take: {', '.join(sorted(extra))}")
    missing = [k for k in NEEDS[bot] if not t.get(k)]
    if missing: return bad + [f"missing: {', '.join(missing)}"]
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(t["slug"])) or len(t["slug"]) > 50: return bad + [f"slug: lower-case words and hyphens, 50 characters at most: {t['slug']}"]
    own = [x for x in T[bot] if bot == "teaching" or x.get("reel")]
    for k in ONE_OF[bot]:
        if t[k] not in (ok := sorted({x[k] for x in own if x.get(k)})): bad.append(f"{k} {t[k]!r}: the {NAME[bot]} uses {', '.join(ok)}")
    if bot == "teaching" and t["formats"] != ["reel"]: bad.append("formats: [\"reel\"]")
    if t.get("famous", True) is not True: bad.append("famous: true, or leave it out")
    for k, (lo, hi) in SIZE.items():
        if k in NEEDS[bot] and not lo <= len(str(t[k])) <= hi: bad.append(f"{k}: {lo} to {hi} characters, not {len(str(t[k]))}")
    for b in T:
        if t["slug"] in {x["slug"] for x in T[b]}: bad.append(f"{t['slug']} is already in the {NAME[b]}'s list")
    for o in look_alikes(t, T["teaching"] + T["outreach"] + earlier):
        if o["slug"] not in compared:
            bad.append(f"looks like {o['slug']} (\"{o['topic']}\"): if that's the same lesson, use it instead; if not, name it in not_the_same_as")
    return bad


USED_SQL = """select s.topic, u.bot, u.used_as, max(u.day) as last_used, coalesce(bool_or(u.posted), false) as posted
from unnest(array[%s]) as s(topic)
left join (
  select 'teaching' as bot, topic_slug as topic, 'reel' as used_as, run_date as day, status = 'approved' as posted from public.teaching_posts
  union all select 'outreach', topic, 'reel', run_date, status = 'approved' from public.outreach_reels
  union all select 'outreach', topic, 'carousel', (created_at at time zone 'Asia/Kolkata')::date, status in ('approved', 'posted') from public.outreach_drafts
) u on u.topic = s.topic
group by 1, 2, 3 order by 1, 2, 3;"""


def old_topic_problems(slug, bot, T, used, date):
    """a topic already on the bot's list may only move up if neither bot has covered it: posted as a reel once is covered"""
    t = next((x for x in T[bot] if x["slug"] == slug), None)
    if not t: return [f"{slug} is not in the {NAME[bot]}'s list"]
    if bot == "outreach" and not t.get("reel"): return [f"{slug} is not a reel topic"]
    if t.get("research"): return [f"{slug} was already picked, on {t['research']}"]
    if t.get("series"): return [f"{slug} is part of a series, which has its own order"]
    if t.get("status") == "retired": return [f"{slug} is retired"]
    bad = []
    for r in used:
        if r["topic"] not in names(slug, bot, T) or not r.get("last_used"): continue
        what = f"{r['topic']}: {'posted' if r['posted'] else 'made'} as a {r['used_as']} on {r['last_used']}"
        if r["posted"] and r["used_as"] == "reel" or day(date) - day(r["last_used"]) < dt.timedelta(days=C["reused_after_days"]): bad.append(f"already covered ({what})")
    return bad


# ── check ────────────────────────────────────────────────────────────────────────────────────────────────────────────
def review(a):
    """Everything check and add need: the lists, each suggestion with its evidence and problems, and what's wrong overall."""
    R = repos(a.repos); T = {b: json.loads(read(list_path(R, b)))["topics"] for b in NAME}
    F, bad = {}, []
    for bot in NAME:
        f, problems = found(a.work, bot); bad += problems
        if f: F[bot] = f
    at = lambda name: os.path.join(a.work, "research", name)
    S, used = load(at("suggestions.json")), load(at("used.json"))
    if not F: bad.append(f"no search in {at('')}: save the pasted text and its lists first")
    if len(S) > C["at_most"]: bad.append(f"{len(S)} suggestions: {C['at_most']} at most")
    over = {s: d for d, l in log_lines(R, PASSED) if d != a.date for s in re.split(r",\s*", l)}
    ask = sorted({n for s in S if isinstance(s.get("topic"), str) and s.get("bot") in T for n in names(s["topic"], s["bot"], T)
                  if any(x["slug"] == s["topic"] for x in T[s["bot"]])} - {r["topic"] for r in used})
    out, earlier = [], []
    for s in S:
        bot, theme, t = s.get("bot"), str(s.get("theme") or ""), s.get("topic"); old = isinstance(t, str); p, like, e = [], [], None
        if bot not in NAME: out.append({"problems": [f"which bot? {bot}"]}); continue
        if bot not in F: p.append(f"no search pasted for the {NAME[bot]}")
        else:
            e, why = evidence(F[bot], theme)
            if why: p.append(f"{theme or 'theme'}: {why}")
            hits = {plain(x[0]): x for x in about(F[bot]["took_off"], theme)}
            if not 1 <= len(s.get("like") or []) <= 3: p.append("like: one to three titles that took off with the same question")
            for title in s.get("like") or []:
                if plain(title) in hits: like.append(hits[plain(title)])
                else: p.append(f"\"{title}\" isn't one of the {theme} Shorts that took off")
        if old:
            slug = t; p += old_topic_problems(t, bot, T, used, a.date); t = next((x for x in T[bot] if x["slug"] == slug), {"slug": slug, "topic": slug})
        else:
            t = t if isinstance(t, dict) else {}; slug = t.get("slug"); p += new_topic_problems(t, bot, T, earlier, s.get("not_the_same_as") or [])
        if slug in over: p.append(f"{slug} was passed over on {over[slug]}")
        if slug in {x["slug"] for x in earlier}: p.append(f"{slug} is suggested twice")
        if t.get("slug") and t.get("topic"): earlier.append(t)
        out.append({"bot": bot, "theme": theme, "topic": t, "old": old, "like": like, "evidence": e, "problems": p, "needs": sorted(names(slug, bot, T) & set(ask)) if old else []})
    return R, T, F, out, bad, ask


def subjects(f):
    """the subjects that took off at least twice, those that stand out first: where to look for topics"""
    rows = []
    for theme in {plain(x[2]) for x in f["took_off"] if len(x) == 3}:
        e, why = evidence(f, theme)
        if e["n"] >= 2 and "not a subject" not in (why or ""): rows.append((bool(why), -e["n"], theme, why or f"{e['n']} of {e['of']} that took off, {e['channels']} channels; {e['others']} of {e['of_others']} others"))
    return [f"    {'no ' if out else 'YES'} {theme}: {why}" for out, _, theme, why in sorted(rows)]


def cmd_check(a):
    R, T, F, S, bad, ask = review(a)
    for bot, f in F.items(): print(f"{NAME[bot]}, \"{f.get('search')}\": {len(f['took_off'])} took off, {len(f['others'])} others", *subjects(f), sep="\n")
    print()
    bad += [f"{i}. {p}" for i, s in enumerate(S, 1) for p in s["problems"]]
    if ask:
        print(f"Have these been used? Run this and save its rows as {os.path.join(a.work, 'research', 'used.json')}, then check again:\n")
        print(USED_SQL % ", ".join(f"'{re.sub('[^a-z0-9-]', '', n)}'" for n in ask) + "\n"); bad.append("used.json doesn't cover every topic yet")
    if bad: fail(*bad)
    if not S: print("No suggestions. If no subject stands out, say so to Armaan and log it: add --pick none."); return
    print("Send Armaan this list:\n")
    for i, s in enumerate(S, 1):
        t, e = s["topic"], s["evidence"]
        print(f"{i}. {t['topic']} ({NAME[s['bot']]}, {t['subject']}, {'already on the list: it would move to the front' if s['old'] else 'new'})\n"
              f"   {s['theme'][:1].upper() + s['theme'][1:]}: {e['n']} of the {e['of']} Shorts that took off, on {e['channels']} channels, and {e['others']} of the {e['of_others']} others. "
              f"Like {' and '.join(f'“{credit_title(x[0])}” by {x[1].strip()}' for x in s['like'])}.")


# ── add ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def credit_title(title): return re.sub(r"\s+", " ", re.sub(r"#\S+", " ", title)).strip() or title.strip()
def credit(like): return "; ".join(f"{x[1].strip()} '{credit_title(x[0])}'" for x in like)


def with_marks(s, today):
    """the topic as it goes into its bot's list: marked with the day, and naming the Shorts it must not copy"""
    t, by = dict(s["topic"]), credit(s["like"])
    if s["bot"] == "teaching":
        t["seen"] = f"{t['seen']}; {by}" if t.get("seen") else by
        return t | {"research": today}
    if not s["old"]:
        t = {"subject": t["subject"], "topic": t["topic"], "slug": t["slug"], "archetype": "micro-lesson", "level": t["level"], "safe_for": "all",
             "notes": t["notes"], "reel": True, "reel_only": True}                       # a diagram teaches it, and carousels have none
    return t | {"notes": f"{(t.get('notes') or '').rstrip()} Already covered by {by}: take a different angle.".strip(), "research": today}


def new_list(text, bot, topics):
    """The bot's topics.json with these topics in it, every other line as it was."""
    if bot == "outreach":
        doc = json.loads(text); by = {t["slug"]: t for t in topics}
        doc["topics"] = [by.pop(t["slug"], t) for t in doc["topics"]] + list(by.values())
        return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    lines = text.split("\n"); at = {json.loads(l.strip().rstrip(","))["slug"]: i for i, l in enumerate(lines) if l.startswith('  {"slug"')}   # one topic to a line
    for t in topics:
        row = "  " + json.dumps(t, ensure_ascii=False)
        if t["slug"] in at: lines[at[t["slug"]]] = row + ("," if lines[at[t["slug"]]].endswith(",") else "")
        else:
            i = max(at.values()); lines[i] += ","; lines.insert(i + 1, row); at[t["slug"]] = i + 1
    return "\n".join(lines)


def cmd_add(a):
    R, T, F, S, bad, ask = review(a)
    pick = [] if a.pick.strip().lower() == "none" else [x.strip() for x in a.pick.split(",")]
    if any(not x.isdigit() or not 1 <= int(x) <= len(S) for x in pick): fail(f"--pick {a.pick!r}: numbers from 1 to {len(S)}, or none")
    chosen = [S[i - 1] for i in sorted({int(x) for x in pick})]
    bad += [f"{S.index(s) + 1}. {p}" for s in chosen for p in s["problems"] + [f"used.json doesn't cover {n}" for n in s.get("needs") or []]]
    if not os.path.exists(log_path(R, a.date)): bad.append(f"there is no log/{a.date}.md: --date is the day of the run that asked, and only a run writes a log")
    if bad: fail(*bad)
    today = a.today or dt.datetime.now(IST).date().isoformat(); texts = {}
    for bot in NAME:
        topics = [with_marks(s, today) for s in chosen if s["bot"] == bot]
        if not topics: continue
        texts[bot] = new_list(read(list_path(R, bot)), bot, topics)
        was, now = [t["slug"] for t in T[bot]], {t["slug"]: t for t in json.loads(texts[bot])["topics"]}      # read it back before writing
        assert list(now) == was + [t["slug"] for t in topics if t["slug"] not in was] and all(now[t["slug"]] == t for t in topics), f"{bot}: the new topics.json doesn't read back"
    mine = {t["slug"] for b in T for t in T[b] if t.get("research")} | {s["topic"]["slug"] for s in chosen}
    passed = [slug for slug in ((s.get("topic") or {}).get("slug") for s in S) if slug and slug not in mine]
    e = lambda s: s["evidence"]
    log = [MARK + "; ".join(f"\"{f['search']}\" ({len(f['took_off'])} took off, {len(f['others'])} others)" for f in F.values()) + ".",
           "Picked by Armaan: " + ("; ".join(f"{s['topic']['slug']} ({s['bot']}, \"{s['theme']}\": {e(s)['n']} of {e(s)['of']} against {e(s)['others']} of "
                                            f"{e(s)['of_others']}, {e(s)['channels']} channels)" for s in chosen) or "none") + "."] + ([PASSED + ", ".join(passed)] if passed else [])
    for bot, text in texts.items(): open(list_path(R, bot), "w", encoding="utf-8").write(text)      # everything is worked out before anything is written
    add_to_log(R, a.date, log)
    print("\n".join([f"{NAME[s['bot']]}: {s['topic']['slug']} {'moved to the front' if s['old'] else 'added'}" for s in chosen] or ["nothing added"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("ask", "check", "add", "stop"):
        s = sub.add_parser(name); s.add_argument("--date", required=True); s.add_argument("--repos", required=True)
        if name != "stop": s.add_argument("--work", required=True)
        if name == "add": s.add_argument("--pick", required=True); s.add_argument("--today", help="default: today in IST")
        if name == "stop": s.add_argument("--why", required=True)
    a = ap.parse_args()
    {"ask": cmd_ask, "check": cmd_check, "add": cmd_add, "stop": cmd_stop}[a.cmd](a)


if __name__ == "__main__":
    main()
