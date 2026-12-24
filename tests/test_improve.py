"""End-to-end checks of improve.py on made-up data: python3 -m pytest -q tests/  (no network, no Supabase)."""
import json, os, shutil, subprocess, sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMPROVE = os.path.join(ROOT, "improve.py")
HEAD = "# Feedback from memora-improvement-bot: measured adjustments, rewritten weekly. 20 lines at most, this one included."
SHAPES = ["puzzle", "build-up", "wrong-guess", "picture-first", "backwards"]
NAMES = {"outreach": {"type": ["course", "quiz", "flashcards"], "shape": SHAPES}, "teaching": {"shape": SHAPES}}   # as in each bot's steering.json


def run(*args, ok=True):
    r = subprocess.run([sys.executable, IMPROVE, *args], capture_output=True, text=True)
    if ok: assert r.returncode == 0, r.stdout + r.stderr
    return r


def git(repo, *args): subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)


def places(root): return {k: str(root / k) for k in ("outreach", "teaching", "improve")}, str(root / "work")


@pytest.fixture
def world(world_once, tmp_path):
    """Three tiny git repos laid out like the real ones, and 8 teaching + 8 outreach posts with Shorts: a copy for each test."""
    shutil.copytree(world_once, tmp_path / "w"); return places(tmp_path / "w")


@pytest.fixture(scope="session")
def world_once(tmp_path_factory):
    root = tmp_path_factory.mktemp("world"); R, W = places(root)
    for k, (steer, fb) in {"outreach": ("reels/steering.json", "reels/feedback.md"), "teaching": ("steering.json", "feedback.md")}.items():
        os.makedirs(os.path.dirname(os.path.join(R[k], steer)), exist_ok=True)
        json.dump({"weights": {d: {n: 1 for n in names} for d, names in NAMES[k].items()}}, open(os.path.join(R[k], steer), "w"))
        open(os.path.join(R[k], fb), "w").write(HEAD + "\n")
    os.makedirs(os.path.join(R["improve"], "log"))
    for r in R.values():
        git(r, "init", "-q"); git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "0")
        git(r, "add", "-A"); git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "1")
    os.makedirs(W)
    posts, uploads, stats = [], [], {"window_days": 7, "lag_days": 2, "videos": []}
    shapes = ["puzzle", "puzzle", "puzzle", "build-up", "build-up", "build-up", "wrong-guess", "wrong-guess"]
    for i in range(8):
        for bot in ("teaching", "outreach"):
            rd = f"2026-12-{15 + i:02d}"; vid = f"{bot[0]}vid{i:07d}x"
            title = f"{bot} post {i} about things #shorts #memora"
            lines = [{"at": 0.3, "dur": 2.0, "text": "Hook line.", "tags": ["deadpan"] if i % 2 else []},
                     {"at": 2.5, "dur": 3.0, "text": "Middle line.", "tags": []},
                     {"at": 6.0, "dur": 2.0, "text": "Boring line.", "tags": []},
                     {"at": 8.5, "dur": 3.0, "text": "Payoff.", "tags": []}]
            posts.append({"bot": bot, "run_date": rd, "post_no": 1, "slug": f"s{i}", "hook": "Your notes are lying to you",
                          "shape": shapes[i] if bot == "outreach" else "puzzle", "reel_type": "agent" if bot == "outreach" else None,
                          "voice": "Lucan Rock", "seconds": 12, "platforms": {"youtube": {"title": title.replace("#memora", "#MEMORA") if i == 3 else title}},
                          "timeline": {"seconds": 12, "lines": lines}})
            uploads.append({"video": vid, "title": title, "published": f"{rd}T14:00:00Z", "duration": "PT12S", "privacy": "public"})
            good = shapes[i] == "puzzle"
            curve = [[x / 100, 1.0 - 0.3 * (x / 100) - (0.2 if x / 100 > 6.5 / 12 and i == 7 else 0)] for x in range(1, 101)]
            stats["videos"].append({"video": vid, "published": f"{rd}T14:00:00Z", "duration": "PT12S", "from": rd, "to": rd,
                                    "complete": True, "retention": [{"elapsedVideoTimeRatio": c[0], "audienceWatchRatio": c[1]} for c in curve],
                                    "totals": {"views": 200 + 10 * i, "averageViewPercentage": 90.0 if good else 60.0,
                                               "likes": 10 if good else 4, "shares": 1, "comments": 0, "subscribersGained": 1 if good else 0}})
    json.dump(posts, open(f"{W}/posts.json", "w")); json.dump([{"youtube_uploads": {"videos": uploads}}], open(f"{W}/uploads.json", "w"))
    json.dump([{"youtube_video_stats": stats}], open(f"{W}/stats-1.json", "w"))
    return root


