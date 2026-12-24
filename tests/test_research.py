"""The weekly topic search (research.py) on made-up search results: python3 -m pytest -q tests/  (no network, no Supabase)."""
import datetime as dt, json, os, re, shutil, subprocess, sys

import pytest

from test_improve import ROOT, analyze, git, places, repos, run, video_stats, world, world_once  # noqa: F401 (the last two are fixtures)

RESEARCH = os.path.join(ROOT, "research.py")
D = "2026-12-27"                                      # a Sunday
COMMIT = ("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q")

TEACHING = """{
 "_meta": {
  "description": "one topic to a line, as in the real file"
 },
 "topics": [
  {"slug": "hilbert-hotel", "subject": "Math", "tier": "hook", "level": "both", "visual": "2d", "formats": ["reel"], "topic": "A full hotel with room for one more", "claim": "n → n + 1 frees room 1", "famous": true},
  {"slug": "terminal-velocity", "subject": "Physics", "tier": "curriculum", "level": "both", "visual": "sim", "formats": ["reel", "carousel"], "topic": "Why a skydiver stops speeding up", "claim": "drag grows until it equals mg", "seen": "Somebody 'Falling'"},
  {"slug": "bigger-infinity", "subject": "Math", "tier": "hook", "level": "upper", "visual": "2d", "formats": ["reel"], "topic": "Some infinities are bigger than others", "claim": "no list holds every decimal"},
  {"slug": "endless-2", "subject": "Math", "tier": "hook", "level": "both", "visual": "2d", "formats": ["reel"], "topic": "A line that never ends", "claim": "c", "series": {"id": "endless", "name": "Endless", "part": 2, "of": 3}}
 ]
}
"""
OUTREACH = {"_meta": {"description": "x"}, "topics": [
    {"subject": "Chemistry", "topic": "Why salt melts ice", "slug": "salt-melts-ice", "archetype": "micro-lesson", "level": "younger", "safe_for": "all", "notes": "Salt water freezes lower.", "reel": True},
    {"subject": "Physics", "topic": "Why a dropped feather floats down", "slug": "feather-fall", "archetype": "micro-lesson", "level": "younger", "safe_for": "all", "notes": "Drag.", "reel": True, "teaching": ["terminal-velocity"]},
    {"subject": "History", "topic": "Causes and triggers", "slug": "causes-vs-triggers", "archetype": "micro-lesson", "level": "upper", "safe_for": "all", "notes": "n"}]}

# (theme, how many took off, on how many channels, how many of the others)
FOUND = {"teaching": [("infinity", 6, 5, 2), ("geometry", 4, 2, 1), ("primes", 5, 4, 8), ("other", 5, 5, 19)],
         "outreach": [("acids", 4, 4, 1), ("falling", 3, 3, 0), ("other", 9, 9, 19)]}
NEW_T = {"slug": "decimals-outnumber-integers", "subject": "Math", "tier": "hook", "level": "upper", "visual": "2d", "formats": ["reel"],
         "topic": "You can't write down every decimal", "claim": "change the nth digit of the nth decimal: the result is missing from the list"}
NEW_O = {"slug": "lemon-battery", "subject": "Chemistry", "topic": "Why a lemon can power a clock", "level": "younger",
         "notes": "Zinc gives up electrons more readily than copper; the acid carries the charge between them, not the energy."}


def research(*args, ok=True):
    r = subprocess.run([sys.executable, RESEARCH, *args], capture_output=True, text=True)
    if ok: assert r.returncode == 0, r.stdout + r.stderr
    return r


def listed(theme, n, channels, kind): return [[f"{theme} {kind} {i} “wow”…", f"{theme} channel {i % channels}", theme] for i in range(n)]
TAGGED = "infinity hit 5 #math #shorts"                                   # one title with hashtags, as most Shorts have


def found(bot):
    return {"search": {"teaching": "math explained visually", "outreach": "chemistry explained"}[bot],
            "took_off": [[TAGGED if x[0].startswith("infinity hit 5") else x[0], *x[1:]] for t, n, c, _ in FOUND[bot] for x in listed(t, n, c, "hit")],
            "others": [x for t, _, _, n in FOUND[bot] for x in listed(t, n, 40, "plain")]}


