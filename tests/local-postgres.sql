create role anon nologin; create role authenticated nologin; create role web login; grant anon to web;
alter default privileges in schema public grant execute on functions to anon, authenticated;
alter default privileges in schema public grant all on tables to anon, authenticated;
create schema extensions; grant usage on schema extensions to anon;
-- stand-in for the http extension
create type extensions.http_response as (status int, content text);
create table extensions.calls(url text);
create function extensions.http_set_curlopt(a text,b text) returns boolean language sql as 'select true';
create function extensions.http_get(u text) returns extensions.http_response language plpgsql as $$ begin insert into extensions.calls values(u);
 if u like '%045496590420' then return (200,'{"items":[{"title":"The Legend of Zelda: Breath of the Wild - Nintendo Switch","brand":"Nintendo","category":"Software > Video Game Software"}]}')::extensions.http_response;
 elsif u like '%711719541028' then return (429,'slow down')::extensions.http_response; end if;
 return (200,'{"code":"OK","items":[]}')::extensions.http_response; end $$;
