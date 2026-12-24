"""supabase/youtube_popular.sql in a throwaway local Postgres, with made-up answers from YouTube:
python3 -m pytest -q tests/test_popular_sql.py  (skipped without a local Postgres; never touches the real database)"""
import datetime as dt, glob, json, os, shutil, subprocess, tempfile

import pytest

from test_improve import ROOT

SQL = os.path.join(ROOT, "supabase", "youtube_popular.sql")
BIN = (sorted(glob.glob("/usr/lib/postgresql/*/bin")) or [""])[-1]
STUBS = """
create role anon nologin; create role authenticated nologin; create role service_role nologin;
create schema private; create schema stub;
create table stub.calls (n serial, url text, tok text);
create table stub.answers (about text, answer jsonb);          -- the answer to a call whose URL contains `about`; null: it times out
create function private.yt_access_token() returns text language sql as $$ select 'SECRET-TOKEN' $$;
create function private.yt_get(url text, tok text) returns jsonb language plpgsql as $$
declare a stub.answers;
begin
  if url is null then raise exception 'http_request.uri is NULL'; end if;
  insert into stub.calls (url, tok) values (url, tok);
  select * into a from stub.answers where position(about in url) > 0 limit 1;
  if not found then return '{"items": []}'; end if;
  if a.answer is null then raise exception 'Operation timed out after 5000 milliseconds with 0 bytes received'; end if;
  return a.answer;
end $$;
"""


class DB:
    def __init__(self, sock): self.sock = sock

    def run(self, sql, ok=True):
        p = subprocess.run(["psql", "-X", "-A", "-t", "-q", "-v", "ON_ERROR_STOP=1", "-h", self.sock, "-U", "postgres", "-d", "postgres"],
                           input=sql, capture_output=True, text=True)
        assert (p.returncode == 0) == ok, p.stdout + p.stderr
        return p.stdout.strip() if ok else p.stderr

    def answer(self, about, answer): self.run(f"insert into stub.answers values ($q${about}$q$, {'null' if answer is None else '$q$' + json.dumps(answer) + '$q$'})")
    def popular(self, *searches, more=""): return json.loads(self.run(f"select public.youtube_popular(array[{', '.join(repr(s) for s in searches)}]{more})"))
    def calls(self): return json.loads(self.run("select coalesce(json_agg(url order by n), '[]') from stub.calls"))


@pytest.fixture(scope="module")
def cluster():
    if not BIN or not shutil.which("psql"): pytest.skip("no local Postgres")
    tmp = tempfile.mkdtemp(prefix="popular-"); data, sock = os.path.join(tmp, "data"), os.path.join(tmp, "sock"); os.makedirs(sock)
    as_pg = ["runuser", "-u", "postgres", "--"] if os.geteuid() == 0 else []
    if as_pg: shutil.chown(tmp, "postgres"); shutil.chown(sock, "postgres")
    quiet = dict(check=True, capture_output=True)
    subprocess.run(as_pg + [f"{BIN}/initdb", "-D", data, "-U", "postgres", "-A", "trust", "--no-sync"], **quiet)
    subprocess.run(as_pg + [f"{BIN}/pg_ctl", "-D", data, "-w", "-l", os.path.join(tmp, "log"), "-o", f"-k {sock} -c listen_addresses='' -c fsync=off", "start"], **quiet)
    db = DB(sock)
    try:
        db.run(STUBS); db.run(open(SQL, encoding="utf-8").read()); db.run(open(SQL, encoding="utf-8").read())      # running it twice is fine
        yield db
    finally:
        subprocess.run(as_pg + [f"{BIN}/pg_ctl", "-D", data, "-m", "immediate", "stop"], capture_output=True); shutil.rmtree(tmp, ignore_errors=True)


@pytest.fixture
def db(cluster): cluster.run("truncate stub.calls, stub.answers restart identity"); return cluster


def video(id, views, title="A title", channel="Some Channel", about="", length="PT34S"):
    return {"id": id, "snippet": {"title": title, "channelTitle": channel, "description": about},
            "statistics": {} if views is None else {"viewCount": str(views)}, "contentDetails": {"duration": length}}


