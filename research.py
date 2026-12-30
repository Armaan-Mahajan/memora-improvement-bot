#!/usr/bin/env python3
"""The weekly look at popular videos (RUNBOOK.md stage 10): topics doing well on other channels, for our bot to cover in its
own way.

YouTube's search lists last month's most viewed short videos (supabase/youtube_popular.sql). The run reads that list and
picks up to five topics that suit our reels; this script holds them to the rules and puts them into the bot's list, where
they're the next ones made (Armaan, 2026-12-25). Only the topic is borrowed, in our own words: no title, channel name
or figure of theirs goes into a repository, and nothing is worked out from their numbers (YouTube's API rules; README "The
weekly look at popular videos").

  research.py look    --date D --repos BOT,IMPROVE
                        the SQL that fetches the list, a few searches a line, or a note that this is switched off
  research.py suggest --date D --repos BOT,IMPROVE --work W
                        reads W/research/suggestions.json and, for topics already on a list, used.json. Prints what's wrong
                        (exit 1), or writes the suggestions into log/D.md and prints the numbered list for the report
  research.py add     --date D --repos BOT,IMPROVE
                        puts the topics of the list in log/D.md into the bot's topics.json, marked with today's date: from
                        then on they're the next ones it makes, the newest first
  research.py drop    --date D --repos BOT,IMPROVE --pick 1,3
                        takes those out again. A new topic leaves the list, an older one goes back to its usual place, and
                        neither is suggested again
  research.py stop    --date D --repos BOT,IMPROVE --why "…"      switches it off, until
  research.py start   --date D --repos BOT,IMPROVE

suggestions.json: [{"like": [<one to three rows of the list, as they came>],
                    "theirs": "<how those videos tell it, in our own words, so that ours tells it differently>",
                    "topic": {<a new topic>} | "<slug of one already on the list>",
                    "not_the_same_as": [<slugs that look alike and were compared>]}, …]
"""
import argparse, datetime as dt, glob, json, os, re, sys, unicodedata

from improve import CFG, IST, day, load, public_problems, repos

C = CFG["research"]
NEEDS = ("subject", "topic", "slug", "level", "ask", "claim", "visual", "prefer")      # what a new topic says; the rest is always the same
ONE_OF = {"subject": ("Chemistry", "Math", "Physics"), "level": ("both", "upper", "younger"), "visual": ("3d", "sim"), "prefer": ("app", "line")}
SIZE = {"topic": (8, 80), "ask": (12, 140), "claim": (10, 250), "theirs": (20, 200)}
MARK, OFF, ON, ADDED, OUT = "Topic research: ", "Topic research: off. ", "Topic research: on.", "Topics added: ", "Taken out: "


def fail(*problems):
    print("NOT READY"); [print("  - " + p) for p in problems]; sys.exit(1)


# ── the bot's topic list and the log ────────────────────────────────────────────────────────────────────────────────
def list_path(R): return os.path.join(R["outreach"], CFG["repos"]["outreach"]["topics"])
def log_path(R, date): return os.path.join(R["improve"], "log", f"{date}.md")
def read(p): return open(p, encoding="utf-8").read()
def write(p, text): open(p, "w", encoding="utf-8").write(text)
def topic_list(R): return json.loads(read(list_path(R)))["topics"]


def logged(R):
    """(date, line) for every line of every log, oldest first"""
    return [(os.path.basename(f)[:-3], l) for f in sorted(glob.glob(os.path.join(R["improve"], "log", "*.md"))) for l in read(f).splitlines()]


def need_log(R, date):
    if not os.path.exists(log_path(R, date)): fail(f"there is no log/{date}.md: --date is the day of the weekly run, and only a run writes a log")


def suggestion(line):
    """a line of a list in the log: its suggestion, or None"""
    m = re.fullmatch(r"\d+\. (\{.*\})", line); return json.loads(m[1]) if m else None


def off_since(R):
    """(date, why) if it's switched off"""
    d, l = ([x for x in logged(R) if x[1].startswith(MARK)] or [("", "")])[-1]
    return (d, l[len(OFF):].strip().rstrip(".")) if l.startswith(OFF) else None


