# Keep the bar Supabase project awake

`.github/workflows/bar-supabase-keep-alive.yml` pings the bar Supabase project twice a week so the free plan never pauses it.
It only asks the database for the time; no data is read or changed.

Setup (once):
1. Supabase > SQL Editor > New query: paste `keep_alive.sql`, press Run.
2. GitHub repo > Settings > Secrets and variables > Actions > New repository secret:
   - `BAR_SUPABASE_URL`: the Project URL (Supabase > Project Settings > Data API).
   - `BAR_SUPABASE_PUBLISHABLE_KEY`: the **publishable** key (Project Settings > API Keys). Never the secret / service_role key.
3. GitHub repo > Actions > Keep bar Supabase awake > Run workflow, and check it turns green.

If a run fails, GitHub emails you.
