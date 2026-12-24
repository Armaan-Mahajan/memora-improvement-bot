#!/usr/bin/env python3
"""The weekly look at popular videos (RUNBOOK.md stage 10): topics doing well on other channels, for our bots to cover in
their own way.

YouTube's search lists last month's most viewed short videos (supabase/youtube_popular.sql). The run reads that list, picks
up to five topics that suit one of our bots and writes them down as suggestions; this script holds them to the rules. Only
the topic is borrowed, in our own words: no title, channel name or figure of theirs goes into a repository, and nothing is
worked out from their numbers (YouTube's API rules; README "The weekly look at popular videos").

  research.py look    --date D --repos OUT,TEACH,IMPROVE
                        the SQL that fetches the list, a few searches a line, or a note that this is switched off
  research.py suggest --date D --repos OUT,TEACH,IMPROVE --work W
                        reads W/research/suggestions.json and, for topics already on a list, used.json. Prints what's wrong
                        (exit 1), or writes the suggestions into log/D.md and prints the numbered list for the report
  research.py add     --date D --repos OUT,TEACH,IMPROVE --pick 1,3 | all | none
                        writes those topics from the list in log/D.md, and no others, into the bots' topics.json, and what
                        came of the list into the log. Both bots use such a topic first, at most one a day
  research.py stop    --date D --repos OUT,TEACH,IMPROVE --why "…"      switches it off, until
  research.py start   --date D --repos OUT,TEACH,IMPROVE

suggestions.json: [{"bot": "teaching" | "outreach",
                    "like": [<one to three rows of the list, as they came>],
                    "theirs": "<how those videos tell it, in our own words, so that ours tells it differently>",
                    "topic": {<a new topic>} | "<slug of one already on that bot's list>",
                    "not_the_same_as": [<slugs that look alike and were compared>]}, …]
"""
import argparse, datetime as dt, glob, json, os, re, sys, unicodedata

from improve import CFG, IST, day, load, repos

C = CFG["research"]
NAME = {"teaching": "learning bot", "outreach": "outreach bot"}
NEEDS = {"teaching": ("slug", "subject", "tier", "level", "visual", "formats", "topic", "claim"),
         "outreach": ("subject", "topic", "slug", "level", "notes")}      # the rest of an outreach topic is always the same
ONE_OF = {"teaching": ("subject", "tier", "level", "visual"), "outreach": ("subject", "level")}      # as used in the bot's own list
SIZE = {"topic": (8, 80), "claim": (10, 250), "notes": (60, 400), "theirs": (20, 200)}
MARK, OFF, ON, ADDED, PASSED = "Topic research: ", "Topic research: off. ", "Topic research: on.", "Topics added: ", "Passed over: "


def fail(*problems):
    print("NOT READY"); [print("  - " + p) for p in problems]; sys.exit(1)


# ── the bots' topic lists and the log ────────────────────────────────────────────────────────────────────────────────
def list_path(R, bot): return os.path.join(R[bot], CFG["repos"][bot]["topics"])
def log_path(R, date): return os.path.join(R["improve"], "log", f"{date}.md")
def read(p): return open(p, encoding="utf-8").read()
def write(p, text): open(p, "w", encoding="utf-8").write(text)
def topic_lists(R): return {b: json.loads(read(list_path(R, b)))["topics"] for b in NAME}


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
    """the suggestions in that day's log; the last list, if there are several"""
    out = []
    for l in read(log_path(R, date)).splitlines():
        if l.startswith(MARK) and not l.startswith(OFF) and l != ON: out = []
        elif s := suggestion(l): out.append(s)
    return out