def page(shorts):          # as copied off a page: straight quotes, other spacing and capitals, numbers in between
    return "Filters\nShorts\n" + "\n".join(f"0:34\n{t.upper().replace('“', chr(34)).replace('”', chr(34))}\n  {c}\n12K views  •  3 weeks ago" for t, c, _ in shorts)


GOOD = [{"bot": "teaching", "theme": "infinity", "like": ["infinity hit 0 “wow”…", "infinity hit 1 “wow”…"], "topic": NEW_T, "not_the_same_as": []},
        {"bot": "outreach", "theme": "acids", "like": ["acids hit 2 “wow”…"], "topic": NEW_O},
        {"bot": "teaching", "theme": "infinity", "like": ["infinity hit 3 “wow”…"], "topic": "bigger-infinity"}]
UNUSED = [{"topic": "bigger-infinity", "bot": None, "used_as": None, "last_used": None, "posted": False}]


class Week:
    """a finished weekly run with both searches pasted, compared and turned into three suggestions"""
    def __init__(self, R, W): self.R, self.W, self.dir = R, W, os.path.join(W, "research")

    def set_up(self):
        R = self.R; os.makedirs(self.dir)
        open(os.path.join(R["teaching"], "topics.json"), "w", encoding="utf-8").write(TEACHING)
        open(os.path.join(R["outreach"], "topics.json"), "w", encoding="utf-8").write(json.dumps(OUTREACH, indent=2, ensure_ascii=False) + "\n")
        open(os.path.join(R["improve"], "log", f"{D}.md"), "w").write(f"# {D} — run 2, phase settle\nWaiting on: nothing.\n")
        for r in R.values(): git(r, "add", "-A"); git(r, *COMMIT, "-m", "topics")
        for bot in FOUND: self.paste(bot, found(bot))
        self.suggest(GOOD); self.used(UNUSED)

    def write(self, name, x): open(os.path.join(self.dir, name), "w", encoding="utf-8").write(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False))
    def paste(self, bot, f): self.write(f"{bot}-took-off.txt", page(f["took_off"])); self.write(f"{bot}-all.txt", page(f["others"] + f["took_off"][:3])); self.write(f"{bot}.json", f)
    def suggest(self, s): self.write("suggestions.json", s)
    def used(self, rows): self.write("used.json", rows)
    def check(self, ok=True): return research("check", "--date", D, "--repos", repos(self.R), "--work", self.W, ok=ok)
    def add(self, pick, ok=True, today="2026-12-28"): return research("add", "--date", D, "--repos", repos(self.R), "--work", self.W, "--pick", pick, "--today", today, ok=ok)
    def ask(self, date=D): return research("ask", "--date", date, "--repos", repos(self.R), "--work", self.W).stdout
    def topics(self, bot): return json.load(open(os.path.join(self.R[bot], "topics.json"), encoding="utf-8"))["topics"]
    def text(self, bot): return open(os.path.join(self.R[bot], "topics.json"), encoding="utf-8").read()
    def log(self, date=D): return open(os.path.join(self.R["improve"], "log", f"{date}.md"), encoding="utf-8").read()
    def changed(self): return {k: subprocess.run(["git", "-C", r, "status", "--short"], capture_output=True, text=True).stdout.split() for k, r in self.R.items()}


@pytest.fixture(scope="session")
def week_once(world_once, tmp_path_factory):
    root = tmp_path_factory.mktemp("week") / "w"; shutil.copytree(world_once, root); Week(*places(root)).set_up(); return root


@pytest.fixture
def week(week_once, tmp_path): shutil.copytree(week_once, tmp_path / "w"); return Week(*places(tmp_path / "w"))


def nothing_changed(week): return week.changed() == {"outreach": [], "teaching": [], "improve": []}


# ── asking ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def searches(text): return re.findall(r"\*\*([a-z ]+)\*\*", text)


def test_the_report_ends_with_one_search_per_bot(week):
    text = week.ask()
    assert len(searches(text)) == 2 and all(w in text for w in ("Insights", "Research", "Shorts", "last 3 months", "100,000", "5x"))
    assert "learning bot" in text and "outreach bot" in text and "skip" in text


def test_it_starts_with_the_two_main_searches(week):
    assert searches(week.ask("2026-12-27")) == ["math explained visually", "chemistry explained"]