def newest_list(R, date):
    """the last list of suggestions in that day's log and whether it was added; None and False without a list"""
    S, added = None, False
    for l in read(log_path(R, date)).splitlines():
        if l.startswith(MARK) and not l.startswith(OFF) and l != ON: S, added = [], False
        elif s := suggestion(l): S.append(s)
        elif l.startswith(ADDED): added = True
    return S, added


def slug_of(s): return s["topic"] if isinstance(s["topic"], str) else s["topic"]["slug"]


def taken_out(R, T):
    """{slug: (date, topic)}: what Armaan had taken out again"""
    known, out = {t["slug"]: t for t in T}, {}
    for d, l in logged(R):
        s = suggestion(l)
        if s and isinstance(s["topic"], dict): known.setdefault(s["topic"]["slug"], s["topic"])
        if l.startswith(OUT): out |= {x: (d, known.get(x) or {"slug": x, "topic": x}) for x in re.split(r",\s*", l[len(OUT):].strip())}
    return out


# ── look, stop, start ────────────────────────────────────────────────────────────────────────────────────────────────
def cmd_look(a):
    off = off_since(repos(a.repos))
    if off: print(f"Switched off since {off[0]} ({off[1]}). Skip this stage; the report says so in one line."); return
    for i in range(0, len(C["searches"]), C["per_call"]):       # all at once is about 50 KB, more than one tool result shows
        print(f"select public.youtube_popular(array[{', '.join(repr(q) for q in C['searches'][i:i + C['per_call']])}], {C['days']}, {C['per_search']});")


def cmd_switch(a):
    R = repos(a.repos); need_log(R, a.date)
    line = ON if a.cmd == "start" else OFF + re.sub(r"\s+", " ", a.why).strip().rstrip(".") + "."
    if p := public_problems(line): fail(*p)
    write(log_path(R, a.date), read(log_path(R, a.date)).rstrip("\n") + "\n" + line + "\n")
    print(line)


# ── a suggestion ─────────────────────────────────────────────────────────────────────────────────────────────────────
QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "„": '"', "–": "-", "—": "-"})
def plain(s): return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(s)).translate(QUOTES).casefold()).strip()
def flat(s): return " ".join(re.findall(r"\w+", plain(re.sub(r"#\S+", " ", str(s)))))      # the words alone: no hashtags, emoji or punctuation


def are_rows(like):
    """one to three rows of the list, as they came: id, views, length, channel, title(, start of the description)"""
    return isinstance(like, list) and 1 <= len(like) <= 3 and all(
        isinstance(x, list) and len(x) >= 5 and re.fullmatch(r"[A-Za-z0-9_-]{11}", str(x[0])) and (x[1] is None or type(x[1]) is int)
        and all(isinstance(v, str) and v.strip() for v in x[2:5]) for x in like)


def borrowed(like, topic, texts):
    """what may not go into our public files: another channel's name, its title, a figure"""
    all_of_it, bad = f" {flat(' / '.join(texts))} ", []
    for _, _, _, channel, title, *_ in like:
        if flat(channel) and f" {flat(channel)} " in all_of_it: bad.append(f"names the channel “{channel}”: say it in our own words")
        if flat(title) and (flat(title) == flat(topic) or len(flat(title).split()) > 2 and f" {flat(title)} " in all_of_it): bad.append(f"that's their title (“{title}”): write our own")
    if re.search(r"(?i)\d\s*(k|m|thousand|million)?\s*(views|likes|subscribers)\b", " ".join(texts)): bad.append("a YouTube figure: leave it out")
    return bad


STOP = set("a an the and or but of to in on at for with from by is are was be it its this that these those you your i we our so than as into "
           "up out about how what why when it's vs not no does do doesn't don't can can't has have one two every same any all only just which "
           "where who then them they their there more most much many very if else off over under between without within each other another "
           "still never always really exactly".split())


def words(t):
    s = plain(f"{t['topic']} {t['slug']}")
    return {re.sub(r"ies$", "y", w) if w.endswith("ies") else re.sub(r"(?<=[a-z]{3})s$", "", w) for w in re.findall(r"[a-z0-9']+", s) if w not in STOP and len(w) > 2}


