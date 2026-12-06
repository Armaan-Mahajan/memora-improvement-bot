-- PROPOSED (not applied). For Armaan to run in the Supabase SQL editor (memora-outreach, dtyiuknezuzqohdxicbg). The
-- weekly routine never applies schema changes. Kept here as the record once applied.
--
-- What memora-improvement-bot needs beyond public.youtube_weekly_stats(), built the same way: SECURITY DEFINER, empty
-- search_path, the Vault-backed private.yt_access_token() / private.yt_get() / private.yt_rows(), numbers only out,
-- executable by postgres and service_role only. No new OAuth client, and no secret ever leaves the database.
--
--   public.youtube_uploads(since date)        every upload published since a date: id, title, publish time, duration,
--                                              privacy and live counts. (youtube_weekly_stats' live_videos stops at 50.)
--   public.youtube_video_stats(ids, window)   per video, its first `window_days` days: totals and the audience
--                                              retention curve, once that window is past the Analytics lag.
--   public.post_performance                   one row per post per platform per window (7 and 28 days), written once
--                                              the window is complete, so each weekly run only reads new completions;
--                                              the matched video id is kept, so a renamed Short stays matched.
--   public.improvement_runs                   one row per weekly run: a short summary and what changed, for the
--                                              Sunday growth report.
--
-- Platform-ready: post_performance has a platform column, so Instagram later needs only its own two functions
-- (instagram_media(since), instagram_media_stats(ids, window, lag)) returning the same shapes, no migration.
--
-- Also needed, in the bots' own repos (same review): memora-teaching-bot supabase/teaching_posts_timeline.sql and
-- memora-outreach-bot reels/supabase/outreach_reels_timeline.sql (when each voice line was said, per post).

-- ── uploads ─────────────────────────────────────────────────────────────────────────────────────────────────────────
create or replace function public.youtube_uploads(since date default current_date - 70)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  tok text; ch jsonb; uploads text; page text; pl jsonb; ids text; vids jsonb;
  out jsonb := '[]'::jsonb; pages int := 0;
begin
  tok := private.yt_access_token();
  ch := private.yt_get('https://www.googleapis.com/youtube/v3/channels?part=contentDetails&mine=true', tok);
  if ch ? 'error' then return jsonb_build_object('error', ch); end if;
  uploads := ch#>>'{items,0,contentDetails,relatedPlaylists,uploads}';
  if uploads is null then return jsonb_build_object('since', since, 'videos', out, 'read_at', now()); end if;
  loop
    pl := private.yt_get('https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails&maxResults=50&playlistId='
                         || uploads || coalesce('&pageToken=' || page, ''), tok);
    if pl ? 'error' then return jsonb_build_object('error', pl); end if;
    select string_agg(i#>>'{contentDetails,videoId}', ',') into ids from jsonb_array_elements(pl->'items') i;
    exit when ids is null;
    vids := private.yt_get('https://www.googleapis.com/youtube/v3/videos?part=snippet,contentDetails,statistics,status&id=' || ids, tok);
    if vids ? 'error' then return jsonb_build_object('error', vids); end if;
    out := out || coalesce((
      select jsonb_agg(jsonb_build_object(
               'video',     v->>'id',
               'title',     v#>>'{snippet,title}',
               'published', v#>>'{snippet,publishedAt}',
               'duration',  v#>>'{contentDetails,duration}',
               'privacy',   v#>>'{status,privacyStatus}',
               'views',     (v#>>'{statistics,viewCount}')::bigint,
               'likes',     (v#>>'{statistics,likeCount}')::bigint,
               'comments',  (v#>>'{statistics,commentCount}')::bigint))
      from jsonb_array_elements(vids->'items') v
      where (v#>>'{snippet,publishedAt}')::timestamptz >= since::timestamptz), '[]'::jsonb);
    -- the uploads playlist runs newest first: stop at the first page that reaches back past `since`
    exit when exists (select 1 from jsonb_array_elements(pl->'items') i
                      where (i#>>'{contentDetails,videoPublishedAt}')::timestamptz < since::timestamptz);
    page := pl->>'nextPageToken'; pages := pages + 1;
    exit when page is null or pages >= 10;
  end loop;
  return jsonb_build_object('since', since, 'videos', out, 'read_at', now());
end $$;

-- ── per-video window stats and retention ───────────────────────────────────────────────────────────────────────────
-- Analytics days are Pacific time, so a video's day 1 is its publish date in America/Los_Angeles. A window is read only
-- when its last day is at least lag_days old (Analytics lags 2-3 days); otherwise the video comes back complete: false.
create or replace function public.youtube_video_stats(video_ids text[], window_days int default 7, lag_days int default 2)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  tok text; vids jsonb; v jsonb; id text; d0 date; d1 date; tot jsonb; ret jsonb;
  base text := 'https://youtubeanalytics.googleapis.com/v2/reports?ids=channel==MINE';
  out jsonb := '[]'::jsonb;
begin
  if video_ids is null or cardinality(video_ids) = 0 then return jsonb_build_object('videos', out); end if;
  if cardinality(video_ids) > 25 then raise exception 'youtube_video_stats: at most 25 video ids per call'; end if;
  if window_days not between 1 and 90 or lag_days not between 0 and 14 then raise exception 'youtube_video_stats: window_days 1-90, lag_days 0-14'; end if;
  -- ids only ever go into URLs: YouTube's id alphabet only
  if exists (select 1 from unnest(video_ids) x where x is null or x !~ '^[A-Za-z0-9_-]{6,20}$') then
    raise exception 'youtube_video_stats: not a video id';
  end if;
  tok := private.yt_access_token();
  vids := private.yt_get('https://www.googleapis.com/youtube/v3/videos?part=snippet,contentDetails&id=' || array_to_string(video_ids, ','), tok);
  if vids ? 'error' then return jsonb_build_object('error', vids); end if;
  for v in select x from jsonb_array_elements(vids->'items') x loop
    id := v->>'id';
    d0 := ((v#>>'{snippet,publishedAt}')::timestamptz at time zone 'America/Los_Angeles')::date;
    d1 := d0 + window_days - 1;
    if d1 > current_date - lag_days then
      out := out || jsonb_build_array(jsonb_build_object('video', id, 'published', v#>>'{snippet,publishedAt}',
               'duration', v#>>'{contentDetails,duration}', 'from', d0, 'to', d1, 'complete', false));
      continue;
    end if;
    tot := private.yt_get(base || '&startDate=' || d0 || '&endDate=' || d1 || '&filters=video==' || id
           || '&metrics=views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,comments,shares,subscribersGained', tok);
    tot := case when tot ? 'error' then tot else coalesce(private.yt_rows(tot)->0, '{}'::jsonb) end;
    ret := private.yt_get(base || '&startDate=' || d0 || '&endDate=' || d1 || '&filters=video==' || id
           || '&dimensions=elapsedVideoTimeRatio&metrics=audienceWatchRatio,relativeRetentionPerformance', tok);
    if ret ? 'error' then   -- relativeRetentionPerformance isn't served for every video: the curve alone will do
      ret := private.yt_get(base || '&startDate=' || d0 || '&endDate=' || d1 || '&filters=video==' || id
             || '&dimensions=elapsedVideoTimeRatio&metrics=audienceWatchRatio', tok);
    end if;
    ret := case when ret ? 'error' then ret else private.yt_rows(ret) end;
    out := out || jsonb_build_array(jsonb_build_object('video', id, 'published', v#>>'{snippet,publishedAt}',
             'duration', v#>>'{contentDetails,duration}', 'from', d0, 'to', d1, 'complete', true,
             'totals', tot, 'retention', ret));
  end loop;
  return jsonb_build_object('window_days', window_days, 'lag_days', lag_days, 'videos', out, 'read_at', now());
end $$;

revoke all on function public.youtube_uploads(date) from public, anon, authenticated;
revoke all on function public.youtube_video_stats(text[], int, int) from public, anon, authenticated;
grant execute on function public.youtube_uploads(date) to service_role;
grant execute on function public.youtube_video_stats(text[], int, int) to service_role;

-- ── what each post did, per window ─────────────────────────────────────────────────────────────────────────────────
-- Written only through the SQL improve.py perf-sql prints; numbers only (no titles, captions or text).
create table if not exists public.post_performance (
  id               bigint generated always as identity primary key,
  bot              text        not null check (bot in ('teaching', 'outreach')),
  run_date         date        not null,          -- the post: teaching_posts (run_date, post_no) or
  post_no          smallint    not null,          --           outreach_reels (run_date, reel_no)
  platform         text        not null check (platform in ('youtube', 'instagram')),
  media_id         text        not null,          -- the platform's id for it (YouTube video id)
  published_at     timestamptz,
  window_days      smallint    not null check (window_days in (7, 28)),
  window_from      date        not null,
  window_to        date        not null,
  duration_s       numeric(6,1),
  views            bigint,
  avg_view_s       numeric(7,1),
  avg_view_pct     numeric(6,1),                  -- can pass 100 on Shorts: loops count
  likes            int,
  comments         int,
  shares           int,
  subs_gained      int,
  retention        jsonb check (retention is null or jsonb_typeof(retention) = 'array'),   -- [[elapsed ratio, watch ratio, relative], ...]
  read_at          timestamptz not null default now(),
  unique (platform, media_id, window_days)
);
create index if not exists post_performance_post_idx on public.post_performance (bot, run_date, post_no);

-- Locked down like the history tables: no policies, so anon/authenticated see nothing; the connector (postgres) bypasses RLS.
alter table public.post_performance enable row level security;
revoke all on table public.post_performance from anon, authenticated;

-- ── one row per weekly run, for the Sunday growth report ──────────────────────────────────────────────────────────
-- Written only through the SQL improve.py run-sql prints. summary: a few plain sentences for the report; changes: the
-- run number and phase, and per bot the posts read, the weight changes and the feedback.md lines added and dropped.
create table if not exists public.improvement_runs (
  run_date    date        primary key,                 -- IST date of the run
  summary     text        not null check (length(summary) between 1 and 1500),
  changes     jsonb       not null check (jsonb_typeof(changes) = 'object'),
  created_at  timestamptz not null default now()
);

alter table public.improvement_runs enable row level security;
revoke all on table public.improvement_runs from anon, authenticated;
