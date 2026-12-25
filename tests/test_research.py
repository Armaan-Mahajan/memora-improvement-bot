"""The weekly look at popular videos (research.py), on made-up ones: python3 -m pytest -q tests/  (no network, no Supabase)."""
import json, os, re, shutil, subprocess, sys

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

NEW_T = {"slug": "decimals-outnumber-integers", "subject": "Math", "tier": "hook", "level": "upper", "visual": "2d", "formats": ["reel"],
         "topic": "You can't write down every decimal", "claim": "change the nth digit of the nth decimal: the result is missing from the list"}
NEW_O = {"slug": "lemon-battery", "subject": "Chemistry", "topic": "Why a lemon can power a clock", "level": "younger",
         "notes": "Zinc gives up electrons more readily than copper; the acid carries the charge between them, not the energy."}

# videos as public.youtube_popular() returns them: id, views, length, channel, title, start of the description
LIST = ["dQw4w9WgXc1", 4249112, "PT1M38S", "Endless Math", "Every List of Numbers [Misses] One 🤯 #shorts", "Write down every decimal"]
SIZES = ["-Qw4w9WgXc_", 889000, "PT34S", "Numbers Daily", "Two Infinities, One Winner", ""]
LEMON = ["aQw4w9WgXc3", 1200000, "PT40S", "Acid Lab", "This Lemon Runs a Clock", "zinc and copper"]
SMALL = ["bQw4w9WgXc4", 4200, "PT20S", "Tiny Channel", "A Small One", ""]

GOOD = [{"bot": "teaching", "like": [LIST, SIZES], "theirs": "the diagonal down a list of decimals, read out digit by digit", "topic": NEW_T, "not_the_same_as": []},
        {"bot": "outreach", "like": [LEMON], "theirs": "a real lemon with two nails in it, filmed on a kitchen table", "topic": NEW_O},
        {"bot": "teaching", "like": [SIZES], "theirs": "two growing piles of numbers, one of them winning", "topic": "bigger-infinity"}]
UNUSED = [{"topic": "bigger-infinity", "bot": None, "used_as": None, "last_used": None, "posted": False}]
NEVER = {"bot": None, "used_as": None, "last_used": None, "posted": False}


def research(*args, ok=True):
    r = subprocess.run([sys.executable, RESEARCH, *args], capture_output=True, text=True)
    if ok: assert r.returncode == 0, r.stdout + r.stderr
    return r


class Week:
    """a finished weekly run that has looked at the popular videos and written down three suggestions"""
    def __init__(self, R, W): self.R, self.W, self.dir = R, W, os.path.join(W, "research")

    def set_up(self):
        R = self.R; os.makedirs(self.dir)
        open(os.path.join(R["teaching"], "topics.json"), "w", encoding="utf-8").write(TEACHING)
        open(os.path.join(R["outreach"], "topics.json"), "w", encoding="utf-8").write(json.dumps(OUTREACH, indent=2, ensure_ascii=False) + "\n")
        self.run_on(D)
        for r in R.values(): git(r, "add", "-A"); git(r, *COMMIT, "-m", "topics")
        self.ideas(GOOD); self.used(UNUSED)

    def run_on(self, date): open(os.path.join(self.R["improve"], "log", f"{date}.md"), "w").write(f"# {date} — run 2, phase settle\nWaiting on: nothing.\n")
    def write(self, name, x): open(os.path.join(self.dir, name), "w", encoding="utf-8").write(json.dumps(x, ensure_ascii=False))
    def ideas(self, s): self.write("suggestions.json", s)
    def used(self, rows): self.write("used.json", rows)
    def look(self, date=D): return research("look", "--date", date, "--repos", repos(self.R)).stdout
    def suggest(self, ok=True, date=D): return research("suggest", "--date", date, "--repos", repos(self.R), "--work", self.W, ok=ok)
    def add(self, ok=True, today="2026-12-28", date=D): return research("add", "--date", date, "--repos", repos(self.R), "--today", today, ok=ok)
    def drop(self, pick, ok=True, date=D): return research("drop", "--date", date, "--repos", repos(self.R), "--pick", pick, ok=ok)
    def topics(self, bot): return json.load(open(os.path.join(self.R[bot], "topics.json"), encoding="utf-8"))["topics"]
    def text(self, bot): return open(os.path.join(self.R[bot], "topics.json"), encoding="utf-8").read()
    def log(self, date=D): return open(os.path.join(self.R["improve"], "log", f"{date}.md"), encoding="utf-8").read()
    def commit(self): git(self.R["improve"], "add", "-A"); git(self.R["improve"], *COMMIT, "-m", "log")
    def changed(self): return {k: subprocess.run(["git", "-C", r, "status", "--short"], capture_output=True, text=True).stdout.split() for k, r in self.R.items()}


