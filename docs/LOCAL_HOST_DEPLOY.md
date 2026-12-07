# Hosting OnlyWheels on a Windows Laptop (Docker Compose + Cloudflare Tunnel)

This guide documents how OnlyWheels was pulled, configured, and deployed in production mode on this Windows 11 laptop (`d:\Projects\OnlyWheelz`), exposing the full stack locally and publicly over HTTPS without opening router ports or paying for a server.

For the general repository deployment guide, see [DEPLOYMENT.md](DEPLOYMENT.md). For local development without Docker production images, see [SETUP.md](SETUP.md) and [QUICKSTART.md](../QUICKSTART.md).

---

## 1. Architecture & Running Services

The production stack runs inside Docker Desktop (WSL2 backend) using [`infra/docker-compose.prod.yml`](../infra/docker-compose.prod.yml) and [`infra/nginx/default.conf`](../infra/nginx/default.conf):

```mermaid
flowchart LR
  User["Browser / External Device"] -->|HTTPS| CF["Cloudflare Edge"]
  CF -->|Cloudflare Tunnel| Tunnel["cloudflared-quick / cloudflared"]
  Local["Host Browser (http://localhost)"] --> Nginx
  Tunnel -->|"http://nginx:80"| Nginx["nginx (:80)"]
  Nginx -->|"/ (SPA + Service Worker)"| Static["React/Vite dist/"]
  Nginx -->|"/api/ /admin/ /static/"| Web["web (gunicorn + Django :8000)"]
  Nginx -->|"/media/"| Media["media volume (read-only)"]
  Web --> PG["postgres:16-alpine"]
  Web --> Redis["redis:7-alpine"]
  Worker["worker (Celery)"] --> Redis
  Worker --> PG
  Beat["beat (Celery Beat)"] --> Redis
```

| Service | Image | Purpose |
|---|---|---|
| `postgres` | `postgres:16-alpine` | Primary PostgreSQL 16 database (`postgres-data` volume) |
| `redis` | `redis:7-alpine` | Celery broker (db 0) and Django cache (db 1) |
| `web` | `onlywheels-api` (`infra/docker/backend.Dockerfile`) | Runs `migrate --noinput` on start, then Gunicorn (3 workers) serving Django (`config.settings.prod`) + WhiteNoise static files |
| `worker` | `onlywheels-api` | Celery worker for async tasks (emails, order expiry, invoices) |
| `beat` | `onlywheels-api` | Celery Beat scheduler (run exactly 1 instance) |
| `nginx` | `infra-nginx` (`infra/docker/frontend.Dockerfile`) | Serves the built React SPA (`pnpm build`) on host port `80`, serves `/media/`, and proxies `/api/`, `/admin/`, `/static/` to `web:8000` |
| `cloudflared-quick` | `cloudflare/cloudflared:latest` | Optional `--profile quick-tunnel`: creates a free public `https://*.trycloudflare.com` tunnel pointing to `http://nginx:80` |
| `cloudflared` | `cloudflare/cloudflared:latest` | Optional `--profile tunnel`: connects a permanent custom domain via `CLOUDFLARE_TUNNEL_TOKEN` |

---

## 2. Machine Prerequisites

### Production Host (Docker)
- **WSL2 + Docker Desktop** (installed with Administrator privileges, followed by a system reboot):
  ```powershell
  wsl --install
  winget install --id Docker.DockerDesktop -e --accept-package-agreements --accept-source-agreements
  ```
- Verified versions on this host:
  - Docker `29.10.1`
  - Docker Compose `v5.8.1`
  - WSL default distro: `docker-desktop` (WSL2)

### User-Space Dev Tools (for local CLI & non-Docker dev)
Installed into user space (`%LOCALAPPDATA%\Programs\...`) and added to the User `Path`:
- `uv` `0.13.13` (managing Python `3.12.16` in `backend/.venv`)
- MinGit `2.56.1.windows.2`
- Node.js `v22.23.5` + Corepack `pnpm` (`10.34.8` in `frontend`)
- PostgreSQL `16.13` binaries (local non-Docker data dir in `%LOCALAPPDATA%\OnlyWheels\pgdata`)

---

## 3. Repository Changes Made for Tunnel Support

Three tracked files were updated in the workspace:

1. [`.gitignore`](../.gitignore) — added `host-credentials.txt` under `# Secrets / local config` so generated credentials cannot be committed.
2. [`infra/docker-compose.prod.yml`](../infra/docker-compose.prod.yml) — added two profiled tunnel services:
   - `cloudflared` (`profiles: ["tunnel"]`) using `--token ${CLOUDFLARE_TUNNEL_TOKEN:-}`
   - `cloudflared-quick` (`profiles: ["quick-tunnel"]`) using `--url http://nginx:80`
   - *Note:* `${CLOUDFLARE_TUNNEL_TOKEN:-}` (rather than `:?`) is used because Docker Compose interpolates all services in the file even when their profile is inactive.
3. [`infra/.env.prod.example`](../infra/.env.prod.example) — added `CLOUDFLARE_TUNNEL_TOKEN=`.

All secret/environment files (`host-credentials.txt`, `infra/.env.prod`, `backend/.env`, `frontend/.env.local`) remain gitignored.

---

## 4. Secrets & Environment Configuration

### Generated Credentials (`host-credentials.txt`)
Cryptographically generated credentials were written to the gitignored `host-credentials.txt` at the repo root:
- `POSTGRES_PASSWORD` — 32-character alphanumeric string (`A-Za-z0-9` only, because it is interpolated into `DATABASE_URL`)
- `DJANGO_SECRET_KEY` — 64-character URL-safe key (`secrets.token_urlsafe(48)`)
- `DJANGO_ADMIN_EMAIL` — `admin@onlywheels.local`
- `DJANGO_ADMIN_PASSWORD` — 24-character alphanumeric password
- `PUBLIC_URL` — active `https://*.trycloudflare.com` URL

### Production Environment (`infra/.env.prod`)
Created from [`infra/.env.prod.example`](../infra/.env.prod.example) (saved as UTF-8 without BOM and LF line endings):

- **Database & Security:** `POSTGRES_PASSWORD`, `DJANGO_SECRET_KEY`, `HTTP_PORT=80`
- **Host / Origins (Quick Tunnel default domain):**
  - `DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,.trycloudflare.com`
  - `FRONTEND_URL=https://<your-quick-tunnel>.trycloudflare.com`
  - `CORS_ALLOWED_ORIGINS=https://<your-quick-tunnel>.trycloudflare.com,http://localhost`
  - `CSRF_TRUSTED_ORIGINS=https://<your-quick-tunnel>.trycloudflare.com,https://*.trycloudflare.com,http://localhost`
  - `DJANGO_SECURE_SSL_REDIRECT=False` (Cloudflare terminates TLS at the edge and forwards `X-Forwarded-Proto: https`, while keeping `http://localhost` working locally)
- **Payments & Email (no live third-party keys yet):**
  - `PAYMENT_PROVIDER=stripe` (required by `config/settings/prod.py`, which rejects `fake`; `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET` left blank until keys are added)
  - `SMARTBILL_ENABLED=False`
  - `EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend` (emails print to `web`/`worker` logs until `RESEND_API_KEY` is configured)

---

## 5. Deployment Sequence Executed

From `d:\Projects\OnlyWheelz`:

1. **Build and start the stack with the free quick tunnel:**
   ```powershell
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile quick-tunnel up -d --build
   ```

2. **Wait for migrations & Gunicorn readiness:**
   Polled `http://localhost/api/v1/health/` until it returned HTTP `200` (`{"status":"ok"}`).

3. **Create the Django admin superuser & seed demo catalog data:**
   ```powershell
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod exec -T `
     -e DJANGO_SUPERUSER_EMAIL=admin@onlywheels.local `
     -e DJANGO_SUPERUSER_PASSWORD=<from-host-credentials.txt> `
     web python manage.py createsuperuser --noinput

   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod exec -T web python manage.py seed_demo
   ```
   `seed_demo` populated 13 vehicle generations, 14 products with 37 variants, 4 partner garages, and vouchers `BINEAIVENIT10` and `ROTI100`.

4. **Read the generated quick-tunnel URL & sync `.env.prod`:**
   ```powershell
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile quick-tunnel logs --no-color cloudflared-quick
   ```
   Updated `FRONTEND_URL`, `CORS_ALLOWED_ORIGINS`, and `CSRF_TRUSTED_ORIGINS` in `infra/.env.prod` to match the active `https://*.trycloudflare.com` URL.