def test_a_new_search_every_week_the_same_one_until_the_next_run(week):
    days = [(dt.date(2026, 12, 27) + dt.timedelta(days=i)).isoformat() for i in range(35)]
    asked = [tuple(searches(week.ask(d))) for d in days]
    assert all(len(set(asked[i:i + 7])) == 1 for i in range(0, 35, 7))                   # Sunday to Saturday
    assert len(set(asked[:28])) == 4 and asked[28] == asked[0]                           # four weeks, then round again


# ── the evidence ─────────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_good_list_is_ready_to_send(week):
    out = week.check().stdout
    assert "1. You can't write down every decimal (learning bot, Math, new)" in out
    assert "6 of the 20 Shorts that took off, on 5 channels, and 2 of the 30 others" in out
    assert "2. Why a lemon can power a clock (outreach bot, Chemistry, new)" in out and "acids channel 2" in out
    assert "3. Some infinities are bigger than others (learning bot, Math, already on the list" in out
    assert nothing_changed(week)


def test_one_search_is_enough(week):
    for f in ("outreach.json", "outreach-took-off.txt", "outreach-all.txt"): os.remove(os.path.join(week.dir, f))
    week.suggest([GOOD[0]]); week.check()
    week.suggest(GOOD); assert "no search pasted for the outreach bot" in week.check(ok=False).stdout


@pytest.mark.parametrize("theme, why", [("geometry", "on 2 channels"), ("primes", "about as common among the others"), ("other", "not a subject"), ("knots", "no Short")])
def test_a_subject_has_to_stand_out(week, theme, why):
    week.suggest([GOOD[0] | {"theme": theme, "like": [f"{theme} hit 0 “wow”…"]}])
    r = week.check(ok=False); assert r.returncode == 1 and why in r.stdout


@pytest.mark.parametrize("change, why", [
    (lambda f: f["took_off"].append(["A Short nobody pasted", "infinity channel 0", "infinity"]), "not in the pasted text"),
    (lambda f: f["took_off"][0].__setitem__(1, "Made Up Channel"), "not in the pasted text"),
    (lambda f: f["took_off"].append(f["took_off"][0]), "twice"),
    (lambda f: f["others"].append(f["took_off"][0]), "twice"),
    (lambda f: f["took_off"][0].pop(), "title, channel and subject"),
    (lambda f: f.update(others=f["others"][:14]), "at least 15"),
    (lambda f: f.update(took_off=f["took_off"][:14]), "at least 15"),
])
def test_the_lists_must_match_what_was_pasted(week, change, why):
    f = found("teaching"); pasted = found("teaching"); change(f); week.paste("teaching", pasted); week.write("teaching.json", f)
    r = week.check(ok=False); assert r.returncode == 1 and why in r.stdout


@pytest.mark.parametrize("change, why", [
    ({"like": []}, "one to three"),
    ({"like": ["infinity plain 0 “wow”…"]}, "isn't one of the infinity Shorts that took off"),
    ({"topic": NEW_T | {"visual": "hologram"}}, "visual"),
    ({"topic": NEW_T | {"subject": "Chemistry"}}, "subject"),
    ({"topic": NEW_T | {"formats": ["carousel"]}}, "formats"),
    ({"topic": {k: v for k, v in NEW_T.items() if k != "claim"}}, "claim"),
    ({"topic": NEW_T | {"research": "2020-01-01"}}, "research"),
    ({"topic": NEW_T | {"slug": "Not A Slug"}}, "slug"),
    ({"topic": NEW_T | {"slug": "salt-melts-ice"}}, "already in the outreach bot's list"),
    ({"topic": NEW_T | {"topic": "Why some infinities are bigger"}}, "bigger-infinity"),
    ({"topic": "no-such-topic"}, "not in the learning bot's list"),
    ({"topic": "endless-2"}, "part of a series"),
    ({"bot": "outreach", "theme": "acids", "like": ["acids hit 0 “wow”…"], "topic": "causes-vs-triggers"}, "not a reel topic"),
    ({"bot": "outreach", "theme": "acids", "like": ["acids hit 0 “wow”…"], "topic": NEW_O | {"notes": "Zinc."}}, "notes"),
])
def test_bad_suggestions_are_refused(week, change, why):
    week.suggest([GOOD[0] | change]); r = week.check(ok=False); assert r.returncode == 1 and why in r.stdout