def passed_over(R, T):
    """{slug: (date, topic)}: suggestions turned down and not added since"""
    known, out = {t["slug"]: t for b in T for t in T[b]}, {}
    marked = {t["slug"] for b in T for t in T[b] if t.get("research")}
    for d, l in logged(R):
        s = suggestion(l)
        if s and isinstance(s["topic"], dict): known.setdefault(s["topic"]["slug"], s["topic"])
        if l.startswith(PASSED): out |= {x: (d, known.get(x) or {"slug": x, "topic": x}) for x in re.split(r",\s*", l[len(PASSED):].strip())}
    return {k: v for k, v in out.items() if k not in marked}


# ── look, stop, start ────────────────────────────────────────────────────────────────────────────────────────────────
def cmd_look(a):
    off = off_since(repos(a.repos))
    if off: print(f"Switched off since {off[0]} ({off[1]}). Skip this stage; the report says so in one line."); return
    for i in range(0, len(C["searches"]), C["per_call"]):       # all at once is about 50 KB, more than one tool result shows
        print(f"select public.youtube_popular(array[{', '.join(repr(q) for q in C['searches'][i:i + C['per_call']])}], {C['days']}, {C['per_search']});")


def cmd_switch(a):
    R = repos(a.repos); need_log(R, a.date)
    line = ON if a.cmd == "start" else OFF + re.sub(r"\s+", " ", a.why).strip().rstrip(".") + "."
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
    on the bots' own lists it finds about half of the topics known to be the same (2026-12-24), so the run reads both lists."""
    A = words(t)
    return [o for o in others if o["slug"] != t["slug"] and len(A & words(o)) >= max(2, 0.4 * min(len(A), len(words(o))))]


def names(slug, bot, T):
    """the topic's name in either bot's list: an outreach topic lists the learning bot's versions of it under "teaching" """
    if bot == "outreach": return {slug} | {x for o in T["outreach"] if o["slug"] == slug for x in o.get("teaching") or []}
    return {slug} | {o["slug"] for o in T["outreach"] if slug in (o.get("teaching") or [])}


def taken(slug, T): return [f"{slug} is already in the {NAME[b]}'s list" for b in T if slug in {x["slug"] for x in T[b]}]


def new_topic_problems(t, bot, T, earlier, over, compared):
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
    bad += taken(t["slug"], T)
    for o in look_alikes(t, T["teaching"] + T["outreach"] + earlier):
        if o["slug"] not in compared:
            bad.append(f"looks like {o['slug']} (\"{o['topic']}\"): if that's the same lesson, use it instead; if not, name it in not_the_same_as")
    for o in look_alikes(t, [x for _, x in over.values()]):
        if o["slug"] not in compared:
            bad.append(f"looks like {o['slug']} (\"{o['topic']}\"), passed over on {over[o['slug']][0]}: if that's the same lesson, leave it out; if not, name it in not_the_same_as")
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


# ── suggest ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def count(n):
    """a view count the way YouTube shows it: 4.2M, 889K"""
    if n is None: return "views hidden"
    for size, unit in ((10 ** 6, "M"), (10 ** 3, "K")):
        if n >= size: tenths = n * 10 // size; return f"{tenths // 10 if tenths >= 100 or tenths % 10 == 0 else tenths / 10}{unit} views"
    return f"{n} views"


def md(s): return re.sub(r"([\\`*_\[\]<>|])", r"\\\1", s.strip())      # other people's words, shown as they are