@pytest.fixture(scope="session")
def week_once(world_once, tmp_path_factory):
    root = tmp_path_factory.mktemp("week") / "w"; shutil.copytree(world_once, root); Week(*places(root)).set_up(); return root


@pytest.fixture
def week(week_once, tmp_path): shutil.copytree(week_once, tmp_path / "w"); return Week(*places(tmp_path / "w"))


@pytest.fixture
def sent(week):
    """the same week, with the list in its log and in the report"""
    week.suggest(); week.commit(); return week


def nothing_changed(week): return week.changed() == {"outreach": [], "teaching": [], "improve": []}


# ── looking ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_it_asks_youtube_for_every_search_in_a_few_calls(week):
    """five searches a call: all 15 at once came back as 50 KB, and the bot was shown the first 2 KB (2026-12-24)"""
    C = json.load(open(os.path.join(ROOT, "config.json")))["research"]
    calls = [re.fullmatch(r"select public\.youtube_popular\(array\[(.+)\], (\d+), (\d+)\);", l) for l in week.look().splitlines()]
    asked = [re.findall(r"'([^']+)'", m[1]) for m in calls]
    assert sum(asked, []) == C["searches"] and all(1 <= len(a) <= 5 for a in asked)
    assert all([int(m[2]), int(m[3])] == [C["days"], C["per_search"]] for m in calls)
    assert len(set(C["searches"])) == len(C["searches"]) and all(re.fullmatch(r"[a-z0-9]+( [a-z0-9]+)*", q) and len(q) <= 60 for q in C["searches"])      # what the function takes


def test_armaan_can_switch_it_off_and_on(week):
    research("stop", "--date", D, "--repos", repos(week.R), "--why", "Armaan has enough topics.")
    off = week.look("2027-01-03")
    assert "select" not in off and "Armaan has enough topics" in off and D in off
    week.run_on("2027-01-03"); assert "off" in week.suggest(ok=False, date="2027-01-03").stdout
    research("start", "--date", "2027-01-03", "--repos", repos(week.R))
    assert week.look("2027-01-10").startswith("select"); week.suggest(date="2027-01-03")


@pytest.mark.parametrize("why", ["views fell anyway", "it brought us 12 subscribers", "the channel is too small for it"])     # made up
def test_the_reason_for_stopping_is_public_too(week, why):
    r = research("stop", "--date", D, "--repos", repos(week.R), "--why", why, ok=False)
    assert r.returncode == 1 and "is public" in r.stdout and nothing_changed(week)


# ── the list ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_list_names_each_topic_and_the_videos_it_comes_from(week):
    out = week.suggest().stdout
    assert "1. **You can't write down every decimal** (learning bot, Math, new)" in out
    assert "[Every List of Numbers \\[Misses\\] One 🤯 #shorts](https://www.youtube.com/watch?v=dQw4w9WgXc1) by Endless Math, 4.2M views" in out      # their words, as they are
    assert "[Two Infinities, One Winner](https://www.youtube.com/watch?v=-Qw4w9WgXc_) by Numbers Daily, 889K views" in out
    assert "2. **Why a lemon can power a clock** (outreach bot, Chemistry, new)" in out and "1.2M views" in out
    assert "3. **Some infinities are bigger than others** (learning bot, Math, already on its list)" in out
    assert "YouTube" in out.split("1. **")[0]
    assert week.changed() == {"outreach": [], "teaching": [], "improve": ["M", f"log/{D}.md"]}


