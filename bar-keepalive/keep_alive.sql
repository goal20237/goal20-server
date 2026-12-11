-- Bar Management keep-alive: paste in Supabase > SQL Editor > New query, then press Run. Safe to run more than once.
-- Adds one tiny function that only returns the time. It does not read or change bar_data or bar_daily.
create or replace function public.keep_alive()
returns text
language sql
stable
security invoker
set search_path = ''
as $$ select 'ok ' || now()::text $$;

revoke all on function public.keep_alive() from public;
grant execute on function public.keep_alive() to anon, authenticated;
