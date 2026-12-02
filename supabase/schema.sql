-- 纠音功能的后台（Supabase 项目 pqkcofyfcgsbcmgjqhrk）。在 Supabase 的 SQL Editor 里整段运行，可以重复运行。
-- 设计：三张表都开了行级安全且不给任何直接访问的规则，应用只能通过下面这些函数读写，每个函数里自己查身份、限额和封禁。
-- 身份是 Supabase 的匿名登录（每台设备一个），管理员是用邮箱登录、并且 profiles.is_admin = true 的账号。
-- learn：这个人在学什么。'vi' = 学越南语的（用「越南语起步」），'zh' = 学中文的（用「Tiếng Trung đi làm」）。
-- 学越南语的人发出来的语音只给学中文的人（越南语母语者）听，反过来也一样。

create table if not exists public.profiles(
  id uuid primary key references auth.users(id) on delete cascade,
  nick text not null check (char_length(nick) between 1 and 20),
  learn text not null check (learn in ('vi','zh')),
  banned boolean not null default false,
  is_admin boolean not null default false,
  created_at timestamptz not null default now());
-- 2026-12 加：第一次用之前要勾选同意隐私说明，记下同意的时间（以前起过昵称的人，下次用时补勾一次）
alter table public.profiles add column if not exists consented_at timestamptz;
create table if not exists public.clips(
  id uuid primary key default gen_random_uuid(),
  author uuid not null references public.profiles(id) on delete cascade,
  learn text not null check (learn in ('vi','zh')),
  lesson text not null check (char_length(lesson) <= 40),
  phrase text not null check (char_length(phrase) between 1 and 200),
  gloss text not null default '' check (char_length(gloss) <= 200),
  path text not null unique,
  hidden boolean not null default false,
  reports int not null default 0,
  answers int not null default 0,
  created_at timestamptz not null default now());
create table if not exists public.replies(
  id uuid primary key default gen_random_uuid(),
  clip_id uuid not null references public.clips(id) on delete cascade,
  author uuid not null references public.profiles(id) on delete cascade,
  path text not null unique,
  verdict text not null check (verdict in ('ok','again')),
  hidden boolean not null default false,
  reports int not null default 0,
  seen boolean not null default false,
  created_at timestamptz not null default now(),
  unique (clip_id, author));
create table if not exists public.reports(
  id bigint generated always as identity primary key,
  reporter uuid not null references public.profiles(id) on delete cascade,
  kind text not null check (kind in ('clip','reply')),
  target uuid not null,
  created_at timestamptz not null default now(),
  unique (reporter, kind, target));
create index if not exists clips_queue on public.clips(learn, hidden, answers, created_at);
create index if not exists clips_author on public.clips(author, created_at);
create index if not exists replies_clip on public.replies(clip_id);
create index if not exists replies_author on public.replies(author, created_at);

alter table public.profiles enable row level security;
alter table public.clips enable row level security;
alter table public.replies enable row level security;
alter table public.reports enable row level security;
revoke all on public.profiles, public.clips, public.replies, public.reports from anon, authenticated;

-- 每人每天的上限
create or replace function public.vx_limits() returns json language sql immutable set search_path = '' as
$$ select json_build_object('clips_per_day', 10, 'replies_per_day', 30, 'uploads_per_day', 60, 'keep_days', 30, 'answers_per_clip', 3) $$;

create or replace function public.vx_me() returns public.profiles language plpgsql security definer stable set search_path = '' as $$
declare p public.profiles;
begin
  if auth.uid() is null then raise exception 'not signed in' using errcode = 'P0001'; end if;
  select * into p from public.profiles where id = auth.uid();
  if p.id is null then raise exception 'no profile' using errcode = 'P0002'; end if;
  if p.banned then raise exception 'banned' using errcode = 'P0003'; end if;
  return p;
end $$;

create or replace function public.vx_is_admin() returns boolean language sql security definer stable set search_path = '' as
$$ select exists(select 1 from public.profiles where id = auth.uid() and is_admin) $$;

-- 起昵称 / 改昵称。p_consent = true 表示这次勾选了同意隐私说明（同意过的不会被清掉）。
-- 旧版只有两个参数，先删掉旧的，否则两个版本并存，接口分不清该调哪个。
drop function if exists public.vx_set_profile(text, text);
create or replace function public.vx_set_profile(p_nick text, p_learn text, p_consent boolean default false) returns json language plpgsql security definer set search_path = '' as $$
begin
  if auth.uid() is null then raise exception 'not signed in' using errcode = 'P0001'; end if;
  p_nick := btrim(regexp_replace(coalesce(p_nick, ''), '\s+', ' ', 'g'));
  insert into public.profiles(id, nick, learn, consented_at) values (auth.uid(), p_nick, p_learn, case when p_consent then now() end)
    on conflict (id) do update set nick = excluded.nick, learn = excluded.learn, consented_at = coalesce(public.profiles.consented_at, excluded.consented_at);
  return public.vx_status();