def test_the_log_keeps_the_list_without_anything_from_youtube(week):
    """the repository is public, and titles, names and figures from YouTube's API may not be kept"""
    week.suggest()
    log = week.log(); assert log.startswith(f"# {D} — run 2, phase settle\nWaiting on: nothing.\n")
    new = log.split("Waiting on: nothing.\n")[1]
    assert "decimals-outnumber-integers" in new and "lemon-battery" in new and '"bigger-infinity"' in new and GOOD[1]["theirs"] in new
    for v in (LIST, SIZES, LEMON):
        for x in (v[0], str(v[1]), v[3], v[4]): assert x not in new
    assert not re.search(r"\d[KM]\b|views\b", new.split("\n", 1)[1])


def test_a_corrected_list_replaces_the_first_one(week):
    week.suggest(); week.ideas(GOOD[1:]); out = week.suggest().stdout
    assert week.log().count("Topic research:") == 1 and "decimals-outnumber" not in week.log() and "1. **Why a lemon" in out


def test_nothing_worth_suggesting(week):
    week.ideas([]); assert "nothing" in week.suggest().stdout.lower() and "Topic research: nothing" in week.log()
    assert "nothing to add" in week.add().stdout and week.changed()["teaching"] == week.changed()["outreach"] == [] and "Topics added" not in week.log()


def test_it_needs_the_runs_log(week):
    os.remove(os.path.join(week.R["improve"], "log", f"{D}.md"))                         # a run without numbers writes none, and only a run may
    assert "log" in week.suggest(ok=False).stdout and not os.path.exists(os.path.join(week.R["improve"], "log", f"{D}.md"))


@pytest.mark.parametrize("change, why", [
    ({"like": []}, "one to three"),
    ({"like": [LIST, SIZES, LEMON, SMALL]}, "one to three"),
    ({"like": [["not an id", *LIST[1:]]]}, "as youtube_popular returned it"),
    ({"like": [LIST[:3]]}, "as youtube_popular returned it"),
    ({"like": [[LIST[0], "4.2M", *LIST[2:]]]}, "as youtube_popular returned it"),
    ({"like": [SMALL]}, "100,000 views"),
    ({"theirs": ""}, "theirs"),
    ({"theirs": "Endless Math goes down the list of decimals"}, "names the channel"),
    ({"theirs": "two infinities, one winner: two growing piles"}, "their title"),
    ({"theirs": "the diagonal down a list of decimals, with 4.2M views"}, "figure"),
    ({"topic": NEW_T | {"topic": "Two infinities, one winner"}}, "their title"),
    ({"like": [[*LIST[:4], "Endless Decimals!"]], "topic": NEW_T | {"topic": "Endless decimals"}}, "their title"),
    ({"topic": NEW_T | {"claim": "as in the Numbers Daily video, no list holds every decimal"}}, "names the channel"),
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
    ({"bot": "outreach", "topic": "causes-vs-triggers"}, "not a reel topic"),
    ({"bot": "outreach", "topic": NEW_O | {"notes": "Zinc."}}, "notes"),
    ({"bot": "nobody"}, "which bot"),
    ({"topic": ["decimals"]}, "missing"),
    ({"topic": None}, "missing"),
])
def test_bad_suggestions_are_refused(week, change, why):
    week.ideas([GOOD[0] | change]); r = week.suggest(ok=False)
    assert r.returncode == 1 and why in r.stdout and "**" not in r.stdout and nothing_changed(week)


