-- The Moon Rabbit's Library: database setup.
-- Paste into the Supabase SQL editor and run. It is safe to run again.
--
-- How privacy works: the tables live in a schema the website cannot reach.
-- The website can only call the functions at the bottom, and every one of them
-- needs a library's secret key. Only a hash of each key is stored.
-- The look-only key is made from the main key, so the main key can never be
-- worked out from it.

create schema if not exists app;
revoke all on schema app from public, anon, authenticated;
create schema if not exists extensions;
create extension if not exists http with schema extensions;

create table if not exists app.libraries (
  id text primary key check (id ~ '^[A-Za-z0-9-]{8,40}$'),
  name text not null check (length(name) between 1 and 60),
  members jsonb not null check (jsonb_typeof(members) = 'array' and length(members::text) < 8000),
  edit_hash bytea not null unique,
  view_hash bytea not null unique,
  rev bigint not null default 1,
  created timestamptz not null default now()
);
create table if not exists app.items (
  library_id text not null references app.libraries(id) on delete cascade,
  id text not null check (id ~ '^[A-Za-z0-9-]{8,40}$'),
  data jsonb not null check (jsonb_typeof(data) = 'object' and length(data::text) < 8000),
  primary key (library_id, id)
);
-- What barcodes mean. Shared by everyone, holds product details only.
create table if not exists app.barcodes (
  code text primary key check (code ~ '^[0-9]{12,13}$'),
  data jsonb,
  source text not null,
  checked timestamptz not null default now()
);
alter table app.libraries enable row level security;
alter table app.items enable row level security;
alter table app.barcodes enable row level security;
revoke all on all tables in schema app from public, anon, authenticated;

create or replace function app.view_key(k text) returns text language sql immutable set search_path = ''
as $$ select substr(encode(sha256(convert_to('view:' || k, 'UTF8')), 'hex'), 1, 32) $$;

create or replace function app.hash(k text) returns bytea language sql immutable set search_path = ''
as $$ select sha256(convert_to(k, 'UTF8')) $$;

-- The library a key opens for editing, or an error
create or replace function app.editable(k text) returns text language plpgsql stable set search_path = ''
as $$
declare v text;
begin
  select id into v from app.libraries where edit_hash = app.hash(k);
  if v is null then raise exception 'not allowed' using errcode = '42501'; end if;
  return v;
end $$;

create or replace function public.create_library(p_id text, p_name text, p_members jsonb) returns text
language plpgsql security definer set search_path = ''
as $$
declare k text := replace(gen_random_uuid()::text, '-', '');
begin
  if (select count(*) from app.libraries where created > now() - interval '1 hour') >= 100 then
    raise exception 'too many new libraries, try later' using errcode = '54000';
  end if;
  insert into app.libraries (id, name, members, edit_hash, view_hash)
  values (p_id, p_name, p_members, app.hash(k), app.hash(app.view_key(k)));
  return k;
end $$;

-- Everything in one library. Sends items only when something changed since p_rev.
create or replace function public.open_library(p_key text, p_rev bigint default 0) returns jsonb
language plpgsql stable security definer set search_path = ''
as $$
declare l app.libraries; h bytea := app.hash(p_key); edit boolean;
begin
  select * into l from app.libraries where edit_hash = h or view_hash = h;
  if l.id is null then return null; end if;
  edit := l.edit_hash = h;
  return jsonb_build_object('id', l.id, 'name', l.name, 'members', l.members, 'created', l.created, 'rev', l.rev, 'edit', edit,
    'view_key', case when edit then app.view_key(p_key) end,
    'items', case when l.rev <> p_rev then
      (select coalesce(jsonb_object_agg(i.id, i.data), '{}') from app.items i where i.library_id = l.id) end);
end $$;

create or replace function public.save_library(p_key text, p_name text, p_members jsonb) returns void
language plpgsql security definer set search_path = ''
as $$
declare v text := app.editable(p_key);
begin
  update app.libraries set name = p_name, members = p_members, rev = rev + 1 where id = v;
end $$;