def repos(R): return ",".join(R[k] for k in ("outreach", "teaching", "improve"))


def test_todo_matches_and_batches(world):
    R, W = world
    r = run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    m = json.load(open(f"{W}/matches.json"))
    assert len(m["matches"]) == 16 and not m["unmatched"]           # i == 3 differs only in hashtag case
    calls = r.stdout.strip().splitlines()
    assert all(c.startswith("select public.youtube_video_stats(array[") for c in calls)
    assert sum(c.endswith(", 7, 3);") for c in calls) == 2            # 16 seven-day windows, 10 to a call
    assert sum(c.endswith(", 28, 3);") for c in calls) == 1           # 28-day windows: only Dec 15-18 are past the lag


def test_perf_sql_is_numbers_only(world):
    R, W = world
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    sql = run("perf-sql", "--work", W).stdout
    assert sql.count("'youtube'") == 16 and "on conflict (platform, media_id, window_days) do nothing" in sql
    assert "about things" not in sql                                  # no titles or text go into the table


def test_analyze_steer_and_phase_ramp(world):
    R, W = world
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--work", W)
    A = json.load(open(f"{W}/analysis.json"))
    pats = A["bots"]["outreach"]["patterns"]["shape"]
    assert pats["puzzle"] == {"n": 3, "median_view_pct": 90.0} and pats["build-up"] == {"n": 3, "median_view_pct": 60.0}
    late = [p for p in A["bots"]["outreach"]["per_post"] if p["key"].endswith("2026-12-22:1")][0]["retention"]["lines"]
    assert [l["n"] for l in late if l["flag"]] == [3]                 # the drop sits in line 3 ("Boring line.")

    # run 1 (settle): nothing moves
    out = json.loads(run("steer", "--date", "2027-01-17", "--work", W, "--repos", repos(R), "--write").stdout)
    assert out["phase"] == "settle" and not out["bots"]["outreach"]["changes"]
    run("check", "--date", "2027-01-17", "--repos", repos(R))

    # run 3 (nudge): small, bounded moves
    for d in ("2027-01-17", "2027-01-24"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    out = json.loads(run("steer", "--date", "2027-01-31", "--work", W, "--repos", repos(R), "--write").stdout)
    w = out["bots"]["outreach"]["weights"]["shape"]
    assert out["phase"] == "nudge" and w["puzzle"] == 1.1 and w["build-up"] == 1 and w["backwards"] == 1
    run("check", "--date", "2027-01-31", "--repos", repos(R))

    # a hand edit past the phase limits is caught
    p = os.path.join(R["outreach"], "reels/steering.json"); doc = json.load(open(p))
    doc["weights"]["shape"]["puzzle"] = 1.5; json.dump(doc, open(p, "w"))
    r = run("check", "--date", "2027-01-31", "--repos", repos(R), ok=False)
    assert r.returncode == 1 and "moves more than 0.1" in r.stdout and "keeps weights in 0.85–1.2" in r.stdout


def test_feedback_rules(world):
    R, W = world
    fb = os.path.join(R["teaching"], "feedback.md")
    good = "- Open on the moving picture, not the question: the 3 posts that did were watched further through. [n=3; 2027-01-17]"
    single = "- Line 3 of brachistochrone (4 to 6 s) lost viewers fastest: cut setup lines under 3 s. [n=1; 2027-01-17]"
    open(fb, "w").write("\n".join([HEAD, good, single]) + "\n")
    run("check", "--date", "2027-01-17", "--repos", repos(R))

    vague = "- Make better hooks. [n=5; 2027-01-17]"
    thin = "- Physics does better than maths in 2 posts. [n=2; 2027-01-17]"
    untagged = "- Shorter hooks: watched further through in 4 posts."
    open(fb, "w").write("\n".join([HEAD, good, single, vague, thin, untagged]) + "\n")
    out = run("check", "--date", "2027-01-17", "--repos", repos(R), ok=False).stdout
    assert "allows 2" in out and "no number behind it" in out and "fewer than 3 posts" in out and "no evidence tag" in out

    open(fb, "w").write("\n".join([HEAD] + [good] * 20) + "\n")
    assert "21 lines" in run("check", "--date", "2027-01-17", "--repos", repos(R), ok=False).stdout


@pytest.mark.parametrize("figure", ["had 1.4x the median % viewed", "were watched 63 % of the way", "kept 81% at 3 s", "lost 12 pts",
                                    "had 1.4× the others", "got 1,107 views", "got 26 likes"])
def test_no_youtube_figures_in_the_public_files(world, figure):
    """The repositories are public, and YouTube wants combined channel numbers seen by the channel's owner only (Developer
    Policies III.E): the line says which way it went and over how many posts, the figures go in the report."""
    R, W = world
    open(os.path.join(R["teaching"], "feedback.md"), "w").write(f"{HEAD}\n- Open on the picture: the 3 posts that did {figure}. [n=3; 2027-01-17]\n")
    r = run("check", "--date", "2027-01-17", "--repos", repos(R), ok=False)
    assert r.returncode == 1 and "YouTube figure" in r.stdout


def test_a_steering_change_keeps_its_figures_apart(world):
    """the log (public) takes the change and the number of posts; the percentages are there for the report"""
    R, W = world
    analyze(R, W)
    for d in ("2027-01-17", "2027-01-24"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    out = json.loads(run("steer", "--date", "2027-01-31", "--work", W, "--repos", repos(R)).stdout)
    assert out["bots"]["outreach"]["changes"][-1] == {"change": "shape puzzle: 1 → 1.1", "posts": 3, "median_view_pct": 90.0, "bot_median_view_pct": 60.0}


def test_stored_match_survives_a_rename(world):
    R, W = world
    up = json.load(open(f"{W}/uploads.json"))
    for v in up[0]["youtube_uploads"]["videos"]: v["title"] = "renamed " + v["video"]
    json.dump(up, open(f"{W}/uploads.json", "w"))
    perf = [{"bot": "outreach", "run_date": "2026-12-15", "post_no": 1, "platform": "youtube", "media_id": "ovid0000000x",
             "published_at": "2026-12-15T14:00:00Z", "window_days": 7, "views": "200"}]
    json.dump(perf, open(f"{W}/perf.json", "w"))
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--perf", f"{W}/perf.json", "--work", W)
    m = json.load(open(f"{W}/matches.json"))
    assert list(m["matches"]) == ["outreach:2026-12-15:1"] and m["matches"]["outreach:2026-12-15:1"]["video"] == "ovid0000000x"
    assert len(m["unmatched"]) == 15


def test_instagram_is_off_until_built(world):
    R, W = world
    r = run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W,
            "--platform", "instagram", ok=False)
    assert r.returncode == 1 and "switched off" in r.stderr


def test_run_sql_reports_changes(world):
    R, W = world
    fb = os.path.join(R["teaching"], "feedback.md")
    line = "- Line 3 (4 to 6 s) lost viewers fastest: cut setup lines under 3 s. [n=1; 2027-01-17]"
    open(fb, "w").write(HEAD + "\n" + line + "\n")
    open(f"{W}/summary.txt", "w").write("Run 1 (settle): 16 posts read; one note for teaching — line 3’s setup.")
    sql = run("run-sql", "--date", "2027-01-17", "--work", W, "--repos", repos(R), "--summary", f"{W}/summary.txt").stdout
    assert sql.startswith("insert into public.improvement_runs") and "chr(8217)" in sql and "chr(8212)" in sql
    assert all(" " <= c <= "~" or c == "\n" for c in sql)               # ASCII only, for the trip through execute_sql
    assert "cut setup lines" in sql and '"phase": "settle"' in sql


def test_unprocessed_window_is_not_stored(world):
    R, W = world
    st = json.load(open(f"{W}/stats-1.json"))
    st[0]["youtube_video_stats"]["videos"][0].update({"totals": {}, "retention": []})     # what the API gave on 6 Dec
    json.dump(st, open(f"{W}/stats-1.json", "w"))
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    r = run("perf-sql", "--work", W)
    assert r.stdout.count("'youtube'") == 15 and "no numbers yet" in r.stderr


def outreach(posts): return [p for p in posts if p["bot"] == "outreach"]


def analyze(R, W, date="2027-01-17"):
    run("todo", "--date", date, "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", date, "--posts", f"{W}/posts.json", "--work", W)
    return json.load(open(f"{W}/analysis.json")), open(f"{W}/analysis.md", encoding="utf-8").read()


def video_stats(W, change):
    """rewrite stats-1.json, change(video id, totals) for every video"""
    st = json.load(open(f"{W}/stats-1.json"))
    for v in st[0]["youtube_video_stats"]["videos"]: change(v["video"], v["totals"])
    json.dump(st, open(f"{W}/stats-1.json", "w"))


def test_likes_shares_and_views_never_move_the_ranking(world):
    """YouTube's API rules bar a score of our own made from its numbers (Developer Policies III.E): posts are ranked by its
    percentage viewed as given, and the rest is only listed."""
    R, W = world
    A, md = analyze(R, W)
    ranked = lambda md: [l.split(" | ")[0] for l in md.splitlines() if l.startswith(("| outreach:", "| teaching:"))]
    video_stats(W, lambda v, t: t.update(likes=500, shares=300, comments=90, subscribersGained=40, views=9000) if t["averageViewPercentage"] == 60.0 else None)
    B, md2 = analyze(R, W)
    for bot in ("outreach", "teaching"):
        assert A["bots"][bot]["patterns"] == B["bots"][bot]["patterns"] and A["bots"][bot]["median_view_pct"] == B["bots"][bot]["median_view_pct"]
    assert ranked(md) == ranked(md2) and len(ranked(md)) == 16
    assert "| 60.0 | 9000 | 500 | 90 | 300 | 40 |" in md2             # as YouTube gives them, next to the percentage
    assert "score" not in md2 and "score" not in json.dumps(B)


def test_longer_posts_are_listed_but_not_compared(world):
    """People watch a smaller share of a longer video whatever its shape, so a long post must not count against its shape."""
    R, W = world
    posts = json.load(open(f"{W}/posts.json"))
    long_ = {f"ovid{i:07d}x" for i in (0, 1)}                              # two of the three puzzle reels
    for i, p in enumerate(outreach(posts)[:2]): p["seconds"] = 78.5
    json.dump(posts, open(f"{W}/posts.json", "w"))
    video_stats(W, lambda v, t: t.update(averageViewPercentage=22.0) if v in long_ else None)
    A, md = analyze(R, W)
    b = A["bots"]["outreach"]
    assert b["posts"] == 8 and b["compared"] == 6 and b["median_view_pct"] == 60.0
    assert b["patterns"]["shape"]["puzzle"] == {"n": 1, "median_view_pct": 90.0}
    listed = md.split("## outreach")[1].split("Longer posts")[1]
    assert "| outreach:2026-12-15:1 |" in listed and "| 22.0 |" in listed
    assert [p["compared"] for p in b["per_post"]] == [False, False] + [True] * 6


def test_a_post_with_no_length_on_record_uses_the_videos(world):
    R, W = world
    posts = json.load(open(f"{W}/posts.json"))
    for p in posts: p["seconds"] = None; p["timeline"] = None
    json.dump(posts, open(f"{W}/posts.json", "w"))
    st = json.load(open(f"{W}/stats-1.json"))
    st[0]["youtube_video_stats"]["videos"][0]["duration"] = "PT1M18S"         # teaching, 2026-12-15
    json.dump(st, open(f"{W}/stats-1.json", "w"))
    A, _ = analyze(R, W)
    assert A["bots"]["teaching"]["compared"] == 7 and A["bots"]["outreach"]["compared"] == 8


def test_course_reels_are_stored_as_agent_but_steered_as_course(world):
    """outreach_reels still calls a course reel "agent" (its constraint has no 'course'); the bot reads it as course."""
    R, W = world
    posts = json.load(open(f"{W}/posts.json"))
    for i, p in enumerate(outreach(posts)): p["reel_type"] = "agent" if i < 3 else "quiz"      # the first three did best
    json.dump(posts, open(f"{W}/posts.json", "w"))
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--work", W)
    types = json.load(open(f"{W}/analysis.json"))["bots"]["outreach"]["patterns"]["type"]
    assert types["course"]["n"] == 3 and types["quiz"]["n"] == 5 and "agent" not in types
    for d in ("2027-01-17", "2027-01-24"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    out = json.loads(run("steer", "--date", "2027-01-31", "--work", W, "--repos", repos(R), "--write").stdout)
    assert out["bots"]["outreach"]["weights"]["type"] == {"course": 1.1, "quiz": 1.0, "flashcards": 1.0}
    run("check", "--date", "2027-01-31", "--repos", repos(R))


def test_reels_in_the_old_format_do_not_steer(world):
    """Before 2026-12-15 an outreach reel was an app walkthrough. "quiz" and "flashcards" kept their names when the format
    changed, so those older reels must not count as evidence for today's types and shapes."""
    R, W = world
    posts = json.load(open(f"{W}/posts.json"))
    for i, p in enumerate(outreach(posts)[:3]): p["run_date"] = f"2026-12-{11 + i}"            # the last day is the 13th
    json.dump(posts, open(f"{W}/posts.json", "w"))
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--work", W)
    A = json.load(open(f"{W}/analysis.json"))["bots"]["outreach"]
    assert A["compared"] == 8 and A["patterns"]["type"]["course"]["n"] == 5                     # still in the bot's median
    assert "puzzle" not in A["patterns"]["shape"]


def test_a_name_the_bot_changes_is_followed(world):
    """The names come from the bot's own steering.json as last committed, so there is no second list here to fall behind."""
    R, W = world
    p = os.path.join(R["outreach"], "reels/steering.json"); doc = json.load(open(p))
    doc["weights"]["type"] = {"lesson": 1, "quiz": 1.1}; json.dump(doc, open(p, "w"))
    git(R["outreach"], "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-am", "new types")
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--work", W)
    for d in ("2027-01-17", "2027-01-24"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    run("steer", "--date", "2027-01-31", "--work", W, "--repos", repos(R), "--write")
    assert json.load(open(p))["weights"]["type"] == {"lesson": 1.0, "quiz": 1.1}
    run("check", "--date", "2027-01-31", "--repos", repos(R))


def test_check_refuses_names_this_run_made_up(world):
    R, W = world
    p = os.path.join(R["outreach"], "reels/steering.json"); doc = json.load(open(p))
    doc["weights"]["type"]["lesson"] = 1; json.dump(doc, open(p, "w"))                         # not committed: this run's edit
    r = run("check", "--date", "2027-01-17", "--repos", repos(R), ok=False)
    assert r.returncode == 1 and "outreach type: unknown names ['lesson']" in r.stdout
