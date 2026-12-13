# OnlyWheels Azure VM hosting runbook

Last updated: 2026-12-13

This runbook records the OnlyWheels university-demo deployment and its day-to-day operations. It is a test/demo environment, not a live shop. **Do not put passwords, API keys, signing secrets, private keys, or customer data in this file or in Git.**

## Current deployment

- Domain: `onlywheels.tech` and `www.onlywheels.tech`, registered at Name.com.
- Hosting: Azure for Students VM `onlywheels-demo`, resource group `rg-onlywheels-demo`, Austria East, `Standard_B2as_v2`, Ubuntu 24.04.
- Web entry: Caddy on the VM terminates HTTPS and proxies to the Docker Compose Nginx service on `127.0.0.1:8080`.
- Application: Docker Compose services `nginx`, `web`, `worker`, `beat`, `postgres`, and `redis`.
- Persistent Compose volumes: PostgreSQL data, uploaded media, and private invoices. The uploaded car and wheel GLBs live in media storage, not Git.
- Health check: `https://onlywheels.tech/api/v1/health/` returned `{"status":"ok"}`.

### Integration status

| Area | Status |
|---|---|
| Azure FLUX / AI Studio | Configured and reported working. Keep app quotas as estimates, and use Azure budgets/alerts as separate cost monitoring. |
| Vehicle fitment | Wheel-Size API key configured on the VM; production vehicle lookup now includes the Dacia data. API-sourced data is cached in the production database. |
| 3D showroom | Working. Dacia Duster car GLB and wheel GLB were uploaded through Django Admin. The car uses manual wheel anchors. |
| Stripe | Stripe Sandbox checkout and webhook were tested successfully; the order reached the confirmed state. No live payments are intended. |
| Email | Resend is configured on the VM. The domain was **verified on 2026-12-13**, and password-reset and post-order emails were confirmed delivered. No API key or recipient details are stored in this runbook. |

## Architecture and important deployment details

```text
Browser
  -> onlywheels.tech / www.onlywheels.tech
  -> Caddy (host HTTPS, reverse proxy to 127.0.0.1:8080)
  -> Nginx container
       -> React frontend
       -> Django web container for /api, /admin, and /static
       -> shared media volume for /media
  -> PostgreSQL and Redis on the private Compose network
  -> Celery worker and beat for background tasks
```

- Name.com DNS has a root A record to the Azure VM and a `www` CNAME to the root domain. Resend adds separate records; do not replace the website A/CNAME records.
- `HTTP_PORT=8080` is intentional: Caddy owns the host's public HTTP/HTTPS ports and proxies to Nginx on 8080.
- Recreating `web` changes its Docker IP. Recreate `nginx` at the same time so its upstream does not remain pointed at the old address.
- The production CSP must allow `blob:` under `connect-src` so Three.js can load textures embedded in GLB models. This is configured in `infra/nginx/default.conf` and `frontend/public/_headers`. A browser hard refresh was needed after deployment to pick up the corrected policy.
- Local development data and uploads do not automatically transfer to the VM. Production PostgreSQL and media are separate.

## Deploying an application update

Push the intended changes to the repository first. Then SSH to the VM and run from `~/onlywheels`:

```bash
cd ~/onlywheels
git pull --ff-only
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --build
```

Check that the stack is healthy:

```bash
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod ps
curl -fsS https://onlywheels.tech/api/v1/health/
```

View service logs when diagnosing a problem:

```bash
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod logs --tail=100 web worker beat nginx
```

For an environment-only change, edit the VM's `infra/.env.prod` and recreate the services so they reload it:

```bash
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --force-recreate web worker beat nginx
```

For a frontend/Nginx configuration-only change:

```bash
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --build nginx
```

If HTTPS or proxying fails, check the host's Caddy service and logs:

```bash
sudo systemctl status caddy
sudo journalctl -u caddy -n 100 --no-pager
```

The production Compose file runs Django migrations when `web` starts. Run `seed_demo` only when intentionally restoring demo data; do not treat it as a routine deployment command.

## Secrets and service configuration

- The real production environment file is VM-only: `~/onlywheels/infra/.env.prod`. Keep it out of Git and do not paste its contents into chat or screenshots.
- `infra/.env.prod.example` is a template, not the live configuration. It contains example values that must not be copied blindly.
- Keep credentials only in the environment file or provider secret manager. If a key is exposed in chat, logs, or a commit, revoke/rotate it and update the VM.
- After rotating a key or changing an environment variable, recreate the backend services (and Nginx as noted above).
- Never use `docker compose down -v` for routine maintenance: `-v` deletes named volumes, including the database and uploaded media.

### AI Studio

The VM uses the Azure FLUX provider. Its private settings include the provider, FLUX endpoint/deployment, Azure API key, and app-level daily quota/budget. Keep those values private. The app budget is an estimate, **not** a hard Azure spending cap; monitor Azure cost management and set budget alerts.

### Stripe Sandbox

The intended configuration is test-only:

- `PAYMENT_PROVIDER=stripe`
- `STRIPE_SECRET_KEY` is a Stripe test key.
- `STRIPE_WEBHOOK_SECRET` is from the active **Sandbox** webhook destination, not a Stripe CLI listener.
- Endpoint: `https://onlywheels.tech/api/v1/payments/webhook/stripe/`
- The endpoint listens for `checkout.session.completed`, `checkout.session.async_payment_succeeded`, and `checkout.session.expired`. Add `checkout.session.async_payment_failed` if testing delayed-payment failures.

For a future test, complete checkout with a Stripe test card and verify both that the order becomes paid/confirmed and that Stripe reports a successful webhook delivery. A browser redirect alone is not proof of payment. Keep the Stripe account in Sandbox; do not switch to live keys for this university demo.