def test_one_popular_video_is_enough(week):
    week.ideas([GOOD[0] | {"like": [SMALL, LIST]}]); assert "4.2K views" in week.suggest().stdout


def test_ordinary_words_are_not_taken_for_theirs(week):
    """a channel called Math doesn't rule out Math topics, and 300K is a temperature"""
    week.ideas([GOOD[0] | {"like": [[*LIST[:3], "Math", "Decimals"]], "theirs": "decimals written on a gas tank at 300K"}]); week.suggest()


def test_the_suggestions_are_a_list(week):
    week.ideas({"suggestions": GOOD, "date": D}); assert "a list" in week.suggest(ok=False).stdout and nothing_changed(week)


def test_a_look_alike_that_was_compared_may_go_through(week):
    s = GOOD[0] | {"topic": NEW_T | {"topic": "Why some infinities are bigger"}}
    week.ideas([s | {"not_the_same_as": ["bigger-infinity"]}]); week.suggest()
    week.ideas([GOOD[0], GOOD[0] | {"topic": NEW_T | {"slug": "every-decimal-written-down"}}])           # two of the same in one week
    assert "decimals-outnumber-integers" in week.suggest(ok=False).stdout
    week.ideas([GOOD[0], GOOD[0]]); assert "suggested twice" in week.suggest(ok=False).stdout


def test_at_most_five_a_week(week):
    odd = ["Knots in a tablecloth", "Weighing the moon", "Folding a map", "Bridges of an old town", "A clock without hands", "Sharing seven pizzas"]
    S = [GOOD[0] | {"topic": NEW_T | {"slug": t.lower().replace(" ", "-"), "topic": t}} for t in odd]
    week.ideas(S[:5]); week.suggest()
    week.ideas(S); assert "5 at most" in week.suggest(ok=False).stdout


# ── what we've already made ──────────────────────────────────────────────────────────────────────────────────────────
def test_an_old_topic_needs_its_history_first(week):
    os.remove(os.path.join(week.dir, "used.json"))
    r = week.suggest(ok=False); assert r.returncode == 1 and "**" not in r.stdout and nothing_changed(week)
    assert "select" in r.stdout and "'bigger-infinity'" in r.stdout and "used.json" in r.stdout and "decimals-outnumber" not in r.stdout.split("select")[1]
    week.ideas(GOOD[:2]); week.suggest()                                                 # new topics need no lookup


@pytest.mark.parametrize("row, ok", [
    ({"used_as": "reel", "last_used": "2025-01-05", "posted": True}, False),             # posted once, however long ago
    ({"used_as": "reel", "last_used": "2026-12-20", "posted": False}, False),            # turned down last week
    ({"used_as": "carousel", "last_used": "2026-11-20", "posted": True}, False),         # a carousel in the last 90 days
    ({"used_as": "carousel", "last_used": "2026-08-01", "posted": True}, True),
    ({"used_as": "reel", "last_used": "2026-08-01", "posted": False}, True)])
def test_no_repeats(week, row, ok):
    week.used([{"topic": "bigger-infinity", "bot": "teaching"} | row]); assert week.suggest(ok=ok).returncode == (0 if ok else 1)


def test_the_same_topic_under_the_other_bots_name_counts(week):
    """feather-fall is the outreach name for terminal-velocity: an outreach reel is skipped once the learning bot has posted it"""
    week.ideas([GOOD[1] | {"topic": "feather-fall"}]); week.used([NEVER | {"topic": "feather-fall"}])
    assert "'terminal-velocity'" in week.suggest(ok=False).stdout                        # asks about both names
    week.used([NEVER | {"topic": "feather-fall"}, NEVER | {"topic": "terminal-velocity"}]); week.suggest()
    week.used([NEVER | {"topic": "feather-fall"}, {"topic": "terminal-velocity", "bot": "teaching", "used_as": "reel", "last_used": "2026-12-05", "posted": True}])
    assert week.suggest(ok=False).returncode == 1
    week.ideas([GOOD[0] | {"topic": "terminal-velocity"}])                               # and the other way round
    week.used([NEVER | {"topic": "terminal-velocity"}, {"topic": "feather-fall", "bot": "outreach", "used_as": "reel", "last_used": "2026-12-05", "posted": True}])
    assert "feather-fall: posted" in week.suggest(ok=False).stdout