def test_a_look_alike_that_was_compared_may_go_through(week):
    s = GOOD[0] | {"topic": NEW_T | {"topic": "Why some infinities are bigger"}}
    week.suggest([s | {"not_the_same_as": ["bigger-infinity"]}]); week.check()
    week.suggest([GOOD[0], GOOD[0] | {"topic": NEW_T | {"slug": "every-decimal-written-down"}}])          # two of the same in one week
    assert "decimals-outnumber-integers" in week.check(ok=False).stdout


def test_at_most_five_a_week(week):
    odd = ["Knots in a tablecloth", "Weighing the moon", "Folding a map", "Bridges of an old town", "A clock without hands", "Sharing seven pizzas"]
    S = [GOOD[0] | {"topic": NEW_T | {"slug": t.lower().replace(" ", "-"), "topic": t}} for t in odd]
    week.suggest(S[:5]); week.check()
    week.suggest(S); assert "5 at most" in week.check(ok=False).stdout


# ── what we've already made ──────────────────────────────────────────────────────────────────────────────────────────
def test_an_old_topic_needs_its_history_first(week):
    os.remove(os.path.join(week.dir, "used.json"))
    r = week.check(ok=False); assert r.returncode == 1 and "Send Armaan" not in r.stdout
    assert "select" in r.stdout and "'bigger-infinity'" in r.stdout and "used.json" in r.stdout and "decimals-outnumber" not in r.stdout.split("select")[1]
    week.suggest(GOOD[:2]); week.check()                                                 # new topics need no lookup


@pytest.mark.parametrize("row, ok", [
    ({"used_as": "reel", "last_used": "2025-01-05", "posted": True}, False),             # posted once, however long ago
    ({"used_as": "reel", "last_used": "2026-12-20", "posted": False}, False),            # turned down last week
    ({"used_as": "carousel", "last_used": "2026-11-20", "posted": True}, False),         # a carousel in the last 90 days
    ({"used_as": "carousel", "last_used": "2026-08-01", "posted": True}, True),
    ({"used_as": "reel", "last_used": "2026-08-01", "posted": False}, True)])
def test_no_repeats(week, row, ok):
    week.used([{"topic": "bigger-infinity", "bot": "teaching"} | row]); assert week.check(ok=ok).returncode == (0 if ok else 1)


def test_the_same_topic_under_the_other_bots_name_counts(week):
    """feather-fall is the outreach name for terminal-velocity: an outreach reel is skipped once the learning bot has posted it"""
    s = {"bot": "outreach", "theme": "falling", "like": ["falling hit 0 “wow”…"], "topic": "feather-fall"}
    week.suggest([s]); week.used([{"topic": "feather-fall", "bot": None, "used_as": None, "last_used": None, "posted": False}])
    assert "'terminal-velocity'" in week.check(ok=False).stdout                          # asks about both names
    never = {"bot": None, "used_as": None, "last_used": None, "posted": False}
    week.used([never | {"topic": "feather-fall"}, never | {"topic": "terminal-velocity"}]); week.check()
    week.used([never | {"topic": "feather-fall"}, {"topic": "terminal-velocity", "bot": "teaching", "used_as": "reel", "last_used": "2026-12-05", "posted": True}])
    assert week.check(ok=False).returncode == 1


# ── adding what Armaan names ─────────────────────────────────────────────────────────────────────────────────────────
def test_only_the_named_topics_are_added(week):
    before = {b: week.text(b) for b in ("teaching", "outreach")}
    week.add("1,3")
    assert week.changed() == {"outreach": [], "teaching": ["M", "topics.json"], "improve": ["M", f"log/{D}.md"]}
    T = {t["slug"]: t for t in week.topics("teaching")}
    new, old = T["decimals-outnumber-integers"], T["bigger-infinity"]
    assert {k: new[k] for k in NEW_T} == NEW_T and new["research"] == old["research"] == "2026-12-28"
    assert "infinity channel 0 'infinity hit 0" in new["seen"] and "infinity channel 1" in new["seen"] and "infinity channel 3" in old["seen"]
    a, b = before["teaching"].splitlines(), week.text("teaching").splitlines()          # every other line is untouched
    assert len(b) == len(a) + 1 and [l for l in a if l.rstrip(",") not in {x.rstrip(",") for x in b}] == [a[7]]
    assert len(week.topics("teaching")) == 5 and week.text("outreach") == before["outreach"]


