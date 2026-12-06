"""End-to-end checks of improve.py on made-up data: python3 -m pytest -q tests/  (no network, no Supabase)."""
import json, os, subprocess, sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMPROVE = os.path.join(ROOT, "improve.py")
HEAD = "# Feedback from memora-improvement-bot: measured adjustments, rewritten weekly. 20 lines at most, this one included."


def run(*args, ok=True):
    r = subprocess.run([sys.executable, IMPROVE, *args], capture_output=True, text=True)
    if ok: assert r.returncode == 0, r.stdout + r.stderr
    return r


def git(repo, *args): subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True)


@pytest.fixture
def world(tmp_path):
    """Three tiny git repos laid out like the real ones, and 8 teaching + 8 outreach posts with Shorts."""
    R = {k: str(tmp_path / k) for k in ("outreach", "teaching", "improve")}
    for k, (steer, fb) in {"outreach": ("reels/steering.json", "reels/feedback.md"), "teaching": ("steering.json", "feedback.md")}.items():
        os.makedirs(os.path.dirname(os.path.join(R[k], steer)), exist_ok=True)
        dims = json.load(open(os.path.join(ROOT, "config.json")))["dimensions"][k]
        json.dump({"weights": {d: {n: 1 for n in names} for d, names in dims.items()}}, open(os.path.join(R[k], steer), "w"))
        open(os.path.join(R[k], fb), "w").write(HEAD + "\n")
    os.makedirs(os.path.join(R["improve"], "log"))
    for r in R.values():
        git(r, "init", "-q"); git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "0")
        git(r, "add", "-A"); git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "1")
    W = str(tmp_path / "work"); os.makedirs(W)
    posts, uploads, stats = [], [], {"window_days": 7, "lag_days": 2, "videos": []}
    shapes = ["mistake", "mistake", "mistake", "question", "question", "question", "reaction", "reaction"]
    for i in range(8):
        for bot in ("teaching", "outreach"):
            rd = f"2026-11-{10 + i:02d}"; vid = f"{bot[0]}vid{i:07d}x"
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
            good = shapes[i] == "mistake"
            curve = [[x / 100, 1.0 - 0.3 * (x / 100) - (0.2 if x / 100 > 6.5 / 12 and i == 7 else 0)] for x in range(1, 101)]
            stats["videos"].append({"video": vid, "published": f"{rd}T14:00:00Z", "duration": "PT12S", "from": rd, "to": rd,
                                    "complete": True, "retention": [{"elapsedVideoTimeRatio": c[0], "audienceWatchRatio": c[1]} for c in curve],
                                    "totals": {"views": 200 + 10 * i, "averageViewPercentage": 90.0 if good else 60.0,
                                               "likes": 10 if good else 4, "shares": 1, "comments": 0, "subscribersGained": 1 if good else 0}})
    json.dump(posts, open(f"{W}/posts.json", "w")); json.dump([{"youtube_uploads": {"videos": uploads}}], open(f"{W}/uploads.json", "w"))
    json.dump([{"youtube_video_stats": stats}], open(f"{W}/stats-1.json", "w"))
    return R, W


def repos(R): return ",".join(R[k] for k in ("outreach", "teaching", "improve"))