def youtube_has(db, search, *videos):
    db.answer("q=" + search.replace(" ", "%20"), {"items": [{"id": {"videoId": v["id"]}} for v in videos]})
    db.answer("id=" + ",".join(v["id"] for v in videos), {"items": list(videos)})


def test_each_search_comes_back_with_its_most_viewed_videos(db):
    youtube_has(db, "math explained", video("aaaaaaaaaa1", 4249112, "Simple % Trick | “3D” 🤯 #shorts", "3D Eye", "\n Ever wondered\n\n  how to\tcalculate?", "PT1M38S"),
                video("aaaaaaaaaa2", 30400000, "Hear it"), video("aaaaaaaaaa3", None, "Views hidden"))
    youtube_has(db, "why does ice", video("bbbbbbbbbb1", 7, about="x" * 500))
    got = db.popular("math explained", "why does ice")
    math, ice = got["searches"]
    assert (math["search"], ice["search"]) == ("math explained", "why does ice")
    assert math["videos"] == [["aaaaaaaaaa2", 30400000, "PT34S", "Some Channel", "Hear it", ""],
                              ["aaaaaaaaaa1", 4249112, "PT1M38S", "3D Eye", "Simple % Trick | “3D” 🤯 #shorts", "Ever wondered how to calculate?"],
                              ["aaaaaaaaaa3", None, "PT34S", "Some Channel", "Views hidden", ""]]
    assert ice["videos"][0][5] == "x" * 120                                       # enough to tell what a vague title is about
    assert got["since"] == (dt.date.today() - dt.timedelta(days=30)).isoformat()


def test_it_asks_youtube_for_recent_short_videos_by_views(db):
    db.popular("why does ice", more=", 7, 12")
    [url] = db.calls()
    since = (dt.date.today() - dt.timedelta(days=7)).isoformat()
    for part in ("https://www.googleapis.com/youtube/v3/search?", "type=video", "videoDuration=short", "order=viewCount", "relevanceLanguage=en",
                 "safeSearch=strict", "maxResults=12", f"publishedAfter={since}T00:00:00Z", "q=why%20does%20ice"):
        assert part in url
    assert " " not in url


def test_a_search_with_no_results_is_an_empty_list(db):
    assert db.popular("why does ice")["searches"] == [{"search": "why does ice", "videos": []}] and len(db.calls()) == 1


def test_one_failed_search_does_not_lose_the_others(db):
    db.answer("q=refused", {"error": 403, "message": "quotaExceeded"}); db.answer("q=slow", None)
    youtube_has(db, "fine", video("aaaaaaaaaa1", 5))
    db.answer("q=halfway", {"items": [{"id": {"videoId": "ccccccccc99"}}]}); db.answer("id=ccccccccc99", {"error": 500, "message": "backendError"})
    got = {s["search"]: s for s in db.popular("refused", "slow", "halfway", "fine")["searches"]}
    assert len(got["fine"]["videos"]) == 1
    assert "quotaExceeded" in got["refused"]["error"] and "timed out" in got["slow"]["error"] and "backendError" in got["halfway"]["error"]
    assert not any("videos" in got[k] for k in ("refused", "slow", "halfway"))
    assert "SECRET-TOKEN" not in json.dumps(got)


@pytest.mark.parametrize("call", [
    "array['a&key=b']", "array['Math']", "array['two  spaces']", "array['trailing ']", "array['x%20y']", "array['']", "array[null]::text[]", "null", "array[]::text[]",
    "array['" + "a" * 61 + "']", "array[" + ", ".join(["'a'"] * 21) + "]",
    "array['a'], 0", "array['a'], 91", "array['a'], null", "array['a'], 30, 0", "array['a'], 30, 51", "array['a'], 30, null"])
def test_anything_else_is_refused_before_it_reaches_youtube(db, call):
    assert "youtube_popular:" in db.run(f"select public.youtube_popular({call})", ok=False) and db.calls() == []


def test_only_the_bots_may_run_it(db):
    call = "select public.youtube_popular(array['a']);"
    for role in ("anon", "authenticated"): assert "permission denied" in db.run(f"set role {role}; {call}", ok=False)
    assert json.loads(db.run(f"set role service_role; {call}"))["searches"] == [{"search": "a", "videos": []}]