def cmd_suggest(a):
    R = repos(a.repos); need_log(R, a.date); T = topic_lists(R)
    if off := off_since(R): fail(f"this has been off since {off[0]} ({off[1]}); research.py start switches it on")
    at = lambda name: os.path.join(a.work, "research", name)
    if not os.path.exists(at("suggestions.json")): fail(f"there is no {at('suggestions.json')}")
    S, used, over = load(at("suggestions.json")), load(at("used.json")), passed_over(R, T)
    if not (isinstance(S, list) and all(isinstance(s, dict) for s in S)): fail("suggestions.json: a list of suggestions, its shape is at the top of research.py")
    bad, earlier, shown = [f"{len(S)} suggestions: {C['at_most']} at most"] if len(S) > C["at_most"] else [], [], []
    ask = sorted({n for s in S if isinstance(s.get("topic"), str) and s.get("bot") in T for n in names(s["topic"], s["bot"], T)
                  if any(x["slug"] == s["topic"] for x in T[s["bot"]])} - {r["topic"] for r in used})
    for i, s in enumerate(S, 1):
        bot, t, like, theirs = s.get("bot"), s.get("topic"), s.get("like"), str(s.get("theirs") or ""); old = isinstance(t, str)
        if bot not in NAME: bad.append(f"{i}. which bot? {bot}"); continue
        p, (lo, hi), new = [], SIZE["theirs"], t if isinstance(t, dict) else {}
        if not are_rows(like): p.append("like: one to three videos, each row as youtube_popular returned it (id, views, length, channel, title)")
        else:
            if max(x[1] or 0 for x in like) < C["min_views"]: p.append(f"like: none of these has {C['min_views']:,} views")
            p += borrowed(like, new.get("topic", ""), [theirs] + [str(new[k]) for k in ("slug", "topic", "claim", "notes") if new.get(k)])
        if not lo <= len(theirs) <= hi: p.append(f"theirs: how those videos tell it, in {lo} to {hi} characters, not {len(theirs)}")
        if old: slug = t; p += old_topic_problems(t, bot, T, used, a.date); t = next((x for x in T[bot] if x["slug"] == slug), {"slug": slug, "topic": slug})
        else: t, slug = new, new.get("slug"); p += new_topic_problems(t, bot, T, earlier, over, s.get("not_the_same_as") or [])
        if slug in over: p.append(f"{slug} was passed over on {over[slug][0]}")
        if slug in {x["slug"] for x in earlier}: p.append(f"{slug} is suggested twice")
        if t.get("slug") and t.get("topic"): earlier.append(t)
        bad += [f"{i}. {x}" for x in p]; shown.append((bot, t, old, like))
    if ask:
        print(f"Have these been used? Run this, save its rows as {at('used.json')}, then run suggest again:\n")
        print(USED_SQL % ", ".join(f"'{re.sub('[^a-z0-9-]', '', n)}'" for n in ask) + "\n"); bad.append("used.json doesn't cover every topic yet")
    if bad: fail(*bad)
    head = f"{len(S)} suggestion{'s' * (len(S) != 1)}" if S else "nothing to suggest"
    lines = [f"{MARK}{head}, from YouTube's most viewed short videos of the last {C['days']} days."]
    lines += [f"{i}. " + json.dumps({"bot": s["bot"], "topic": s["topic"], "theirs": s["theirs"].strip()}, ensure_ascii=False) for i, s in enumerate(S, 1)]
    text = read(log_path(R, a.date)); start = text.rfind("\n" + MARK)
    if start >= 0 and "\n" + ADDED not in text[start:]: text = text[:start]                 # nobody has answered that one yet: this replaces it
    write(log_path(R, a.date), text.rstrip("\n") + "\n" + "\n".join(lines) + "\n")
    if not S: print("Nothing to suggest this week. The report says so in one line."); return
    print(f"**Topics from popular videos** (YouTube, most viewed of the last {C['days']} days)\n")
    for i, (bot, t, old, like) in enumerate(shown, 1):
        print(f"{i}. **{md(t['topic'])}** ({NAME[bot]}, {t['subject']}, {'already on its list' if old else 'new'})\n   Like "
              + "; ".join(f"[{md(x[4])}](https://www.youtube.com/watch?v={x[0]}) by {md(x[3])}, {count(x[1])}" for x in like) + ".")
    print("\nReply with the numbers to add, such as \"1, 3\", or \"all\" or \"none\".")