# ── adding ───────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_whole_list_is_added(sent):
    before = {b: sent.text(b) for b in ("teaching", "outreach")}
    out = sent.add().stdout
    assert sent.changed() == {"outreach": ["M", "topics.json"], "teaching": ["M", "topics.json"], "improve": ["M", f"log/{D}.md"]}
    assert "learning bot: decimals-outnumber-integers added" in out and "learning bot: bigger-infinity moved to the front" in out and "outreach bot: lemon-battery added" in out
    T = {t["slug"]: t for t in sent.topics("teaching")}
    new, old = T["decimals-outnumber-integers"], T["bigger-infinity"]
    assert {k: new[k] for k in NEW_T} == NEW_T and new["research"] == old["research"] == "2026-12-28"
    assert new["seen"] == "popular Shorts already tell it this way: " + GOOD[0]["theirs"] and GOOD[2]["theirs"] in old["seen"]
    a, b = before["teaching"].splitlines(), sent.text("teaching").splitlines()           # every other line is untouched
    assert len(b) == len(a) + 1 and [l for l in a if l.rstrip(",") not in {x.rstrip(",") for x in b}] == [a[7]]
    assert len(sent.topics("teaching")) == 5 and sent.topics("outreach")[:3] == OUTREACH["topics"] and len(sent.topics("outreach")) == 4


def test_adding_needs_nothing_but_the_log(sent):
    shutil.rmtree(sent.W); sent.add()                                                    # the session's own files are long gone
    assert sent.topics("outreach")[-1]["slug"] == "lemon-battery"


def test_adding_still_works_after_switching_it_off(sent):
    research("stop", "--date", D, "--repos", repos(sent.R), "--why", "enough for now"); sent.add()
    assert sent.topics("teaching")[-1]["slug"] == "decimals-outnumber-integers" and "off since" in sent.look("2027-01-03").replace("Switched ", "")


def test_what_is_known_about_a_topic_stays(week):
    week.ideas([GOOD[0] | {"topic": "terminal-velocity"}]); week.used([NEVER | {"topic": "terminal-velocity"}, NEVER | {"topic": "feather-fall"}])      # it has a "seen" already
    week.suggest(); week.add()
    assert week.topics("teaching")[1]["seen"].startswith("Somebody 'Falling'; ") and GOOD[0]["theirs"] in week.topics("teaching")[1]["seen"]


def test_an_outreach_topic_gets_the_fields_its_reels_need(sent):
    sent.add()
    t = sent.topics("outreach")[-1]
    assert t == {"subject": "Chemistry", "topic": NEW_O["topic"], "slug": "lemon-battery", "archetype": "micro-lesson", "level": "younger",
                 "safe_for": "all", "notes": t["notes"], "reel": True, "reel_only": True, "research": "2026-12-28"}
    assert t["notes"].startswith(NEW_O["notes"]) and GOOD[1]["theirs"] in t["notes"] and "different angle" in t["notes"]
    assert sent.text("outreach") == json.dumps(json.loads(sent.text("outreach")), indent=2, ensure_ascii=False) + "\n"      # the file's own layout


