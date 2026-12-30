"""End-to-end checks of improve.py on made-up data: python3 -m pytest -q tests/  (no network, no Supabase)."""
import datetime as dt, json, os, re, shutil, subprocess, sys, textwrap

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMPROVE = os.path.join(ROOT, "improve.py")
HEAD = "# Feedback from memora-improvement-bot: measured adjustments, rewritten weekly. 20 lines at most, this one included."
SHAPES = ["puzzle", "build-up", "wrong-guess", "picture-first", "backwards"]
TRACKS = ["Orbit", "Eclipse", "Monolith", "Rockets", "Daybreak"]
NAMES = {"feature": ["course", "quiz", "flashcards"], "shape": SHAPES, "track": TRACKS}        # as in the bot's steering.json
STEERING, FEEDBACK = "reels/steering.json", "reels/feedback.md"
SINCE = json.load(open(os.path.join(ROOT, "config.json")))["format_since"]["outreach"]         # the day the new reels started


def run(*args, ok=True):
    r = subprocess.run([sys.executable, IMPROVE, *args], capture_output=True, text=True)
    if ok: assert r.returncode == 0, r.stdout + r.stderr
    return r


def git(repo, *args): subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)


def places(root): return {k: str(root / k) for k in ("outreach", "improve")}, str(root / "work")
def on(i, first=SINCE): return (dt.date.fromisoformat(first) + dt.timedelta(days=i)).isoformat()


@pytest.fixture
def world(world_once, tmp_path):
    """Two tiny git repos laid out like the real ones, 8 reels of the bot's (a day each since the change of format) and 8 Shorts of the
    retired learning bot from before it: a copy for each test."""
    shutil.copytree(world_once, tmp_path / "w"); return places(tmp_path / "w")