# ── add ──────────────────────────────────────────────────────────────────────────────────────────────────────────────
def with_marks(s, T, today):
    """the topic as it goes into its bot's list: marked with the day, and saying how others tell it already"""
    bot, t, theirs = s["bot"], s["topic"], "popular Shorts already tell it as: " + s["theirs"].rstrip(". "); old = isinstance(t, str)
    if old: t = next(x for x in T[bot] if x["slug"] == t)
    if bot == "teaching": return t | {"seen": f"{t['seen']}; {theirs}" if t.get("seen") else theirs, "research": today}
    if not old:
        t = {"subject": t["subject"], "topic": t["topic"], "slug": t["slug"], "archetype": "micro-lesson", "level": t["level"], "safe_for": "all",
             "notes": t["notes"], "reel": True, "reel_only": True}                       # a diagram teaches it, and carousels have none
    return t | {"notes": f"{(t.get('notes') or '').rstrip()} {theirs[0].upper()}{theirs[1:]}. Take a different angle.".strip(), "research": today}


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
    R = repos(a.repos); need_log(R, a.date); T, S = topic_lists(R), newest_list(R, a.date)
    if not S: fail(f"there is no list of suggestions in log/{a.date}.md")
    slug = lambda s: s["topic"] if isinstance(s["topic"], str) else s["topic"]["slug"]
    added = lambda s: any(t["slug"] == slug(s) and t.get("research") for t in T[s["bot"]])
    pick = a.pick.strip().lower()
    if pick in ("all", "none"): chosen = [s for s in S if pick == "all" and not added(s)]
    else:
        numbers = [x.strip() for x in pick.split(",")]
        if any(not x.isdigit() or not 1 <= int(x) <= len(S) for x in numbers): fail(f"--pick {a.pick!r}: numbers from 1 to {len(S)}, all or none")
        chosen = [S[i - 1] for i in sorted({int(x) for x in numbers})]
    bad = [f"{S.index(s) + 1}. {p}" for s in chosen for p in (old_topic_problems(slug(s), s["bot"], T, [], a.date) if isinstance(s["topic"], str) else taken(slug(s), T))]
    if bad: fail(*bad)
    today = a.today or dt.datetime.now(IST).date().isoformat(); texts = {}
    for bot in NAME:
        topics = [with_marks(s, T, today) for s in chosen if s["bot"] == bot]
        if not topics: continue
        texts[bot] = new_list(read(list_path(R, bot)), bot, topics)
        was, now = [t["slug"] for t in T[bot]], {t["slug"]: t for t in json.loads(texts[bot])["topics"]}      # read it back before writing
        assert list(now) == was + [t["slug"] for t in topics if t["slug"] not in was] and all(now[t["slug"]] == t for t in topics), f"{bot}: the new topics.json doesn't read back"
    passed = [slug(s) for s in S if s not in chosen and not added(s)]
    log = [ADDED + (", ".join(f"{slug(s)} ({NAME[s['bot']]})" for s in chosen) or "none") + "."] + ([PASSED + ", ".join(passed)] if passed else [])
    for bot, text in texts.items(): write(list_path(R, bot), text)                       # everything is worked out before anything is written
    write(log_path(R, a.date), read(log_path(R, a.date)).rstrip("\n") + "\n" + "\n".join(log) + "\n")
    print("\n".join([f"{NAME[s['bot']]}: {slug(s)} {'moved to the front' if isinstance(s['topic'], str) else 'added'}" for s in chosen] or ["nothing added"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("look", "suggest", "add", "stop", "start"):
        s = sub.add_parser(name); s.add_argument("--date", required=True); s.add_argument("--repos", required=True)
        if name == "suggest": s.add_argument("--work", required=True)
        if name == "add": s.add_argument("--pick", required=True); s.add_argument("--today", help="default: today in IST")
        if name == "stop": s.add_argument("--why", required=True)
    a = ap.parse_args()
    {"look": cmd_look, "suggest": cmd_suggest, "add": cmd_add, "stop": cmd_switch, "start": cmd_switch}[a.cmd](a)


if __name__ == "__main__":
    main()