def test_the_shorts_it_must_not_copy_are_named_once_and_plainly(week):
    never = {"bot": None, "used_as": None, "last_used": None, "posted": False}
    week.suggest([GOOD[0] | {"topic": "terminal-velocity", "like": [TAGGED]}])            # this one has a "seen" already
    week.used([never | {"topic": "terminal-velocity"}, never | {"topic": "feather-fall"}]); week.add("1")
    assert week.topics("teaching")[1]["seen"] == "Somebody 'Falling'; infinity channel 0 'infinity hit 5'"


def test_a_broken_suggestion_does_not_stop_a_good_one_halfway(week):
    week.suggest([GOOD[0], GOOD[1] | {"bot": "nobody"}, GOOD[1] | {"topic": {}}])
    assert "which bot" in week.check(ok=False).stdout
    week.add("1")
    assert week.topics("teaching")[-1]["slug"] == "decimals-outnumber-integers" and "Picked by Armaan: decimals-outnumber" in week.log()


def test_an_outreach_topic_gets_the_fields_its_reels_need(week):
    week.add("2")
    t = week.topics("outreach")[-1]
    assert t == {"subject": "Chemistry", "topic": NEW_O["topic"], "slug": "lemon-battery", "archetype": "micro-lesson", "level": "younger",
                 "safe_for": "all", "notes": t["notes"], "reel": True, "reel_only": True, "research": "2026-12-28"}
    assert t["notes"].startswith(NEW_O["notes"]) and "acids channel 2 'acids hit 2" in t["notes"]
    assert week.text("outreach") == json.dumps(json.loads(week.text("outreach")), indent=2, ensure_ascii=False) + "\n"      # the file's own layout
    assert week.changed()["teaching"] == []


def test_an_old_outreach_topic_moves_up(week):
    never = {"bot": None, "used_as": None, "last_used": None, "posted": False}
    week.suggest([{"bot": "outreach", "theme": "acids", "like": ["acids hit 0 “wow”…"], "topic": "salt-melts-ice"}]); week.used([never | {"topic": "salt-melts-ice"}])
    week.add("1")
    t = week.topics("outreach")[0]
    assert t["research"] == "2026-12-28" and t["notes"].startswith("Salt water freezes lower.") and "acids channel 0" in t["notes"] and len(week.topics("outreach")) == 3


def test_the_log_is_public(week):
    """our own topics and counts only: no other channel's name, no title of theirs"""
    week.add("1")
    new = week.log().split("Waiting on: nothing.\n")[1]
    assert '"math explained visually" (20 took off, 30 others)' in new and '"chemistry explained" (16 took off, 20 others)' in new
    assert "decimals-outnumber-integers" in new and "Passed over: lemon-battery, bigger-infinity" in new
    assert "channel " not in new and "hit" not in new and "wow" not in new


def test_what_was_passed_over_is_not_suggested_again(week):
    week.add("none"); assert week.changed()["teaching"] == week.changed()["outreach"] == []
    week.check()                                                                         # the same week: a change of mind is fine
    r = research("check", "--date", "2027-01-03", "--repos", repos(week.R), "--work", week.W, ok=False)
    assert "passed over" in r.stdout and D in r.stdout


def test_a_second_pick_later_in_the_week(week):
    week.add("1"); week.add("2")
    assert week.topics("teaching")[-1]["slug"] == "decimals-outnumber-integers" and week.topics("outreach")[-1]["slug"] == "lemon-battery"
    assert week.log().rstrip().endswith("Passed over: bigger-infinity")                  # and not the one picked on the first day


@pytest.mark.parametrize("pick", ["4", "0", "1,9", "one", ""])
def test_a_number_that_is_not_on_the_list_adds_nothing(week, pick):
    assert week.add(pick, ok=False).returncode != 0 and nothing_changed(week)