def test_todo_matches_and_batches(world):
    R, W = world
    r = run("todo", "--date", "2026-12-13", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    m = json.load(open(f"{W}/matches.json"))
    assert len(m["matches"]) == 16 and not m["unmatched"]           # i == 3 differs only in hashtag case
    calls = r.stdout.strip().splitlines()
    assert all(c.startswith("select public.youtube_video_stats(array[") for c in calls)
    assert sum(c.endswith(", 7, 3);") for c in calls) == 2            # 16 seven-day windows, 10 to a call
    assert sum(c.endswith(", 28, 3);") for c in calls) == 1           # 28-day windows: only Nov 10-13 are past the lag


def test_perf_sql_is_numbers_only(world):
    R, W = world
    run("todo", "--date", "2026-12-13", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    sql = run("perf-sql", "--work", W).stdout
    assert sql.count("'youtube'") == 16 and "on conflict (platform, media_id, window_days) do nothing" in sql
    assert "about things" not in sql                                  # no titles or text go into the table


def test_analyze_steer_and_phase_ramp(world):
    R, W = world
    run("todo", "--date", "2026-12-13", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    run("analyze", "--date", "2026-12-13", "--posts", f"{W}/posts.json", "--work", W)
    A = json.load(open(f"{W}/analysis.json"))
    pats = A["bots"]["outreach"]["patterns"]["shape"]
    assert pats["mistake"]["median_score"] > 1.5 and abs(pats["question"]["median_score"] - 1) < 0.05   # median post: a question one
    late = [p for p in A["bots"]["outreach"]["per_post"] if p["key"].endswith("2026-11-17:1")][0]["retention"]["lines"]
    assert [l["n"] for l in late if l["flag"]] == [3]                 # the drop sits in line 3 ("Boring line.")

    # run 1 (settle): nothing moves
    out = json.loads(run("steer", "--date", "2026-12-13", "--work", W, "--repos", repos(R), "--write").stdout)
    assert out["phase"] == "settle" and not out["bots"]["outreach"]["changes"]
    run("check", "--date", "2026-12-13", "--repos", repos(R))

    # run 3 (nudge): small, bounded moves
    for d in ("2026-12-13", "2026-12-20"): open(os.path.join(R["improve"], "log", f"{d}.md"), "w").write("x\n")
    out = json.loads(run("steer", "--date", "2026-12-27", "--work", W, "--repos", repos(R), "--write").stdout)
    w = out["bots"]["outreach"]["weights"]["shape"]
    assert out["phase"] == "nudge" and w["mistake"] == 1.1 and w["question"] == 1 and w["walkthrough"] == 1
    run("check", "--date", "2026-12-27", "--repos", repos(R))

    # a hand edit past the phase limits is caught
    p = os.path.join(R["outreach"], "reels/steering.json"); doc = json.load(open(p))
    doc["weights"]["shape"]["mistake"] = 1.5; json.dump(doc, open(p, "w"))
    r = run("check", "--date", "2026-12-27", "--repos", repos(R), ok=False)
    assert r.returncode == 1 and "moves more than 0.1" in r.stdout and "keeps weights in 0.85–1.2" in r.stdout


def test_feedback_rules(world):
    R, W = world
    fb = os.path.join(R["teaching"], "feedback.md")
    good = "- Open on the moving picture, not the question: 3 posts that did had 1.4x the median % viewed. [n=3; 2026-12-13]"
    single = "- Line 3 of brachistochrone lost 12 pts in 2 s: cut setup lines under 3 s. [n=1; 2026-12-13]"
    open(fb, "w").write("\n".join([HEAD, good, single]) + "\n")
    run("check", "--date", "2026-12-13", "--repos", repos(R))

    vague = "- Make better hooks. [n=5; 2026-12-13]"
    thin = "- Physics does better than maths by 1.2x. [n=2; 2026-12-13]"
    untagged = "- Shorter hooks: 1.3x the median score over 4 posts."
    open(fb, "w").write("\n".join([HEAD, good, single, vague, thin, untagged]) + "\n")
    out = run("check", "--date", "2026-12-13", "--repos", repos(R), ok=False).stdout
    assert "allows 2" in out and "no number behind it" in out and "fewer than 3 posts" in out and "no evidence tag" in out

    open(fb, "w").write("\n".join([HEAD] + [good] * 20) + "\n")
    assert "21 lines" in run("check", "--date", "2026-12-13", "--repos", repos(R), ok=False).stdout


def test_stored_match_survives_a_rename(world):
    R, W = world
    up = json.load(open(f"{W}/uploads.json"))
    for v in up[0]["youtube_uploads"]["videos"]: v["title"] = "renamed " + v["video"]
    json.dump(up, open(f"{W}/uploads.json", "w"))
    perf = [{"bot": "outreach", "run_date": "2026-11-10", "post_no": 1, "platform": "youtube", "media_id": "ovid0000000x",
             "published_at": "2026-11-10T14:00:00Z", "window_days": 7, "views": "200"}]
    json.dump(perf, open(f"{W}/perf.json", "w"))
    run("todo", "--date", "2026-12-13", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--perf", f"{W}/perf.json", "--work", W)
    m = json.load(open(f"{W}/matches.json"))
    assert list(m["matches"]) == ["outreach:2026-11-10:1"] and m["matches"]["outreach:2026-11-10:1"]["video"] == "ovid0000000x"
    assert len(m["unmatched"]) == 15


def test_instagram_is_off_until_built(world):
    R, W = world
    r = run("todo", "--date", "2026-12-13", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W,
            "--platform", "instagram", ok=False)
    assert r.returncode == 1 and "switched off" in r.stderr


def test_run_sql_reports_changes(world):
    R, W = world
    fb = os.path.join(R["teaching"], "feedback.md")
    line = "- Line 3 lost 12 pts in 2 s: cut setup lines under 3 s. [n=1; 2026-12-13]"
    open(fb, "w").write(HEAD + "\n" + line + "\n")
    open(f"{W}/summary.txt", "w").write("Run 1 (settle): 16 posts read; one note for teaching — line 3’s setup.")
    sql = run("run-sql", "--date", "2026-12-13", "--work", W, "--repos", repos(R), "--summary", f"{W}/summary.txt").stdout
    assert sql.startswith("insert into public.improvement_runs") and "chr(8217)" in sql and "chr(8212)" in sql
    assert all(" " <= c <= "~" or c == "\n" for c in sql)               # ASCII only, for the trip through execute_sql
    assert "cut setup lines" in sql and '"phase": "settle"' in sql


def test_unprocessed_window_is_not_stored(world):
    R, W = world
    st = json.load(open(f"{W}/stats-1.json"))
    st[0]["youtube_video_stats"]["videos"][0].update({"totals": {}, "retention": []})     # what the API gave on 6 Dec
    json.dump(st, open(f"{W}/stats-1.json", "w"))
    run("todo", "--date", "2026-12-13", "--posts", f"{W}/posts.json", "--uploads", f"{W}/uploads.json", "--work", W)
    r = run("perf-sql", "--work", W)
    assert r.stdout.count("'youtube'") == 15 and "no numbers yet" in r.stderr