end $$;

-- 我的状态：昵称、今天还能发几条、有几条没听的回复
create or replace function public.vx_status() returns json language plpgsql security definer stable set search_path = '' as $$
declare p public.profiles; L json := public.vx_limits();
begin
  select * into p from public.profiles where id = auth.uid();
  if p.id is null then return json_build_object('profile', null); end if;
  return json_build_object('profile', json_build_object('nick', p.nick, 'learn', p.learn, 'banned', p.banned, 'is_admin', p.is_admin, 'consented', p.consented_at is not null),
    'clips_left', greatest(0, (L->>'clips_per_day')::int - (select count(*) from public.clips where author = p.id and created_at > now() - interval '24 hours')),
    'replies_left', greatest(0, (L->>'replies_per_day')::int - (select count(*) from public.replies where author = p.id and created_at > now() - interval '24 hours')),
    'unseen', (select count(*) from public.replies r join public.clips c on c.id = r.clip_id where c.author = p.id and not r.seen and not r.hidden
               and not exists(select 1 from public.reports x where x.reporter = p.id and x.kind = 'reply' and x.target = r.id)),
    'waiting', (select count(*) from public.clips c join public.profiles a on a.id = c.author where c.learn <> p.learn and not c.hidden and not a.banned and c.author <> p.id
               and c.answers < (L->>'answers_per_clip')::int and c.created_at > now() - make_interval(days => (L->>'keep_days')::int)
               and not exists(select 1 from public.replies r where r.clip_id = c.id and r.author = p.id)
               and not exists(select 1 from public.reports x where x.reporter = p.id and x.kind = 'clip' and x.target = c.id)));
end $$;

create or replace function public.vx_own_upload(p_path text) returns boolean language sql security definer stable set search_path = '' as
$$ select p_path like auth.uid()::text || '/%' and exists(select 1 from storage.objects where bucket_id = 'voice' and name = p_path) $$;

-- 发一条求纠音
create or replace function public.vx_post_clip(p_learn text, p_lesson text, p_phrase text, p_gloss text, p_path text) returns uuid language plpgsql security definer set search_path = '' as $$
declare p public.profiles := public.vx_me(); v_id uuid;
begin
  if p.learn <> p_learn then raise exception 'wrong app' using errcode = 'P0004'; end if;
  if p.consented_at is null then raise exception 'no consent' using errcode = 'P0009'; end if;
  if not public.vx_own_upload(p_path) then raise exception 'upload missing' using errcode = 'P0005'; end if;
  if (select count(*) from public.clips where author = p.id and created_at > now() - interval '24 hours') >= (public.vx_limits()->>'clips_per_day')::int then
    raise exception 'daily limit' using errcode = 'P0006'; end if;
  insert into public.clips(author, learn, lesson, phrase, gloss, path) values (p.id, p_learn, coalesce(p_lesson, ''), btrim(p_phrase), coalesce(p_gloss, ''), p_path) returning id into v_id;
  return v_id;
end $$;

-- 等我纠音的：对面应用的人发的、我还没回过、也没举报过的
create or replace function public.vx_queue() returns json language plpgsql security definer stable set search_path = '' as $$
declare p public.profiles := public.vx_me(); L json := public.vx_limits();
begin
  return coalesce((select json_agg(t) from (
    select c.id, c.phrase, c.gloss, c.lesson, c.path, a.nick, c.created_at
    from public.clips c join public.profiles a on a.id = c.author
    where c.learn <> p.learn and not c.hidden and not a.banned and c.author <> p.id and c.answers < (L->>'answers_per_clip')::int
      and c.created_at > now() - make_interval(days => (L->>'keep_days')::int)
      and not exists(select 1 from public.replies r where r.clip_id = c.id and r.author = p.id)
      and not exists(select 1 from public.reports x where x.reporter = p.id and x.kind = 'clip' and x.target = c.id)
    order by c.answers, c.created_at limit 8) t), '[]'::json);
end $$;