def test_adding_twice_or_a_refused_topic_changes_nothing(week):
    week.add("1,3"); before = week.text("teaching"), week.log()
    for n in "13": assert "already" in week.add(n, ok=False).stdout and (week.text("teaching"), week.log()) == before      # a new one, an old one
    week.suggest([GOOD[0] | {"theme": "geometry", "like": ["geometry hit 0 “wow”…"], "topic": NEW_T | {"slug": "round-tiles", "topic": "Tiles that roll"}}])
    assert week.add("1", ok=False).returncode == 1 and (week.text("teaching"), week.log()) == before


def test_it_needs_the_runs_log(week):
    os.remove(os.path.join(week.R["improve"], "log", f"{D}.md"))                         # a run without numbers writes none, and only a run may
    assert "log" in week.add("1", ok=False).stdout and week.changed()["teaching"] == []


# ── stopping ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_armaan_can_switch_it_off_and_a_paste_switches_it_on(week):
    research("stop", "--date", D, "--repos", repos(week.R), "--why", "Studio has no Research page yet")
    later = week.ask("2027-01-03")
    assert not searches(later) and "Studio has no Research page yet" in later and "paste" in later.lower()
    week.add("1"); assert len(searches(week.ask("2027-01-03"))) == 2


def results(week, posts, others, pct, others_pct, views=50, others_views=100):
    r = {"posts": posts, "median_view_pct": pct, "median_views": views, "others": others, "others_median_view_pct": others_pct, "others_median_views": others_views, "since": "2026-12-28"}
    json.dump({"date": D, "bots": {"teaching": {"research": r}, "outreach": {}}}, open(os.path.join(week.W, "analysis.json"), "w"))


def test_it_stops_asking_for_a_bot_it_does_not_help(week):
    results(week, 8, 12, 50.0, 60.0)
    text = week.ask()
    assert searches(text) == ["chemistry explained"] or len(searches(text)) == 1
    assert "learning bot" in text and "stopped" in text and "8" in text and "12" in text


@pytest.mark.parametrize("r", [dict(posts=7, others=12, pct=50.0, others_pct=60.0),                       # too few to say
                               dict(posts=9, others=2, pct=50.0, others_pct=60.0),                        # too few to compare with
                               dict(posts=9, others=12, pct=61.0, others_pct=60.0),                       # watched further
                               dict(posts=9, others=12, pct=50.0, others_pct=60.0, views=300)])           # seen more
def test_it_keeps_asking_while_it_may_help(week, r):
    results(week, **r); assert len(searches(week.ask())) == 2


# ── how the picked topics did ────────────────────────────────────────────────────────────────────────────────────────
def test_the_analysis_sets_picked_topics_beside_the_rest(week):
    R, W = week.R, week.W
    posts = json.load(open(f"{W}/posts.json"))
    for p in posts: p["topic"] = f"{p['bot']}-{p['slug']}"
    json.dump(posts, open(f"{W}/posts.json", "w"))
    p = os.path.join(R["outreach"], "topics.json"); doc = json.load(open(p))
    marks = {"outreach-s3": "2026-12-18", "outreach-s5": "2026-12-20", "outreach-s0": "2026-12-20"}       # s0 was posted on the 15th, before it was picked
    doc["topics"] += [{"slug": k, "research": v} for k, v in marks.items()]; json.dump(doc, open(p, "w"))
    video_stats(W, lambda v, t: t.update(averageViewPercentage=70.0, views=500) if v in ("ovid0000003x", "ovid0000005x") else None)
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--work", W, "--repos", repos(R))
    A, md = json.load(open(f"{W}/analysis.json"))["bots"], open(f"{W}/analysis.md", encoding="utf-8").read()
    assert A["outreach"]["research"] == {"posts": 2, "median_view_pct": 70.0, "median_views": 500, "others": 3, "others_median_view_pct": 60.0,
                                         "others_median_views": 260, "since": "2026-12-18"}               # the others made since the first of them
    assert A["teaching"]["research"] is None and md.count("Topics from the weekly search") == 1
    assert [x["key"] for x in A["outreach"]["per_post"] if x["research"]] == ["outreach:2026-12-18:1", "outreach:2026-12-20:1"]


def test_without_the_repositories_the_analysis_is_as_before(world):
    A, md = analyze(*world)
    assert "weekly search" not in md and A["bots"]["teaching"]["research"] is None