def test_an_old_outreach_topic_moves_up(week):
    week.ideas([GOOD[1] | {"topic": "salt-melts-ice"}]); week.used([NEVER | {"topic": "salt-melts-ice"}])
    week.suggest(); week.add()
    t = week.topics("outreach")[0]
    assert t["research"] == "2026-12-28" and t["notes"].startswith("Salt water freezes lower.") and GOOD[1]["theirs"] in t["notes"] and len(week.topics("outreach")) == 3
    assert {k: v for k, v in t.items() if k not in ("research", "notes")} == {k: v for k, v in OUTREACH["topics"][0].items() if k != "notes"}
    assert week.changed()["teaching"] == []


def test_the_log_says_what_was_added(sent):
    sent.add()
    assert sent.log().endswith("\nTopics added: decimals-outnumber-integers (learning bot), lemon-battery (outreach bot), bigger-infinity (learning bot).\n")


def test_a_list_is_added_once(sent):
    """also when one of them has been taken out since: it must not come back"""
    sent.add(); sent.drop("1"); before = sent.text("teaching"), sent.text("outreach"), sent.log()
    assert "added already" in sent.add(ok=False).stdout and (sent.text("teaching"), sent.text("outreach"), sent.log()) == before


def test_what_is_next_in_line_is_not_suggested_again(sent):
    sent.add(); sent.commit(); sent.run_on("2027-01-03"); r = sent.suggest(ok=False, date="2027-01-03").stdout
    assert "bigger-infinity was already added, on 2026-12-28" in r and "decimals-outnumber-integers is already in the learning bot's list" in r and "lemon-battery is already in the outreach bot's list" in r


def test_a_second_list_on_the_same_day(sent):
    """Armaan asks for other ideas: the first list stays in the log, the new one is added on top"""
    sent.add(); sent.ideas([GOOD[1] | {"topic": NEW_O | {"slug": "coin-battery", "topic": "Coins in vinegar make a voltage"}}])
    sent.suggest(); sent.add()
    assert [t["slug"] for t in sent.topics("outreach")[-2:]] == ["lemon-battery", "coin-battery"] and sent.log().count("Topic research: ") == sent.log().count("Topics added: ") == 2
    sent.drop("1"); assert [t["slug"] for t in sent.topics("outreach")[-2:]] == ["causes-vs-triggers", "lemon-battery"]      # the numbers are the new list's


def test_a_list_that_changed_in_the_meantime(sent):
    p = os.path.join(sent.R["teaching"], "topics.json"); s = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8").write(s.replace('"slug": "bigger-infinity"', '"slug": "decimals-outnumber-integers"')); now = sent.text("teaching"), sent.text("outreach"), sent.log()
    out = sent.add(ok=False).stdout
    assert "already in the learning bot's list" in out and "not in the learning bot's list" in out and (sent.text("teaching"), sent.text("outreach"), sent.log()) == now


def test_a_week_without_a_list(week):
    for r in (week.add(ok=False), week.drop("1", ok=False)): assert r.returncode == 1 and "no list" in r.stdout and nothing_changed(week)


# ── taking one out ───────────────────────────────────────────────────────────────────────────────────────────────────
def test_a_new_topic_taken_out_is_gone(sent):
    before = {b: sent.text(b) for b in ("teaching", "outreach")}
    sent.add(); out = sent.drop("1,2").stdout
    assert "decimals-outnumber-integers" in out and "lemon-battery" in out and "bigger-infinity" not in out
    assert sent.text("outreach") == before["outreach"] and [t["slug"] for t in sent.topics("teaching")] == ["hilbert-hotel", "terminal-velocity", "bigger-infinity", "endless-2"]
    a, b = before["teaching"].splitlines(), sent.text("teaching").splitlines(); assert len(a) == len(b) and [x for x, y in zip(a, b) if x != y] == [a[7]]      # only the one still next in line
    assert sent.log().endswith("(learning bot).\nTaken out: decimals-outnumber-integers, lemon-battery\n")


def test_an_old_topic_taken_out_goes_back_to_its_place(sent):
    before = [t["slug"] for t in sent.topics("teaching")]
    sent.add(); sent.drop("3"); t = {t["slug"]: t for t in sent.topics("teaching")}["bigger-infinity"]
    assert "research" not in t and [t["slug"] for t in sent.topics("teaching")] == before + ["decimals-outnumber-integers"]