-- 回一条纠音
create or replace function public.vx_post_reply(p_clip uuid, p_path text, p_verdict text) returns uuid language plpgsql security definer set search_path = '' as $$
declare p public.profiles := public.vx_me(); c public.clips; v_id uuid;
begin
  select * into c from public.clips where id = p_clip and not hidden;
  if c.id is null then raise exception 'clip gone' using errcode = 'P0007'; end if;
  if c.author = p.id or c.learn = p.learn then raise exception 'not for you' using errcode = 'P0004'; end if;
  if p.consented_at is null then raise exception 'no consent' using errcode = 'P0009'; end if;
  if not public.vx_own_upload(p_path) then raise exception 'upload missing' using errcode = 'P0005'; end if;
  if (select count(*) from public.replies where author = p.id and created_at > now() - interval '24 hours') >= (public.vx_limits()->>'replies_per_day')::int then
    raise exception 'daily limit' using errcode = 'P0006'; end if;
  insert into public.replies(clip_id, author, path, verdict) values (c.id, p.id, p_path, p_verdict) returning id into v_id;
  update public.clips set answers = answers + 1 where id = c.id;
  return v_id;
end $$;

-- 我发出去的，和收到的回复
create or replace function public.vx_mine() returns json language plpgsql security definer stable set search_path = '' as $$
declare p public.profiles := public.vx_me();
begin
  return coalesce((select json_agg(t) from (
    select c.id, c.phrase, c.gloss, c.lesson, c.path, c.created_at, c.hidden,
      coalesce((select json_agg(json_build_object('id', r.id, 'path', r.path, 'verdict', r.verdict, 'nick', a.nick, 'seen', r.seen, 'created_at', r.created_at) order by r.created_at)
        from public.replies r join public.profiles a on a.id = r.author
        where r.clip_id = c.id and not r.hidden and not a.banned
          and not exists(select 1 from public.reports x where x.reporter = p.id and x.kind = 'reply' and x.target = r.id)), '[]'::json) as replies
    from public.clips c where c.author = p.id order by c.created_at desc limit 40) t), '[]'::json);
end $$;

create or replace function public.vx_seen(p_clip uuid) returns void language sql security definer set search_path = '' as
$$ update public.replies r set seen = true from public.clips c where c.id = r.clip_id and c.id = p_clip and c.author = auth.uid() $$;

-- 删掉自己发的一条；返回要从存储里删的文件
create or replace function public.vx_delete_clip(p_clip uuid) returns json language plpgsql security definer set search_path = '' as $$
declare v_path text;
begin
  delete from public.clips where id = p_clip and author = auth.uid() returning path into v_path;
  return json_build_object('path', v_path);
end $$;

-- 删除我的全部数据：昵称、发出去的求纠音（连同别人给它的回复）、我回复别人的、举报记录，最后删掉匿名账号。
-- 返回存储里属于我的文件，应用随后用存储接口删掉（没删成的，管理员「清理过期语音」时也会清掉）。
create or replace function public.vx_delete_me() returns json language plpgsql security definer set search_path = '' as $$
declare v_uid uuid := auth.uid(); v_paths json;
begin
  if v_uid is null then raise exception 'not signed in' using errcode = 'P0001'; end if;
  select coalesce(json_agg(o.name), '[]'::json) into v_paths from storage.objects o where o.bucket_id = 'voice' and o.name like v_uid::text || '/%';
  update public.clips c set answers = greatest(0, c.answers - 1) where exists(select 1 from public.replies r where r.clip_id = c.id and r.author = v_uid);
  delete from public.profiles where id = v_uid;
  begin delete from auth.users where id = v_uid; exception when others then null; end;
  return json_build_object('paths', v_paths);
end $$;

