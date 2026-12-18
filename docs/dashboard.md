# Operator dashboard

A web page on the AI search server itself: sign in, see how the server is doing, change its settings. Open
`http://<server>:9541/dashboard` (9541 is the default host port; the container listens on 9540).

## First sign-in

The first start creates the user **admin**. For the Linux installer, the initial
password is in `~/directplay-ai/secrets/dashboard-password`. Change it under
**Account**. Editing that file later does not reset an existing user.

* If `AI_SEARCH_DASHBOARD_PASSWORD` is set (at least 10 characters), that is its password.
* Otherwise a random password is created, printed once in the server log (`[dashboard] created administrator ...`) and
  saved to `initial-admin-password.txt` in the dashboard folder. Changing the password under **Account** deletes that file.
* Lost it? On the server: `python -m app.dashboard reset-password admin` prints a new one (in Docker:
  `docker exec <container> python -m app.dashboard reset-password admin`).

The dashboard folder is `AI_SEARCH_DASHBOARD_DIR`, by default `dashboard` next to the vector database
(`/data/dashboard` in the image, so it lives on the same volume as the index).

## What it shows

| Tab | Content |
|---|---|
| Overview | Status tiles (server, searches, typical search time, GPU memory, VLM check), security notices, charts for search time, API calls, GPU memory and GPU/CPU load, loaded models, running operations. Every chart has a table view, hover values and keyboard arrows |
| Searches | Per verification mode: count, failures, **unchecked** results (the VLM check was asked for but the VLM service failed), empty results, median/95th percentile/slowest time. Average time of each step (query embedding, vector search, picture reading, object check, VLM check). The latest 100 searches |
| Indexing | Running jobs, indexed archives (files, rows, faces, hours of footage, size on disk), finished jobs, and per file how the time was spent (reading video, GPU, faces, saving) and how many pictures were skipped as unchanged |
| Configuration | The settings that are safe to change at run time, grouped, with the value from the environment next to each. Actions: load or free models, clear caches |
| Users | Users and roles, and the audit log (administrators only) |
| Account | Change your password |

Time ranges: last hour, 6 hours, 24 hours, 7 days, 30 days. The page refreshes every 10 seconds.

## Roles and security

* **admin**: everything, including settings, actions, users and the audit log. **viewer**: read-only.
* Passwords are stored as scrypt hashes. The session is a signed cookie (HttpOnly, SameSite=Strict, `Secure` when the page
  is served over HTTPS); changes also need a per-session token, and a request from another site is refused.
* Six failed sign-ins within ten minutes lock that address, and that user name, for the rest of the window.
* Changing a password, or a user's role, signs that user out everywhere.
* Sign-ins, failed sign-ins, setting changes, actions and user changes are in the audit log (the API token is never written to it).
* The page loads no outside scripts, fonts or images; a strict content-security policy blocks inline scripts.
* **Use HTTPS.** The server speaks plain HTTP, so without a TLS reverse proxy the password and the API token cross the
  network in clear text. The overview warns while the page is not served over HTTPS. Example for nginx:

```
server {
    listen 443 ssl;
    server_name ai-search.example.com;
    ssl_certificate     /etc/ssl/ai-search.crt;
    ssl_certificate_key /etc/ssl/ai-search.key;
    client_max_body_size 50m;
    location / {
        proxy_pass http://127.0.0.1:9541;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_read_timeout 1200s;
    }
}
```

## Configuration

Changes apply at once, except those marked *restart needed*. They are written to `config-overrides.json` in the
dashboard folder and **win over the environment** from then on; **reset** next to a setting returns it to the
environment's value. The API token can be set or removed here (clients must then send the same token). Several changes are
saved together or not at all, and a value outside the allowed range is refused with the reason.

## Settings of the dashboard itself (environment)

| Variable | Default | |
|---|---|---|
| `AI_SEARCH_DASHBOARD` | `true` | `false` switches the dashboard off completely |
| `AI_SEARCH_DASHBOARD_DIR` | next to the database | users, session key, statistics, saved settings |
| `AI_SEARCH_DASHBOARD_USER`, `_PASSWORD` | `admin`, generated | first administrator, used only while there are no users |
| `AI_SEARCH_DASHBOARD_SESSION_HOURS` | `12` | length of a sign-in |
| `AI_SEARCH_DASHBOARD_RETENTION_DAYS` | `30` | how long statistics and the audit log are kept |
| `AI_SEARCH_DASHBOARD_LOG_QUERIES` | `false` | keep the text of searches. Off by default because a query can name a person; the list then shows only the length |
| `AI_SEARCH_DASHBOARD_SECURE_COOKIE` | `auto` | `true` forces the Secure flag (HTTPS proxy that does not send `X-Forwarded-Proto`) |

## Files in the dashboard folder

`users.json` (hashes), `session.key` (deleting it signs everybody out), `stats.db` (SQLite statistics and audit log),
`config-overrides.json` (**contains the API token in clear text** when one was set here: protect the folder like the
environment file). Back them up with the index volume.

## Limits

* Statistics are best effort: they are written by a background thread and dropped if it falls behind.
* One server process is assumed (the shipped images and scripts run one).
* GPU figures come from `nvidia-smi`; without it the GPU tiles and charts say so.