@pytest.fixture(scope="session")
def world_once(tmp_path_factory):
    root = tmp_path_factory.mktemp("world"); R, W = places(root)
    os.makedirs(os.path.join(R["outreach"], "reels"))
    json.dump({"weights": {d: {n: 1 for n in names} for d, names in NAMES.items()}}, open(os.path.join(R["outreach"], STEERING), "w"))
    open(os.path.join(R["outreach"], FEEDBACK), "w").write(HEAD + "\n")
    os.makedirs(os.path.join(R["improve"], "log"))
    for r in R.values():
        git(r, "init", "-q"); git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "0")
        git(r, "add", "-A"); git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "1")
    os.makedirs(W)
    posts, uploads, stats = [], [], {"window_days": 7, "lag_days": 2, "videos": []}
    shapes = ["puzzle", "puzzle", "puzzle", "build-up", "build-up", "build-up", "wrong-guess", "wrong-guess"]
    for i in range(8):
        for bot in ("teaching", "outreach"):
            old = bot == "teaching"; rd = on(i, "2026-12-15") if old else on(i); vid = f"{bot[0]}vid{i:07d}x"
            title = f"{bot} post {i} about things #shorts #memora"
            lines = [{"id": "hook", "at": 0.3, "dur": 2.0, "text": "Your notes are lying to you."}, {"id": "b", "at": 2.5, "dur": 3.0, "text": "Middle line."},
                     {"id": "c", "at": 6.0, "dur": 2.0, "text": "Boring line."}, {"id": "end", "at": 8.5, "dur": 3.0, "text": "Payoff."}]
            kind = "app" if i % 2 else "line"                           # as reels/plan/run.py in memora-outreach-bot records a reel
            new = {"kind": kind, "feature": ["course", "quiz", "flashcards"][i // 2 % 3] if kind == "app" else None, "shape": shapes[i], "track": TRACKS[i % 5], "tone": "curious",
                   "seconds": 12, "lines": lines, "scenes": [{"id": "s1", "place": "desk", "from": 0, "to": 6}, {"id": "s2", "place": "bay", "from": 6, "to": 12}]}
            posts.append({"bot": bot, "run_date": rd, "post_no": 1, "slug": f"s{i}", "hook": "Lying notes", "shape": "puzzle" if old else shapes[i], "seconds": 12,
                          "platforms": {"youtube": {"title": title.replace("#memora", "#MEMORA") if i == 3 else title}}, "timeline": {"seconds": 12, "lines": lines} if old else new})
            uploads.append({"video": vid, "title": title, "published": f"{rd}T14:00:00Z", "duration": "PT12S", "privacy": "public"})
            good = shapes[i] == "puzzle"
            curve = [[x / 100, 1.0 - 0.3 * (x / 100) - (0.2 if x / 100 > 6.5 / 12 and i == 7 else 0)] for x in range(1, 101)]
            stats["videos"].append({"video": vid, "published": f"{rd}T14:00:00Z", "duration": "PT12S", "from": rd, "to": rd,
                                    "complete": True, "retention": [{"elapsedVideoTimeRatio": c[0], "audienceWatchRatio": c[1]} for c in curve],
                                    "totals": {"views": 200 + 10 * i, "averageViewPercentage": 90.0 if good else 60.0,
                                               "likes": 10 if good else 4, "shares": 1, "comments": 0, "subscribersGained": 1 if good else 0}})
    json.dump(posts, open(f"{W}/posts.json", "w")); json.dump([{"youtube_uploads": {"videos": uploads}}], open(f"{W}/uploads.json", "w"))
    old = [v for v in stats["videos"] if v["video"].startswith("t")]; stats["videos"] = [v for v in stats["videos"] if v not in old]
    json.dump([{"youtube_video_stats": stats}], open(f"{W}/stats-1.json", "w"))
    # the retired bot's Shorts were on another channel: their numbers are in post_performance, and that is all there will be
    json.dump([{"bot": "teaching", "run_date": v["from"], "post_no": 1, "platform": "youtube", "media_id": v["video"], "published_at": v["published"], "window_days": 7,
                "window_from": v["from"], "window_to": v["to"], "duration_s": 12, "views": v["totals"]["views"], "avg_view_pct": v["totals"]["averageViewPercentage"], "retention": None}
               for v in old], open(f"{W}/perf.json", "w"))
    return root


def repos(R): return ",".join(R[k] for k in ("outreach", "improve"))


def shift(W, i):
    """one more reel of the bot's, i days after the first, and its Short"""
    posts, up = json.load(open(f"{W}/posts.json")), json.load(open(f"{W}/uploads.json")); title = f"outreach post {i} about things #shorts #memora"
    posts.append({**[p for p in posts if p["bot"] == "outreach"][0], "run_date": on(i), "slug": f"s{i}", "platforms": {"youtube": {"title": title}}})
    up[0]["youtube_uploads"]["videos"].append({"video": f"ovid{i:07d}x", "title": title, "published": f"{on(i)}T14:00:00Z", "duration": "PT12S", "privacy": "public"})
    json.dump(posts, open(f"{W}/posts.json", "w")); json.dump(up, open(f"{W}/uploads.json", "w"))


def test_todo_matches_and_batches(world):
    R, W = world
    r = run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    m = json.load(open(f"{W}/matches.json"))
    assert len(m["matches"]) == 8 and not m["unmatched"]            # i == 3 differs only in hashtag case
    calls = r.stdout.strip().splitlines()
    assert all(c.startswith("select public.youtube_video_stats(array[") for c in calls)
    assert sum(c.endswith(", 7, 3);") for c in calls) == 1            # 8 seven-day windows, 10 to a call
    assert sum(c.endswith(", 28, 3);") for c in calls) == 0           # no 28-day window is past the lag yet
    for i in range(8, 11): shift(W, i)
    r = run("todo", "--date", "2027-01-31", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W); calls = r.stdout.strip().splitlines()
    assert sum(c.endswith(", 7, 3);") for c in calls) == 2 and sum(c.endswith(", 28, 3);") for c in calls) == 1      # 11 posts; the first are 28 days old


def test_perf_sql_is_numbers_only(world):
    R, W = world
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    sql = run("perf-sql", "--work", W).stdout
    assert sql.count("'youtube'") == 8 and "on conflict (platform, media_id, window_days) do nothing" in sql
    assert "about things" not in sql                                  # no titles or text go into the table


def test_analyze_steer_and_phase_ramp(world):
    R, W = world
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--work", W)
    A = json.load(open(f"{W}/analysis.json"))
    pats = A["bots"]["outreach"]["patterns"]["shape"]
    assert pats["puzzle"] == {"n": 3, "median_view_pct": 90.0} and pats["build-up"] == {"n": 3, "median_view_pct": 60.0}
    assert {k: v["n"] for k, v in A["bots"]["outreach"]["patterns"]["kind"].items()} == {"app": 4, "line": 4}      # compared, never steered
    late = [p for p in A["bots"]["outreach"]["per_post"] if p["key"].endswith(f"{on(7)}:1")][0]["retention"]["lines"]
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
    p = os.path.join(R["outreach"], STEERING); doc = json.load(open(p))
    doc["weights"]["shape"]["puzzle"] = 1.5; json.dump(doc, open(p, "w"))
    r = run("check", "--date", "2027-01-31", "--repos", repos(R), ok=False)
    assert r.returncode == 1 and "moves more than 0.1" in r.stdout and "keeps weights in 0.85–1.2" in r.stdout


def test_feedback_rules(world):
    R, W = world
    fb = feedback(R)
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


LOG = """# 2027-01-17 — run 1, phase settle
Data: 39 posts (25 teaching, 14 outreach), 38 matched, 15 windows read (11 new this week). Unmatched: teaching:2026-12-08:1.
Weights: outreach shape puzzle: 1 → 1.1 (3 posts).
Feedback: teaching: + open on the moving picture (3 posts) / − name the shape first (the newer posts contradict it). Outreach: too early for a pattern.
Waiting on: two outreach Shorts that YouTube Analytics hasn't processed yet.
Topic research: 1 suggestion, from YouTube's most viewed short videos of the last 30 days.
1. {"bot": "teaching", "topic": {"slug": "bounce", "claim": "each bounce is 64% as high; 3 views of the ball, 1.5x slower"}, "theirs": "as a small channel's slow reveal"}
Topics added: bounce (learning bot).
"""
# Every one of these is made up: figures the check must refuse, words about the whole it must refuse, words it must let through.
FIGURES = ["had 1.4x the median % viewed", "were watched 50 % of the way", "kept 90% at 3 s", "lost 10 pts", "had 1.4× the others", "got 1,234 views",
           "got 5 likes", "brought 12 new followers", "reached 900 accounts", "had 12 saves", "took views from 900 to 400", "won 12 subscribers",
           "came with followers: 12", "had a median of 50", "brought 3 sign-ups", "got 2K views"]
AS_A_WHOLE = ["are few because the channel is too small", "say little on a young channel", "came in the week views fell", "came as new subscribers dropped sharply",
              "came while followers are growing slowly", "came before reach went down on Instagram", "hide that the account is struggling",
              "are on a new account", "got hardly any views", "show that YouTube as a whole is doing badly", "came while Instagram is still slow"]
IN_WORDS = ["are the best performing ones", "were watched further through than the others", "kept more viewers at 3 s", "lost the most viewers at 3 to 6 s",
            "have the worst hook", "reach the payoff sooner than the slow builds", "were the channel's new reels", "show the audience a small cube first"]


def check(R, ok=True): return run("check", "--date", "2027-01-17", "--repos", repos(R), ok=ok)
def say(path, text): open(path, "w", encoding="utf-8").write(text)
def feedback(R): return os.path.join(R["outreach"], FEEDBACK)
def log(R): return os.path.join(R["improve"], "log", "2027-01-17.md")


@pytest.mark.parametrize("said", FIGURES + AS_A_WHOLE)
def test_how_we_are_doing_stays_out_of_the_public_files(world, said):
    """The repositories are public: no figure of ours goes into them, nor how the channel or the account as a whole is doing
    (Armaan, 2026-12-25). Both go in the report. YouTube's rules want combined numbers seen by the owner only, too."""
    R, W = world
    say(feedback(R), f"{HEAD}\n- Open on the picture: the 3 posts that did {said}. [n=3; 2027-01-17]\n")
    r = check(R, ok=False); assert r.returncode == 1 and "feedback.md: " in r.stdout and "is public" in r.stdout
    say(feedback(R), HEAD + "\n"); say(log(R), LOG.replace("(the newer posts contradict it)", f"(the 3 posts that did {said})"))
    r = check(R, ok=False); assert r.returncode == 1 and "log/2027-01-17.md: " in r.stdout and "is public" in r.stdout


@pytest.mark.parametrize("said", IN_WORDS)
def test_our_own_posts_can_be_compared_in_words(world, said):
    R, W = world
    say(feedback(R), f"{HEAD}\n- Open on the picture: the 3 posts that did {said}. [n=3; 2027-01-17]\n")
    say(log(R), LOG.replace("(the newer posts contradict it)", f"(the 3 posts that did {said})")); check(R)


def test_a_topics_own_numbers_are_not_ours(world):
    """research.py's rows are about maths and other people's videos, and it checks them itself"""
    R, W = world; say(log(R), LOG)
    assert "log/2027-01-17.md" in check(R).stdout


def test_only_this_runs_log_is_checked(world):
    R, W = world; say(os.path.join(R["improve"], "log", "2027-01-10.md"), "got 1,234 views\n"); check(R)


def commit_blocks():
    text = open(os.path.join(ROOT, "RUNBOOK.md"), encoding="utf-8").read()
    return [textwrap.dedent(b) for b in re.findall(r"^ *```bash\n(.*?)^ *```", text, re.S | re.M) if "git commit" in b]


@pytest.mark.parametrize("n", [0, 1])
def test_nothing_is_committed_past_a_failing_check(world, tmp_path, n):
    """both of the runbook's commit blocks, as they stand there, run on copies with remotes of their own"""
    R, W = world; home = tmp_path / "home"; home.mkdir()
    for short, k in (("ob", "outreach"), ("ib", "improve")):
        git(R[k], "branch", "-M", "main"); git(R[k], "init", "-q", "--bare", str(tmp_path / f"{short}.git")); git(R[k], "remote", "add", "origin", str(tmp_path / f"{short}.git"))
        for key in ("user.name", "user.email"): git(R[k], "config", key, "t@t")
        git(R[k], "push", "-q", "origin", "main"); os.symlink(R[k], home / short)
        say(os.path.join(R[k], "topics.json"), "{}"); git(R[k], "add", "-A"); git(R[k], "commit", "-q", "-m", "topics")
    for f in ("improve.py", "config.json"): shutil.copy(os.path.join(ROOT, f), R["improve"])
    pushed = lambda: subprocess.run(["git", "--git-dir", str(tmp_path / "ib.git"), "ls-tree", "-r", "--name-only", "main"], capture_output=True, text=True).stdout
    go = lambda: subprocess.run(["bash", "-c", "D=2027-01-17\n" + commit_blocks()[n]], env=os.environ | {"HOME": str(home)}, capture_output=True, text=True)
    say(log(R), LOG + "Views fell this week.\n"); r = go()
    assert r.returncode != 0 and "NOT READY TO COMMIT" in r.stdout and "log/" not in pushed()
    say(log(R), LOG); r = go()
    assert r.returncode == 0 and "log/2027-01-17.md" in pushed(), r.stdout + r.stderr


def test_a_steering_change_keeps_its_figures_apart(world):
    """the log (public) takes the change and the number of posts; the percentages are there for the report"""
    R, W = world
    analyze(R, W)
    for d in ("2027-01-17", "2027-01-24"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    out = json.loads(run("steer", "--date", "2027-01-31", "--work", W, "--repos", repos(R)).stdout)
    assert {"change": "shape puzzle: 1 → 1.1", "posts": 3, "median_view_pct": 90.0, "median_of_all": 60.0} in out["bots"]["outreach"]["changes"]


def test_stored_match_survives_a_rename(world):
    R, W = world
    up = json.load(open(f"{W}/uploads.json"))
    for v in up[0]["youtube_uploads"]["videos"]: v["title"] = "renamed " + v["video"]
    json.dump(up, open(f"{W}/uploads.json", "w"))
    perf = [{"bot": "outreach", "run_date": on(0), "post_no": 1, "platform": "youtube", "media_id": "ovid0000000x",
             "published_at": f"{on(0)}T14:00:00Z", "window_days": 7, "views": "200"}]
    json.dump(perf, open(f"{W}/perf.json", "w"))
    run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--perf", f"{W}/perf.json", "--work", W)
    m = json.load(open(f"{W}/matches.json"))
    assert list(m["matches"]) == [f"outreach:{on(0)}:1"] and m["matches"][f"outreach:{on(0)}:1"]["video"] == "ovid0000000x"
    assert len(m["unmatched"]) == 7


def test_instagram_is_off_until_built(world):
    R, W = world
    r = run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W,
            "--platform", "instagram", ok=False)
    assert r.returncode == 1 and "switched off" in r.stderr


def test_run_sql_reports_changes(world):
    R, W = world
    fb = feedback(R)
    line = "- Line 3 (4 to 6 s) lost viewers fastest: cut setup lines under 3 s. [n=1; 2027-01-17]"
    open(fb, "w").write(HEAD + "\n" + line + "\n")
    open(f"{W}/summary.txt", "w").write("Run 1 (settle): 16 posts read; one note — line 3’s setup.")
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
    assert r.stdout.count("'youtube'") == 7 and "no numbers yet" in r.stderr


def outreach(posts): return [p for p in posts if p["bot"] == "outreach"]


def analyze(R, W, date="2027-01-17"):
    run("todo", "--date", date, "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--perf", f"{W}/perf.json", "--work", W)
    run("analyze", "--date", date, "--posts", f"{W}/posts.json", "--perf", f"{W}/perf.json", "--work", W)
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
    ranked = lambda md: [l.split(" | ")[0] for l in md.splitlines() if l.startswith("| outreach:")]
    video_stats(W, lambda v, t: t.update(likes=500, shares=300, comments=90, subscribersGained=40, views=9000) if t["averageViewPercentage"] == 60.0 else None)
    B, md2 = analyze(R, W); a, b = (x["bots"]["outreach"] for x in (A, B))
    assert a["patterns"] == b["patterns"] and a["median_view_pct"] == b["median_view_pct"] and ranked(md) == ranked(md2) and len(ranked(md)) == 8
    assert "| 60.0 | 9000 | 500 | 90 | 300 | 40 |" in md2             # as YouTube gives them, next to the percentage
    assert "score" not in md2 and "score" not in json.dumps(B)


def test_reels_without_a_voice_are_listed_beside_the_others_and_steer_nothing(world):
    """They are shorter, and people watch a bigger share of a shorter video: counted in, their music track would win by itself."""
    R, W = world; before, _ = analyze(R, W); posts = json.load(open(f"{W}/posts.json")); mine = [p for p in posts if p["bot"] == "outreach"][:3]
    for p in mine: tl = json.loads(p["timeline"]) if isinstance(p["timeline"], str) else p["timeline"]; p["timeline"] = {**tl, "kind": "music", "shape": None}; p["shape"] = None
    json.dump(posts, open(f"{W}/posts.json", "w")); A, md = analyze(R, W); a, b = before["bots"]["outreach"], A["bots"]["outreach"]
    assert b["compared"] == a["compared"] - 3 and "music" not in (b["patterns"].get("kind") or {})
    part = md[md.index("Reels without a voice"):]; assert all(f"outreach:{p['run_date']}:{p['post_no']}" in part for p in mine) and "3 Short(s)" in part.split("\n")[0]


def test_reels_with_people_are_listed_beside_each_other_and_steer_nothing(world):
    """Their shape is no turn of the assignment's, and next to them every other shape would look worse: listed apart, whatever their length says."""
    R, W = world; before, _ = analyze(R, W); posts = json.load(open(f"{W}/posts.json")); mine = [p for p in posts if p["bot"] == "outreach"][:3]
    for p, s in zip(mine, (61.8, 52.0, None)):
        tl = json.loads(p["timeline"]) if isinstance(p["timeline"], str) else p["timeline"]; p["timeline"] = {**tl, **({"kind": "story", "shape": None} if s == 61.8 else {"kind": "line", "shape": "story"})}; p["seconds"] = s
    json.dump(posts, open(f"{W}/posts.json", "w")); A, md = analyze(R, W); a, b = before["bots"]["outreach"], A["bots"]["outreach"]
    assert b["compared"] == a["compared"] - 3 and "story" not in (b["patterns"].get("shape") or {}) and "Longer posts" not in md
    part = md[md.index("Reels with people"):]; assert "3 Short(s)" in part.split("\n")[0] and "55 to 80 s" in part.split("\n")[0] and all(f"outreach:{p['run_date']}:{p['post_no']}" in part for p in mine)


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
    listed = md.split("## Reels since")[1].split("Longer posts")[1]
    assert f"| outreach:{on(0)}:1 |" in listed and "| 22.0 |" in listed
    assert [p["compared"] for p in b["per_post"]] == [False, False] + [True] * 6


def test_a_post_with_no_length_on_record_uses_the_videos(world):
    R, W = world
    posts = json.load(open(f"{W}/posts.json"))
    for p in posts: p["seconds"] = None; p["timeline"] = None
    json.dump(posts, open(f"{W}/posts.json", "w"))
    st = json.load(open(f"{W}/stats-1.json"))
    next(v for v in st[0]["youtube_video_stats"]["videos"] if v["video"] == "ovid0000000x")["duration"] = "PT1M18S"
    json.dump(st, open(f"{W}/stats-1.json", "w"))
    A, _ = analyze(R, W)
    assert A["bots"]["outreach"]["compared"] == 7


def test_only_the_new_reels_are_compared(world):
    """The format changed completely at the end of December 2026 and the learning bot was retired: what came before is one line
    to hold the new reels against, never a pattern, a post in the table or evidence for a weight."""
    R, W = world; posts = json.load(open(f"{W}/posts.json"))
    outreach(posts)[0]["run_date"] = on(-1); json.dump(posts, open(f"{W}/posts.json", "w"))             # the night before the change
    A, md = analyze(R, W); b = A["bots"]["outreach"]
    assert list(A["bots"]) == ["outreach"] and b["since"] == SINCE and b["posts"] == b["compared"] == 7
    old = 8 + (on(-1) >= json.load(open(os.path.join(ROOT, "config.json")))["platforms"]["youtube"]["since"]); assert b["before"]["posts"] == old        # it counts among the earlier ones when it went to this channel
    assert "teaching:" not in md and f":{on(-1)}:" not in md and f"Before the change of format, both bots: {old} Short(s), median % viewed" in md
    assert b["patterns"]["shape"]["puzzle"]["n"] == 2 and "tier" not in b["patterns"]


def test_shorts_from_before_the_channel_are_not_read_again(world):
    """The Shorts moved to another YouTube channel, and the sign-in only reads that one. An earlier Short keeps the numbers already stored
    and is never asked for again, looked for among the channel's uploads, or listed as unmatched."""
    R, W = world; first = json.load(open(os.path.join(ROOT, "config.json")))["platforms"]["youtube"]["since"]; assert first <= SINCE
    todo = lambda *more: run("todo", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W, *more)
    r = todo(); m = json.load(open(f"{W}/matches.json"))
    assert "tvid" not in r.stdout and "ovid0000000x" in r.stdout and m["unmatched"] == [] and all(k.startswith("outreach:") for k in m["matches"])
    assert "8 of 8 youtube post(s) matched" in r.stderr
    json.dump([{"bot": "teaching", "run_date": "2026-12-15", "post_no": 1, "platform": "youtube", "media_id": "tvid0000000x", "window_days": 7, "views": 200,
                "avg_view_pct": 70.0, "published_at": "2026-12-15T14:00:00Z", "retention": None}], open(f"{W}/perf.json", "w"))
    r = todo("--perf", f"{W}/perf.json"); assert "tvid" not in r.stdout
    assert json.load(open(f"{W}/matches.json"))["matches"]["teaching:2026-12-15:1"]["video"] == "tvid0000000x"
    run("analyze", "--date", "2027-01-17", "--posts", f"{W}/posts.json", "--perf", f"{W}/perf.json", "--work", W)
    assert json.load(open(f"{W}/analysis.json"))["bots"]["outreach"]["before"]["posts"] == 1


def test_what_the_app_made_is_weighed_among_the_app_reels(world):
    """Only half of the reels show the app. If those did worse as a whole, that says nothing about courses against quizzes."""
    R, W = world; posts = json.load(open(f"{W}/posts.json"))
    for i, p in enumerate(outreach(posts)): p["timeline"].update(kind="app" if i < 6 else "line", feature="course" if i < 3 else "quiz" if i < 6 else None)
    json.dump(posts, open(f"{W}/posts.json", "w")); video_stats(W, lambda v, t: t.update(averageViewPercentage={"0": 50.0, "1": 50.0, "2": 50.0, "3": 40.0, "4": 40.0, "5": 40.0}.get(v[-2], 95.0)))
    A, _ = analyze(R, W); b = A["bots"]["outreach"]; assert b["median_of"]["feature"] == 45.0 and b["median_of"]["shape"] > 45
    for d in ("2027-01-17", "2027-01-24"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    w = json.loads(run("steer", "--date", "2027-01-31", "--work", W, "--repos", repos(R), "--write").stdout)["bots"]["outreach"]["weights"]["feature"]
    assert w["course"] > 1 > w["quiz"] and w["flashcards"] == 1; run("check", "--date", "2027-01-31", "--repos", repos(R))


def test_the_hooks_are_set_side_by_side(world):
    """each reel's first line as it's said, by the audience still there at 3 seconds"""
    R, W = world; posts = json.load(open(f"{W}/posts.json")); outreach(posts)[7]["timeline"]["lines"][0]["text"] = "This one lost them."; json.dump(posts, open(f"{W}/posts.json", "w"))
    st = json.load(open(f"{W}/stats-1.json")); v = next(v for v in st[0]["youtube_video_stats"]["videos"] if v["video"] == "ovid0000007x")
    v["retention"] = [{"elapsedVideoTimeRatio": x / 100, "audienceWatchRatio": .4} for x in range(1, 101)]; json.dump(st, open(f"{W}/stats-1.json", "w"))
    md = analyze(R, W)[1].split("Hooks, by the audience still there at 3 s:")[1].splitlines(); rows = [l for l in md if re.match(r"- \d", l)]
    assert len(rows) == 8 and '"Your notes are lying to you."' in rows[0] and rows[-1] == f'- 0.4: "This one lost them." (outreach:{on(7)}:1)'


def test_a_change_of_format_starts_the_phases_again(world):
    """the runs before it learned about other videos: with a new format the first weeks change little again"""
    R, W = world
    for d in ("2026-12-20", "2026-12-27"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    first = json.loads(run("phase", "--repos", repos(R), "--date", "2027-01-03").stdout); assert (first["run"], first["name"]) == (1, "settle")
    for d in ("2027-01-03", "2027-01-10"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    third = json.loads(run("phase", "--repos", repos(R), "--date", "2027-01-17").stdout); assert (third["run"], third["name"]) == (3, "nudge")


def test_a_name_the_bot_changes_is_followed(world):
    """The names come from the bot's own steering.json as last committed, so there is no second list here to fall behind."""
    R, W = world
    p = os.path.join(R["outreach"], STEERING); doc = json.load(open(p))
    doc["weights"]["feature"] = {"lesson": 1, "quiz": 1.1}; json.dump(doc, open(p, "w"))
    git(R["outreach"], "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-am", "new names")
    analyze(R, W)
    for d in ("2027-01-17", "2027-01-24"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    run("steer", "--date", "2027-01-31", "--work", W, "--repos", repos(R), "--write")
    assert json.load(open(p))["weights"]["feature"] == {"lesson": 1.0, "quiz": 1.1}
    run("check", "--date", "2027-01-31", "--repos", repos(R))


def test_check_refuses_names_this_run_made_up(world):
    R, W = world
    p = os.path.join(R["outreach"], STEERING); doc = json.load(open(p))
    doc["weights"]["feature"]["lesson"] = 1; json.dump(doc, open(p, "w"))                      # not committed: this run's edit
    r = run("check", "--date", "2027-01-17", "--repos", repos(R), ok=False)
    assert r.returncode == 1 and "outreach feature: unknown names ['lesson']" in r.stdout