-- 公开的数字（不用登录也能看）：每边有几条在等人听、最近两周发出的一般多久有人回、满 24 小时的里面几条 24 小时内有人回。
-- 首页卡片和发完以后的提示用；vi = 学越南语的人发的（等越南人听），zh = 学中文的人发的（等中国人听）。
create or replace function public.vx_public_counts() returns json language sql security definer stable set search_path = '' as $$
  with lim as (select (public.vx_limits()->>'answers_per_clip')::int as apc, (public.vx_limits()->>'keep_days')::int as kd),
  waiting as (
    select c.learn, count(*) filter (where c.answers = 0) as unanswered, count(*) as open_n
    from public.clips c join public.profiles a on a.id = c.author cross join lim
    where not c.hidden and not a.banned and c.answers < lim.apc and c.created_at > now() - make_interval(days => lim.kd)
    group by c.learn),
  firsts as (
    select c.id, c.learn, c.created_at, min(r.created_at) as fr
    from public.clips c join public.replies r on r.clip_id = c.id
    where c.created_at > now() - interval '14 days' and not c.hidden
    group by c.id, c.learn, c.created_at),
  speed as (
    select learn, round((percentile_cont(0.5) within group (order by extract(epoch from fr - created_at)) / 60)::numeric) as median_min, count(*) as replied
    from firsts group by learn),
  d24 as (
    select c.learn, count(*) as old_n,
      count(*) filter (where exists(select 1 from public.replies r where r.clip_id = c.id and r.created_at <= c.created_at + interval '24 hours')) as in24
    from public.clips c where c.created_at > now() - interval '14 days' and c.created_at < now() - interval '24 hours' and not c.hidden
    group by c.learn)
  select json_object_agg(s.learn, json_build_object(
      'unanswered', coalesce(w.unanswered, 0), 'open', coalesce(w.open_n, 0),
      'median_min', sp.median_min, 'replied', coalesce(sp.replied, 0),
      'old', coalesce(d.old_n, 0), 'in24', coalesce(d.in24, 0)))
  from (values ('vi'), ('zh')) as s(learn)
  left join waiting w on w.learn = s.learn left join speed sp on sp.learn = s.learn left join d24 d on d.learn = s.learn
$$;

-- 举报。举报人立刻看不到这条；一条求纠音被两个人举报就下架，一条回复被举报一次就下架（它本来只有一个人能听）。
create or replace function public.vx_report(p_kind text, p_target uuid) returns void language plpgsql security definer set search_path = '' as $$
declare p public.profiles := public.vx_me(); n int;
begin
  if p_kind = 'clip' then
    if not exists(select 1 from public.clips where id = p_target and learn <> p.learn) then raise exception 'not for you' using errcode = 'P0004'; end if;
  elsif p_kind = 'reply' then
    if not exists(select 1 from public.replies r join public.clips c on c.id = r.clip_id where r.id = p_target and c.author = p.id) then raise exception 'not for you' using errcode = 'P0004'; end if;
  else raise exception 'bad kind'; end if;
  insert into public.reports(reporter, kind, target) values (p.id, p_kind, p_target) on conflict do nothing;
  get diagnostics n = row_count;
  if n = 0 then return; end if;
  if p_kind = 'clip' then update public.clips set reports = reports + 1, hidden = hidden or reports + 1 >= 2 where id = p_target;
  else update public.replies set reports = reports + 1, hidden = true where id = p_target; end if;
end $$;

-- 管理员：被举报的内容
create or replace function public.vx_admin_queue() returns json language plpgsql security definer stable set search_path = '' as $$
begin
  if not public.vx_is_admin() then raise exception 'admin only' using errcode = 'P0008'; end if;
  return json_build_object(
    'clips', coalesce((select json_agg(t) from (select c.id, c.learn, c.phrase, c.path, c.reports, c.hidden, c.created_at, a.nick, a.id as author, a.banned
       from public.clips c join public.profiles a on a.id = c.author where c.reports > 0 or c.hidden order by c.created_at desc limit 100) t), '[]'::json),
    'replies', coalesce((select json_agg(t) from (select r.id, c.learn, c.phrase, r.path, r.verdict, r.reports, r.hidden, r.created_at, a.nick, a.id as author, a.banned
       from public.replies r join public.clips c on c.id = r.clip_id join public.profiles a on a.id = r.author where r.reports > 0 or r.hidden order by r.created_at desc limit 100) t), '[]'::json),
    'totals', json_build_object('people', (select count(*) from public.profiles), 'clips', (select count(*) from public.clips), 'replies', (select count(*) from public.replies),
       'banned', (select count(*) from public.profiles where banned)),
    'speed', public.vx_public_counts());
end $$;