5. **Reload backend services without changing the quick-tunnel URL:**
   ```powershell
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --no-deps --force-recreate web worker beat
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod exec -T nginx nginx -s reload
   ```
   > **Why `nginx -s reload` is required after recreating `web`:** `nginx` resolves `upstream django { server web:8000; }` to `web`'s internal Docker IP at startup. Recreating `web` gives it a new IP, so `nginx` returns `502 Bad Gateway` until reloaded. Using `nginx -s reload` refreshes the upstream IP without recreating `cloudflared-quick` (preserving the tunnel URL).

---

## 6. Verification Checklist

Confirmed after the final reload:
- All 7 containers `Up` (`postgres` healthy, `redis`, `web`, `worker`, `beat`, `nginx`, `cloudflared-quick`)
- `GET /` → HTTP `200` (both `http://localhost/` and `https://*.trycloudflare.com/`)
- `GET /api/v1/health/` → HTTP `200` (`{"status":"ok"}`)
- `GET /api/v1/catalog/products/` → HTTP `200` (`count: 14`)
- `GET /admin/login/` → HTTP `200`
- `git status --short` → `host-credentials.txt` and `infra/.env.prod` do not appear (properly ignored)

---

## 7. Day-to-Day Operations (PowerShell)

Run all commands from `d:\Projects\OnlyWheelz`:

| Action | Command |
|---|---|
| Check container status | `docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile quick-tunnel ps` |
| View live logs | `docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod logs -f web worker nginx` |
| Get current quick-tunnel URL | `docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile quick-tunnel logs cloudflared-quick \| Select-String "trycloudflare.com"` |
| Pull code updates & redeploy | `git pull; docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile quick-tunnel up -d --build` |
| Backup PostgreSQL database | `docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod exec -T postgres pg_dump -U onlywheels onlywheels > backup.sql` |
| Stop stack (keeps DB & media volumes) | `docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile quick-tunnel down` |

### Laptop Hosting Tips
- **Prevent Windows sleep:** In **Settings → System → Power & battery → Screen, sleep, & hibernate timeouts**, set sleep to **Never** while plugged in so the tunnel stays reachable.
- **Quick-tunnel URL changes on restart:** Every time `cloudflared-quick` is recreated or Docker Desktop restarts with a fresh tunnel session, Cloudflare assigns a new random `*.trycloudflare.com` hostname. Check the `cloudflared-quick` logs for the new URL and update `FRONTEND_URL` / `CORS_ALLOWED_ORIGINS` / `CSRF_TRUSTED_ORIGINS` in `infra/.env.prod` if needed (then recreate `web`/`worker`/`beat` + reload `nginx`).

---

## 8. Upgrading to a Permanent Free Custom Domain

Once your **GitHub Student Developer Pack** (https://education.github.com/pack) is approved:

1. **Claim a free 1-year domain** (e.g., `onlywheels.me` via Namecheap or `.tech`/`.live` via Name.com).
2. **Add the domain to Cloudflare** (free plan) and update your domain's nameservers at the registrar to Cloudflare's nameservers.
3. **Create a Tunnel in Cloudflare Zero Trust:**
   - Go to **Cloudflare Zero Trust → Networks → Tunnels → Create a tunnel → Cloudflared**.
   - Add a **Public Hostname** for your domain (e.g., `onlywheels.me`) pointing to service `HTTP` → `nginx:80`.
   - Copy the tunnel token.
4. **Update `infra/.env.prod`:**
   ```dotenv
   DJANGO_ALLOWED_HOSTS=onlywheels.me,www.onlywheels.me,localhost,127.0.0.1
   FRONTEND_URL=https://onlywheels.me
   CORS_ALLOWED_ORIGINS=https://onlywheels.me
   CSRF_TRUSTED_ORIGINS=https://onlywheels.me
   DJANGO_SECURE_SSL_REDIRECT=True
   CLOUDFLARE_TUNNEL_TOKEN=<paste-your-cloudflare-tunnel-token>
   ```
5. **Switch from `quick-tunnel` to `tunnel`:**
   ```powershell
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile quick-tunnel rm -sf cloudflared-quick
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod --profile tunnel up -d --force-recreate web worker beat
   docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod exec -T nginx nginx -s reload
   ```