def look_alikes(t, others):
    """Topics that share at least two of their main words, and two in five of the shorter one's. A net for the obvious ones:
    on the bot's own list it finds about half of the topics known to be the same (2026-12-24), so the run reads the whole list."""
    A = words(t)
    return [o for o in others if o["slug"] != t["slug"] and len(A & words(o)) >= max(2, 0.4 * min(len(A), len(words(o))))]


def names(slug, T):
    """every name the same lesson goes by: a topic lists the others under "twins", those of the retired learning bot included"""
    return {slug} | {x for t in T if t["slug"] == slug for x in t.get("twins") or []} | {t["slug"] for t in T if slug in (t.get("twins") or [])}


def listed(slug, T): return [f"{slug} is already in the bot's list"] if slug in {x for t in T for x in (t["slug"], *(t.get("twins") or []))} else []


def new_topic_problems(t, T, earlier, gone, compared):
    bad, extra = [], set(t) - set(NEEDS)
    if extra: bad.append(f"fields it doesn't take: {', '.join(sorted(extra))}")
    missing = [k for k in NEEDS if not t.get(k)]
    if missing: return bad + [f"missing: {', '.join(missing)}"]
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(t["slug"])) or len(t["slug"]) > 50: return bad + [f"slug: lower-case words and hyphens, 50 characters at most: {t['slug']}"]
    bad += [f"{k} {t[k]!r}: one of {', '.join(ok)}" for k, ok in ONE_OF.items() if t[k] not in ok]
    bad += [f"{k}: {lo} to {hi} characters, not {len(str(t[k]))}" for k, (lo, hi) in SIZE.items() if k in NEEDS and not lo <= len(str(t[k])) <= hi]
    if not str(t["ask"]).strip().endswith("?"): bad.append(f"ask: the question behind it, with a question mark: {t['ask']}")
    bad += listed(t["slug"], T)
    for o in look_alikes(t, T + earlier):
        if o["slug"] not in compared:
            bad.append(f"looks like {o['slug']} (\"{o['topic']}\"): if that's the same lesson, use it instead; if not, name it in not_the_same_as")
    for o in look_alikes(t, [x for _, x in gone.values()]):
        if o["slug"] not in compared:
            bad.append(f"looks like {o['slug']} (\"{o['topic']}\"), taken out on {gone[o['slug']][0]}: if that's the same lesson, leave it out; if not, name it in not_the_same_as")
    return bad


USED_SQL = """select s.topic, u.bot, u.used_as, max(u.day) as last_used, coalesce(bool_or(u.posted), false) as posted
from unnest(array[%s]) as s(topic)
left join (
  select 'teaching' as bot, topic_slug as topic, 'reel' as used_as, run_date as day, status = 'approved' as posted from public.teaching_posts
  union all select 'outreach', topic, 'reel', run_date, status = 'approved' from public.outreach_reels
  union all select 'outreach', topic, 'carousel', (created_at at time zone 'Asia/Kolkata')::date, status in ('approved', 'posted') from public.outreach_drafts
) u on u.topic = s.topic
group by 1, 2, 3 order by 1, 2, 3;"""


def old_topic_problems(slug, T, used, date):
    """a topic already on the list may only move up if it hasn't been covered under any name: posted as a reel once is covered"""
    t = next((x for x in T if x["slug"] == slug), None)
    if not t: return [f"{slug} is not in the bot's list"]
    if not t.get("reel"): return [f"{slug} is not a reel topic"]
    if t.get("visual") == "2d": return [f"{slug} has only ever been drawn flat, and waits"]
    if t.get("research"): return [f"{slug} was already added, on {t['research']}"]
    bad = []
    for r in used:
        if r["topic"] not in names(slug, T) or not r.get("last_used"): continue
        what = f"{r['topic']}: {'posted' if r['posted'] else 'made'} as a {r['used_as']} on {r['last_used']}"
        if r["posted"] and r["used_as"] == "reel" or day(date) - day(r["last_used"]) < dt.timedelta(days=C["reused_after_days"]): bad.append(f"already covered ({what})")
    return bad