### Clearly marked demo invoices (Stripe Sandbox only)

After deploying the code that permits test-mode demo invoices, set these values in the VM-only
`~/onlywheels/infra/.env.prod`:

```dotenv
SMARTBILL_ENABLED=False
SMARTBILL_DEMO=True
```

Keep `PAYMENT_PROVIDER=stripe` and a `STRIPE_SECRET_KEY` beginning with `sk_test_`. Production refuses to start
with demo invoices enabled alongside SmartBill issuance, a non-Stripe payment provider, or a non-test Stripe key.
The generated PDF carries a prominent `DEMO` watermark and a Romanian non-fiscal warning; no request is sent to
SmartBill or ANAF. It is for the university Sandbox demonstration only and must not be used as an accounting document.

Recreate Django and Celery after changing the environment:

```bash
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --force-recreate web worker beat
```

New paid Sandbox orders will receive a demo PDF automatically. To issue one for an existing failed order, use Django
Admin's **Retry pending/failed invoice** action. When switching to real SmartBill invoicing later, set
`SMARTBILL_DEMO=False` and only enable SmartBill after merchant/accountant approval.

### Resend email

1. The Resend domain `onlywheels.tech` was verified on 2026-12-13. No further DNS change should be needed unless Resend reports a specific missing record.
2. Create a Resend API key with sending access and keep it private.
3. Set these values in the VM's `infra/.env.prod`, using one `EMAIL_BACKEND` entry:

   ```dotenv
   EMAIL_BACKEND=anymail.backends.resend.EmailBackend
   RESEND_API_KEY=<private Resend API key>
   DEFAULT_FROM_EMAIL=OnlyWheels <no-reply@onlywheels.tech>
   ```

4. Recreate `web`, `worker`, `beat`, and `nginx` so both Django and Celery use the settings.
5. Trigger a **new** order email or password-reset email and check the recipient inbox/spam folder and Resend logs. An email logged by Django's console backend is not delivered, and old orders are not automatically emailed again when the provider changes.

Receiving email is not required for transactional sending; leave Resend's receiving option off unless inbound email is deliberately configured.

## Post-walkthrough follow-up

The public website was walked through on 2026-12-13. The checks confirmed the health endpoint, homepage, catalog and
search, Dacia fitment selection, product details, fitting directory, cart, legal pages, and both showroom modes.
The Dacia car rendered with its texture. No account, order, AI generation, payment, or email was submitted during
that walkthrough; email was configured and tested separately afterward.

Prioritized remaining work:

1. [x] **Configure and verify email delivery.** Resend sending is configured on the VM; password-reset and post-order
   emails were confirmed delivered. Keep the API key private and check Resend logs if delivery issues recur.
2. [ ] **Finish authenticated acceptance checks with a dedicated test account.** Verify sign-up/login/logout, garage
   and orders pages, and favorites/cart. If repeating AI image generation, monitor Azure cost/budget first. Stripe
   Sandbox checkout and webhook were already tested successfully; no live payment credentials are intended.
3. [ ] **Recheck guest-auth rate limiting.** During rapid direct page loads, unauthenticated requests to
   `/api/v1/auth/me/` and `/api/v1/auth/refresh/` returned `401`; repeated loads later produced `429` responses.
   The pages still rendered, and the `429` endpoint was not captured, so this may have been caused by the walkthrough
   hitting the configured `auth: 10/min` throttle. Re-test normal in-app navigation after the limit resets and inspect
   server logs before changing auth behavior or throttle settings.
4. [ ] **Replace demo-facing contact and legal placeholders before any real public launch.** The Contact page still shows
   an `@onlywheels.ro` address and placeholder-looking phone/address details; terms, privacy, and cookie pages identify
   themselves as draft demo text. Keep the demo disclaimer, and have real company/contact/legal details reviewed
   before accepting real customers.
5. [ ] **Optional cleanup:** the showroom currently logs a non-blocking Three.js `THREE.Clock` deprecation warning.

## 3D assets and vehicle data

- The Dacia Duster GLB is registered under **Catalog → 3D car models** and linked to the Dacia Duster vehicle model. Its nose is `+X`, length is approximately `4.341 m`, and it uses manual wheel anchors.
- The manual anchors are stored in the production car-model record. Automatic detection may still display “Needs wheel positions”; that status describes automatic detection, not whether the manual override works.
- The centered wheel GLB is attached to a product's **3D model** inline in Django Admin. The model file is uploaded to the server's media volume; uploading it does not add it to Git.
- Keep the required attribution in the product description. The downloaded wheel model is credited to UnforgettableName under CC BY 4.0; the Dacia model is credited to solid3DDD under CC BY 4.0.
- Wheel-Size vehicle data and 3D model files are separate: the API provides fitment data, while the car and wheel GLBs are uploaded assets.

## Backups, updates, and cost control

Before risky upgrades or data changes, make a private PostgreSQL dump:

```bash
umask 077
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod exec -T postgres \
  pg_dump -U onlywheels -d onlywheels > "$HOME/onlywheels-$(date +%F).sql"
```

The database dump does **not** include uploaded media. Back up the Compose `media` volume separately, or keep recoverable copies of the GLBs and re-upload them if needed. Store backups somewhere other than the VM and test restoration before relying on them.

In Azure, deallocate the VM when it is not needed for the demo to reduce compute charges. Disks and other retained resources may still incur costs. Azure budget alerts are notifications, not a spending cap; review actual costs and resource status in the Azure portal.

## Related project documentation

- [Deployment architecture and Compose services](./DEPLOYMENT.md)
- [Development setup and integration configuration](./SETUP.md)
- [Project structure](./PROJECT_STRUCTURE.md)
