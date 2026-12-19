# Password-protected Kochi demo

Use Render Web Service with Docker, repository root, `./Dockerfile`, the Free instance and manual deploys. Keep Docker Command and Pre-Deploy Command empty. Set the health check path to `/healthz`.

Set these environment variables in Render.

| Key | Value |
| --- | --- |
| PORT | 8080 |
| TRANSIT_MODEL | offline |
| TRANSIT_RETENTION_TICKS | 240 |
| TRANSIT_DEMO_PASSWORD | Generate a unique random password of at least 24 printable ASCII characters without spaces. Save it in a password manager. |

Render supplies RENDER and RENDER_EXTERNAL_HOSTNAME. Leave those unchanged. Only the assigned onrender.com hostname is supported. Missing or invalid hosted settings prevent startup. No API keys are needed.

Use the HTTPS service URL and sign in as `demo`. Every visitor with the password can read reports and operate the same simulation. Keep the password private. Close the private browsing window after use to clear cached HTTP Basic credentials. Rotate the password in Render and redeploy to revoke access. This is a single-user synthetic demo. Never enter sensitive data.

Verify that /healthz returns a small status response, an anonymous request to /api/state requires login, and signing in loads the dashboard. Free instance storage is temporary. Restarts can reset reports and simulation state. Retention applies to selected payloads and history, not the entire database.