-- 管理员：恢复、删除、封禁、解封
create or replace function public.vx_admin_act(p_kind text, p_id uuid, p_action text) returns json language plpgsql security definer set search_path = '' as $$
declare v_paths text[] := '{}'; v_author uuid;
begin
  if not public.vx_is_admin() then raise exception 'admin only' using errcode = 'P0008'; end if;
  if p_kind = 'clip' then select author into v_author from public.clips where id = p_id; else select author into v_author from public.replies where id = p_id; end if;
  if p_action = 'show' then
    if p_kind = 'clip' then update public.clips set hidden = false, reports = 0 where id = p_id; else update public.replies set hidden = false, reports = 0 where id = p_id; end if;
    delete from public.reports where kind = p_kind and target = p_id;
  elsif p_action = 'delete' then
    if p_kind = 'clip' then
      select array_agg(path) into v_paths from (select path from public.clips where id = p_id union all select path from public.replies where clip_id = p_id) s;
      delete from public.clips where id = p_id;
    else
      select array_agg(path) into v_paths from public.replies where id = p_id;
      update public.clips set answers = greatest(0, answers - 1) where id = (select clip_id from public.replies where id = p_id);
      delete from public.replies where id = p_id;
    end if;
  elsif p_action = 'ban' then update public.profiles set banned = true where id = v_author and not is_admin;
  elsif p_action = 'unban' then update public.profiles set banned = false where id = v_author;
  else raise exception 'bad action'; end if;
  return json_build_object('paths', coalesce(v_paths, '{}'));
end $$;

-- 管理员：过期清理。删掉超过保存期的记录，返回存储里该删的文件（过期的，以及传了却没发出去的）。
create or replace function public.vx_admin_expired() returns json language plpgsql security definer set search_path = '' as $$
declare v_days int := (public.vx_limits()->>'keep_days')::int;
begin
  if not public.vx_is_admin() then raise exception 'admin only' using errcode = 'P0008'; end if;
  delete from public.clips where created_at < now() - make_interval(days => v_days);
  return json_build_object('paths', coalesce((select json_agg(o.name) from (select name from storage.objects o where o.bucket_id = 'voice' and o.created_at < now() - interval '1 day'
    and not exists(select 1 from public.clips c where c.path = o.name) and not exists(select 1 from public.replies r where r.path = o.name) limit 500) o), '[]'::json));
end $$;

-- 谁能听哪个文件：自己的；没下架的求纠音（对面应用的人都能听）；回复只有被回复的人能听；管理员都能听。
create or replace function public.vx_can_listen(p_path text) returns boolean language sql security definer stable set search_path = '' as $$
  select auth.uid() is not null and (
    p_path like auth.uid()::text || '/%'
    or public.vx_is_admin()
    or exists(select 1 from public.clips c join public.profiles me on me.id = auth.uid() where c.path = p_path and not c.hidden and not me.banned and c.learn <> me.learn)
    or exists(select 1 from public.replies r join public.clips c on c.id = r.clip_id where r.path = p_path and not r.hidden and c.author = auth.uid()))
$$;
create or replace function public.vx_can_upload(p_path text) returns boolean language sql security definer stable set search_path = '' as $$
  select auth.uid() is not null and p_path like auth.uid()::text || '/%'
    and exists(select 1 from public.profiles where id = auth.uid() and not banned)
    and (select count(*) from storage.objects where bucket_id = 'voice' and name like auth.uid()::text || '/%' and created_at > now() - interval '24 hours') < (public.vx_limits()->>'uploads_per_day')::int
$$;

do $$ declare f text; begin
  for f in select p.oid::regprocedure::text from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname like 'vx\_%' loop
    execute 'revoke all on function ' || f || ' from public, anon';
    execute 'grant execute on function ' || f || ' to authenticated';
  end loop;
end $$;
grant execute on function public.vx_public_counts() to anon;   -- 首页给没用过这个功能的人看「有几条在等人听」，不用登录

-- 语音文件：私有的桶，每个文件最大 400KB，只收音频
insert into storage.buckets(id, name, public, file_size_limit, allowed_mime_types)
  values ('voice', 'voice', false, 400000, array['audio/mp4','audio/webm','audio/ogg','audio/mpeg','audio/aac','audio/x-m4a','audio/wav'])
  on conflict (id) do update set public = false, file_size_limit = excluded.file_size_limit, allowed_mime_types = excluded.allowed_mime_types;
drop policy if exists vx_voice_insert on storage.objects;
drop policy if exists vx_voice_select on storage.objects;
drop policy if exists vx_voice_delete on storage.objects;
create policy vx_voice_insert on storage.objects for insert to authenticated with check (bucket_id = 'voice' and public.vx_can_upload(name));
create policy vx_voice_select on storage.objects for select to authenticated using (bucket_id = 'voice' and public.vx_can_listen(name));
create policy vx_voice_delete on storage.objects for delete to authenticated using (bucket_id = 'voice' and (name like auth.uid()::text || '/%' or public.vx_is_admin()));

select 'vx schema ok' as result, (select count(*) from pg_proc p join pg_namespace n on n.oid = p.pronamespace where n.nspname = 'public' and p.proname like 'vx\_%') as functions;