create or replace function public.put_items(p_key text, p_items jsonb) returns void
language plpgsql security definer set search_path = ''
as $$
declare v text := app.editable(p_key);
begin
  if (select count(*) from jsonb_object_keys(p_items)) > 200 then
    raise exception 'too many at once' using errcode = '54000';
  end if;
  update app.libraries set rev = rev + 1 where id = v;
  insert into app.items (library_id, id, data) select v, key, value from jsonb_each(p_items)
  on conflict (library_id, id) do update set data = excluded.data;
  if (select count(*) from app.items where library_id = v) > 20000 then
    raise exception 'library is full' using errcode = '54000';
  end if;
end $$;

create or replace function public.delete_item(p_key text, p_id text) returns void
language plpgsql security definer set search_path = ''
as $$
declare v text := app.editable(p_key);
begin
  delete from app.items where library_id = v and id = p_id;
  update app.libraries set rev = rev + 1 where id = v;
end $$;

-- Makes new links and stops the old ones
create or replace function public.replace_links(p_key text) returns text
language plpgsql security definer set search_path = ''
as $$
declare v text := app.editable(p_key); k text := replace(gen_random_uuid()::text, '-', '');
begin
  update app.libraries set edit_hash = app.hash(k), view_hash = app.hash(app.view_key(k)) where id = v;
  return k;
end $$;

create or replace function public.delete_library(p_key text) returns void
language plpgsql security definer set search_path = ''
as $$
begin
  delete from app.libraries where id = app.editable(p_key);
end $$;

-- What a barcode is: our own memory first, then UPCitemdb's free service
create or replace function public.lookup_barcode(p_key text, p_code text) returns jsonb
language plpgsql security definer set search_path = ''
as $$
declare b app.barcodes; r record; j jsonb; d jsonb;
begin
  if not exists (select 1 from app.libraries where edit_hash = app.hash(p_key) or view_hash = app.hash(p_key)) then
    raise exception 'not allowed' using errcode = '42501';
  end if;
  if p_code !~ '^[0-9]{12,13}$' then return null; end if;
  select * into b from app.barcodes where code = p_code;
  if b.data is not null then return b.data || jsonb_build_object('from', b.source); end if;
  -- Books are looked up by the website itself. Misses are asked again after 30 days.
  if p_code ~ '^97[89]' or b.checked > now() - interval '30 days' then return null; end if;
  begin
    perform extensions.http_set_curlopt('CURLOPT_TIMEOUT_MS', '6000');
    select status, content into r from extensions.http_get('https://api.upcitemdb.com/prod/trial/lookup?upc=' || p_code);
    if r.status not in (200, 404) then return jsonb_build_object('busy', true); end if;
    j := r.content::jsonb;
  exception when others then return jsonb_build_object('busy', true);
  end;
  if jsonb_array_length(coalesce(j -> 'items', '[]')) > 0 then
    d := jsonb_build_object('raw', left(j #>> '{items,0,title}', 300), 'brand', left(j #>> '{items,0,brand}', 100), 'category', left(j #>> '{items,0,category}', 200));
  end if;
  insert into app.barcodes (code, data, source) values (p_code, d, 'upcitemdb')
  on conflict (code) do update set data = excluded.data, source = excluded.source, checked = now() where app.barcodes.data is null;
  return d || jsonb_build_object('from', 'upcitemdb');
end $$;

-- A person filled in or confirmed what a barcode is. The first person's answer is kept.
create or replace function public.remember_barcode(p_key text, p_code text, p_data jsonb) returns void
language plpgsql security definer set search_path = ''
as $$
declare d jsonb;
begin
  perform app.editable(p_key);
  select jsonb_object_agg(k, left(p_data ->> k, 300)) into d
  from unnest(array['title','creator','type','format','platform','year']) k where coalesce(p_data ->> k, '') <> '';
  if d ->> 'title' is null then return; end if;
  insert into app.barcodes (code, data, source) values (p_code, d, 'people')
  on conflict (code) do update set data = excluded.data, source = 'people', checked = now() where app.barcodes.source <> 'people';
end $$;

revoke all on all functions in schema app from public, anon, authenticated;
do $$
declare f text;
begin
  foreach f in array array['create_library(text,text,jsonb)','open_library(text,bigint)','save_library(text,text,jsonb)','put_items(text,jsonb)','delete_item(text,text)','replace_links(text)','delete_library(text)','lookup_barcode(text,text)','remember_barcode(text,text,jsonb)'] loop
    execute format('revoke all on function public.%s from public, authenticated', f);
    execute format('grant execute on function public.%s to anon', f);
  end loop;
end $$;
