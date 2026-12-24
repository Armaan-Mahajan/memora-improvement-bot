-- NOT APPLIED YET. Armaan runs it once in the SQL editor of the memora-outreach project (dtyiuknezuzqohdxicbg). Running it
-- again changes nothing. The weekly routine never applies schema changes. Tested in tests/test_popular_sql.py.
--
-- What the weekly look at popular videos needs (RUNBOOK.md stage 10): YouTube's own search for short videos, most viewed
-- first, read through the access Memora already has. Built like public.youtube_uploads() in improvement_bot.sql: SECURITY
-- DEFINER, empty search_path, the Vault-backed private.yt_access_token() / private.yt_get(), executable by postgres and
-- service_role only. It only reads, stores nothing, and no secret ever leaves the database.
--
--   public.youtube_popular(searches, days, per_search)
--     searches: 1 to 20 of plain lower-case words, e.g. array['math explained', 'why does ice']
--     returns {"since", "read_at", "searches": [{"search", "videos": [[id, views, length, channel, title, about], …]}
--                                               or {"search", "error"}]}
--     views as YouTube gives them; about: the start of the description. Nothing is worked out from the numbers, because
--     YouTube's API rules bar scores of our own (Developer Policies, III.E.4.h).
--
-- Quota: one search each (100 a day, apart from uploads and everything else) and one unit of 10,000 for its videos.
create or replace function public.youtube_popular(searches text[], days int default 30, per_search int default 15)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  tok text; q text; r jsonb; ids text; videos jsonb; out jsonb := '[]'::jsonb; since date;
begin
  if searches is null or cardinality(searches) not between 1 and 20 then raise exception 'youtube_popular: 1 to 20 searches'; end if;
  if days is null or per_search is null or days not between 1 and 90 or per_search not between 1 and 50 then
    raise exception 'youtube_popular: days 1-90, per_search 1-50';
  end if;
  -- the words only ever go into a URL: plain words and single spaces
  if exists (select 1 from unnest(searches) x where x is null or length(x) > 60 or x !~ '^[a-z0-9]+( [a-z0-9]+)*$') then
    raise exception 'youtube_popular: a search is plain lower-case words, 60 characters at most';
  end if;
  since := current_date - days;
  tok := private.yt_access_token();
  foreach q in array searches loop
    begin
      videos := '[]'::jsonb;
      r := private.yt_get('https://www.googleapis.com/youtube/v3/search?part=id&type=video&videoDuration=short&order=viewCount'
             || '&relevanceLanguage=en&safeSearch=strict&fields=items(id/videoId)&maxResults=' || per_search
             || '&publishedAfter=' || since || 'T00:00:00Z&q=' || replace(q, ' ', '%20'), tok);
      select string_agg(i#>>'{id,videoId}', ',') into ids from jsonb_array_elements(r->'items') i;
      if ids is not null then
        r := private.yt_get('https://www.googleapis.com/youtube/v3/videos?part=snippet,statistics,contentDetails'
               || '&fields=items(id,snippet(title,channelTitle,description),statistics(viewCount),contentDetails(duration))&id=' || ids, tok);
        select coalesce(jsonb_agg(jsonb_build_array(
                 v->>'id', (v#>>'{statistics,viewCount}')::bigint, v#>>'{contentDetails,duration}', v#>>'{snippet,channelTitle}',
                 v#>>'{snippet,title}', left(btrim(regexp_replace(coalesce(v#>>'{snippet,description}', ''), '\s+', ' ', 'g')), 120))
                 order by (v#>>'{statistics,viewCount}')::bigint desc nulls last), '[]'::jsonb)
          into videos from jsonb_array_elements(r->'items') v;
      end if;
      out := out || jsonb_build_array(case when r ? 'error'
               then jsonb_build_object('search', q, 'error', concat_ws(' ', r->>'error', r->>'message'))
               else jsonb_build_object('search', q, 'videos', videos) end);
    exception when others then                          -- one search that times out doesn't lose the others
      out := out || jsonb_build_array(jsonb_build_object('search', q, 'error', left(sqlerrm, 200)));
    end;
  end loop;
  return jsonb_build_object('since', since, 'searches', out, 'read_at', now());
end $$;

revoke all on function public.youtube_popular(text[], int, int) from public, anon, authenticated;
grant execute on function public.youtube_popular(text[], int, int) to service_role;