def test_what_was_taken_out_is_not_suggested_again(sent):
    sent.add(); sent.drop("1,2,3"); sent.commit(); sent.run_on("2027-01-03")
    r = sent.suggest(ok=False, date="2027-01-03").stdout
    assert all(f"{x} was taken out" in r for x in ("decimals-outnumber-integers", "lemon-battery", "bigger-infinity")) and D in r
    sent.ideas([GOOD[1] | {"topic": NEW_O | {"slug": "fruit-battery", "topic": "A lemon that can power a clock"}}])      # nor under another name
    assert "lemon-battery" in sent.suggest(ok=False, date="2027-01-03").stdout
    sent.ideas([GOOD[1] | {"topic": NEW_O | {"slug": "coin-battery", "topic": "Coins in vinegar make a voltage"}}]); sent.suggest(date="2027-01-03")


@pytest.mark.parametrize("pick", ["4", "0", "1,9", "one", "", "all"])
def test_a_number_that_is_not_on_the_list_takes_nothing_out(sent, pick):
    sent.add(); before = sent.text("teaching"), sent.text("outreach"), sent.log()
    assert sent.drop(pick, ok=False).returncode != 0 and (sent.text("teaching"), sent.text("outreach"), sent.log()) == before


def test_only_what_is_there_can_be_taken_out(sent):
    before = sent.log(); assert "isn't one of the next topics" in sent.drop("1", ok=False).stdout and sent.log() == before      # not added yet
    sent.add(); sent.drop("1"); sent.drop("3"); now = sent.text("teaching"), sent.log()
    for n in "13": assert "isn't one of the next topics" in sent.drop(n, ok=False).stdout and (sent.text("teaching"), sent.log()) == now


def test_an_unanswered_list_may_come_back(sent):
    """a run that stopped between the two commands: the list never reached the bots"""
    sent.run_on("2027-01-03"); sent.suggest(date="2027-01-03")


# ── how these topics did ─────────────────────────────────────────────────────────────────────────────────────────────
def test_the_analysis_sets_these_topics_beside_the_rest(week):
    R, W = week.R, week.W
    posts = json.load(open(f"{W}/posts.json"))
    for p in posts: p["topic"] = f"{p['bot']}-{p['slug']}"
    json.dump(posts, open(f"{W}/posts.json", "w"))
    p = os.path.join(R["outreach"], "topics.json"); doc = json.load(open(p))
    marks = {"outreach-s3": "2026-12-18", "outreach-s5": "2026-12-20", "outreach-s0": "2026-12-20"}       # s0 was posted on the 15th, before it was marked
    doc["topics"] += [{"slug": k, "research": v} for k, v in marks.items()]; json.dump(doc, open(p, "w"))
    video_stats(W, lambda v, t: t.update(averageViewPercentage=70.0, views=500) if v in ("ovid0000003x", "ovid0000005x") else None)
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--work", W, "--repos", repos(R))
    A, md = json.load(open(f"{W}/analysis.json"))["bots"], open(f"{W}/analysis.md", encoding="utf-8").read()
    assert A["outreach"]["research"] == {"posts": 2, "median_view_pct": 70.0, "median_views": 500, "others": 3, "others_median_view_pct": 60.0,
                                         "others_median_views": 260, "since": "2026-12-18"}               # the others made since the first of them
    assert A["teaching"]["research"] is None and md.count("Topics from popular videos") == 1
    assert [x["key"] for x in A["outreach"]["per_post"] if x["research"]] == ["outreach:2026-12-18:1", "outreach:2026-12-20:1"]


def test_without_the_repositories_the_analysis_is_as_before(world):
    A, md = analyze(*world)
    assert "popular videos" not in md and A["bots"]["teaching"]["research"] is None
