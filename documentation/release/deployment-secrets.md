# Deployment secret handoff

Set these values in the hosting dashboards or GitHub Actions secret store. Do not commit them or paste their values into issues/chat.

## Render environment

Required:

- `DATABASE_URL` — pooled Neon URL using the `postgresql+psycopg://` scheme.
- `MIGRATION_DATABASE_URL` — direct Neon URL using the `postgresql+psycopg://` scheme.
- `ALLOWED_ORIGINS` — JSON array containing the exact Vercel origin, with no trailing slash.
- `JWT_SECRET` — generated secret of at least 48 characters.
- `MAIL_ENCRYPTION_KEY` — generated Fernet key.
- `DOCUMENT_ENCRYPTION_KEY` — generated Fernet key.

Required values already defined by `render.yaml`:

- `APP_ENV=production`
- `COOKIE_SECURE=true`
- `PYTHON_VERSION=3.13.12`

## Vercel environment

- `VITE_API_BASE_URL` — public Render API origin only, for example `https://api.example.onrender.com`.

Never place database URLs, JWT secrets, mail keys, document keys, Neo4j credentials, or Gemini keys in Vercel `VITE_*` variables; Vite embeds them into browser assets.

## GitHub Actions secrets

- `RENDER_DEPLOY_HOOK_URL`
- `VERCEL_DEPLOY_HOOK_URL`

The guarded deploy workflow performs build/static checks first and triggers hooks only when configured. The smoke workflow takes deployed URLs as manual inputs and does not require application credentials.

## Not yet enabled

`NEO4J_*`, `GEMINI_API_KEY`, and external mail-provider credentials are not currently consumed by application code. Adding those secrets alone does not enable graph, Gemini, or external email functionality.