# ── suggest ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def count(n):
    """a view count the way YouTube shows it: 4.2M, 889K"""
    if n is None: return "views hidden"
    for size, unit in ((10 ** 6, "M"), (10 ** 3, "K")):
        if n >= size: tenths = n * 10 // size; return f"{tenths // 10 if tenths >= 100 or tenths % 10 == 0 else tenths / 10}{unit} views"
    return f"{n} views"


def md(s): return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", s.strip())      # other people's words, shown as they are


def cmd_suggest(a):
    R = repos(a.repos); need_log(R, a.date); T = topic_list(R)
    if off := off_since(R): fail(f"this has been off since {off[0]} ({off[1]}); research.py start switches it on")
    at = lambda name: os.path.join(a.work, "research", name)
    if not os.path.exists(at("suggestions.json")): fail(f"there is no {at('suggestions.json')}")
    S, used, gone = load(at("suggestions.json")), load(at("used.json")), taken_out(R, T)
    if not (isinstance(S, list) and all(isinstance(s, dict) for s in S)): fail("suggestions.json: a list of suggestions, its shape is at the top of research.py")
    bad, earlier, shown = [f"{len(S)} suggestions: {C['at_most']} at most"] if len(S) > C["at_most"] else [], [], []
    ask = sorted({n for s in S if isinstance(s.get("topic"), str) and any(x["slug"] == s["topic"] for x in T) for n in names(s["topic"], T)} - {r["topic"] for r in used})
    for i, s in enumerate(S, 1):
        t, like, theirs = s.get("topic"), s.get("like"), str(s.get("theirs") or ""); old = isinstance(t, str)
        p, (lo, hi), new = [], SIZE["theirs"], t if isinstance(t, dict) else {}
        if not are_rows(like): p.append("like: one to three videos, each row as youtube_popular returned it (id, views, length, channel, title)")
        else:
            if max(x[1] or 0 for x in like) < C["min_views"]: p.append(f"like: none of these has {C['min_views']:,} views")
            p += borrowed(like, new.get("topic", ""), [theirs] + [str(new[k]) for k in ("slug", "topic", "claim") if new.get(k)])
        if not lo <= len(theirs) <= hi: p.append(f"theirs: how those videos tell it, in {lo} to {hi} characters, not {len(theirs)}")
        if old: slug = t; p += old_topic_problems(t, T, used, a.date); t = next((x for x in T if x["slug"] == slug), {"slug": slug, "topic": slug})
        else: t, slug = new, new.get("slug"); p += new_topic_problems(t, T, earlier, gone, s.get("not_the_same_as") or [])
        if slug in gone: p.append(f"{slug} was taken out on {gone[slug][0]}")
        if slug in {x["slug"] for x in earlier}: p.append(f"{slug} is suggested twice")
        if t.get("slug") and t.get("topic"): earlier.append(t)
        bad += [f"{i}. {x}" for x in p]; shown.append((t, old, like))
    if ask:
        print(f"Have these been used? Run this, save its rows as {at('used.json')}, then run suggest again:\n")
        print(USED_SQL % ", ".join(f"'{re.sub('[^a-z0-9-]', '', n)}'" for n in ask) + "\n"); bad.append("used.json doesn't cover every topic yet")
    if bad: fail(*bad)
    head = f"{len(S)} suggestion{'s' * (len(S) != 1)}" if S else "nothing to suggest"
    lines = [f"{MARK}{head}, from YouTube's most viewed short videos of the last {C['days']} days."]
    lines += [f"{i}. " + json.dumps({"topic": s["topic"], "theirs": s["theirs"].strip()}, ensure_ascii=False) for i, s in enumerate(S, 1)]
    text = read(log_path(R, a.date)); start = text.rfind("\n" + MARK)
    if start >= 0 and "\n" + ADDED not in text[start:]: text = text[:start]                 # that one wasn't added yet: this replaces it
    write(log_path(R, a.date), text.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    if not S: print("Nothing to suggest this week. The report says so in one line."); return
    print(f"**Topics from popular videos** (YouTube, most viewed of the last {C['days']} days)\n")
    for i, (t, old, like) in enumerate(shown, 1):
        print(f"{i}. **{md(t['topic'])}** ({t['subject']}, {'already on the list' if old else 'new'})\n   Like "
              + "; ".join(f"[{md(x[4])}](https://www.youtube.com/watch?v={x[0]}) by {md(x[3])}, {count(x[1])}" for x in like) + ".")


# ── add, drop ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def with_marks(s, T, today):
    """the topic as it goes into the list: marked with the day, and saying how others tell it already"""
    t, theirs = s["topic"], "popular Shorts already tell it this way: " + s["theirs"].rstrip(". ")
    if isinstance(t, str): t = next(x for x in T if x["slug"] == t)
    else: t = {**{k: t[k] for k in NEEDS}, "reel": True, "reel_only": True}               # a picture teaches it, and image posts have none
    return t | {"seen": f"{t['seen']}; {theirs}" if t.get("seen") else theirs, "research": today}


def save(a, R, T, topics, gone, line):
    """the list and a line for the log; the list is worked out and read back before anything is written"""
    doc = json.loads(read(list_path(R))); by = {t["slug"]: t for t in topics}
    doc["topics"] = [by.pop(t["slug"], t) for t in doc["topics"] if t["slug"] not in gone] + list(by.values()); text = json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    want = {t["slug"]: t for t in T + topics if t["slug"] not in gone}
    assert json.loads(text)["topics"] == list(want.values()), "the new topics.json doesn't read back"
    write(list_path(R), text); write(log_path(R, a.date), read(log_path(R, a.date)).rstrip("\n") + "\n" + line + "\n")


def cmd_add(a):
    R = repos(a.repos); need_log(R, a.date); T, (S, added) = topic_list(R), newest_list(R, a.date)
    if S is None: fail(f"there is no list of suggestions in log/{a.date}.md")
    if added: fail(f"the list in log/{a.date}.md was added already")
    if not S: print("nothing to add"); return
    bad = [f"{i}. {p}" for i, s in enumerate(S, 1) for p in (old_topic_problems(s["topic"], T, [], a.date) if isinstance(s["topic"], str) else listed(slug_of(s), T))]
    if bad: fail(*bad)
    today = a.today or dt.datetime.now(IST).date().isoformat()
    save(a, R, T, [with_marks(s, T, today) for s in S], set(), ADDED + ", ".join(slug_of(s) for s in S) + ".")
    for s in S: print(f"{slug_of(s)} {'moved to the front' if isinstance(s['topic'], str) else 'added'}")


def cmd_drop(a):
    R = repos(a.repos); need_log(R, a.date); T, (S, _) = topic_list(R), newest_list(R, a.date)
    if S is None: fail(f"there is no list of suggestions in log/{a.date}.md")
    numbers = [x.strip() for x in a.pick.split(",")]
    if any(not x.isdecimal() or not 1 <= int(x) <= len(S) for x in numbers): fail(f"--pick {a.pick!r}: numbers from 1 to {len(S)}")
    out = [S[i - 1] for i in sorted({int(x) for x in numbers})]; now = {t["slug"]: t for t in T if t.get("research")}
    bad = [f"{S.index(s) + 1}. {slug_of(s)} isn't one of the next topics in the bot's list" for s in out if slug_of(s) not in now]
    if bad: fail(*bad)
    back = [{k: v for k, v in now[s["topic"]].items() if k != "research"} for s in out if isinstance(s["topic"], str)]
    save(a, R, T, back, {slug_of(s) for s in out if isinstance(s["topic"], dict)}, OUT + ", ".join(slug_of(s) for s in out))
    for s in out: print(f"{slug_of(s)} {'back in its usual place' if isinstance(s['topic'], str) else 'taken out'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("look", "suggest", "add", "drop", "stop", "start"):
        s = sub.add_parser(name); s.add_argument("--date", required=True); s.add_argument("--repos", required=True)
        if name == "suggest": s.add_argument("--work", required=True)
        if name == "add": s.add_argument("--today", help="default: today in IST")
        if name == "drop": s.add_argument("--pick", required=True, help="numbers from the list, such as 1,3")
        if name == "stop": s.add_argument("--why", required=True)
    a = ap.parse_args()
    {"look": cmd_look, "suggest": cmd_suggest, "add": cmd_add, "drop": cmd_drop, "stop": cmd_switch, "start": cmd_switch}[a.cmd](a)


if __name__ == "__main__":
    main()
