# Login and roles

Sign-in is handled by Supabase. The API checks every protected request with Supabase; hiding a button is not security.

| Action | public | operator | admin |
|---|---|---|---|
| See map, readings, forecasts, alerts | yes | yes | yes |
| Acknowledge an alert | no | yes | yes |
| Run the traffic simulation | no | yes | yes |
| Upload readings (`POST /readings/bulk`) | no | no | yes, or a program with `INGEST_KEY` |
| Admin page: health summary and audit log | no | no | yes |

The audit log records alert acknowledgements and uploads made by a signed-in admin. On a database that already exists, create its table once (from the project folder, in PowerShell):

```powershell
Get-Content db\init\zz_forecasts_alerts.sql | docker compose exec -T db psql -U twin -d twin
```

## Set up accounts (once)

1. In Supabase: **Authentication > Users > Add user > Create new user**, with "Auto Confirm User" ticked. Make one operator and one admin.
2. In **SQL Editor**, give each account its role (use your own emails):

```sql
update auth.users set raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb) || '{"role":"operator"}'::jsonb
where email = 'operator@example.com';
update auth.users set raw_app_meta_data = coalesce(raw_app_meta_data, '{}'::jsonb) || '{"role":"admin"}'::jsonb
where email = 'admin@example.com';
```

3. Sign out and in again after changing a role.
4. Add a line to `.env`: `INGEST_KEY=` followed by any long random text. The simulator sends it when it uploads history.

Never put the Supabase **secret** key or an account password in this repository.
