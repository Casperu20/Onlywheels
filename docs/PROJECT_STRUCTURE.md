# OnlyWheels – Project Structure

> Folder layout for the OnlyWheels monorepo, derived from [ARCHITECTURE.md](architecture/ARCHITECTURE.md)
> and the homepage prototype in [prototype/index.html](prototype/index.html).
> Stack: **React 19 + TypeScript + Vite (PWA → Android via Capacitor)** on the frontend,
> **Python 3.12 + Django 5 + DRF + Celery** on the backend, **PostgreSQL / Redis / S3** for data.
>
> **Section 0** shows what exists in the repository today. Sections 1–7 are the **target layout** for the whole
> roadmap; folders that don't exist yet are listed in [§0.3](#03-target-items-not-created-yet).

---

## 0. Current repository (as built)

### 0.1 Frontend (`frontend/`)

```
src/
├── main.tsx                       # Mounts providers + router, Sentry, stale-chunk reload, native SW cleanup + deep links
├── app/
│   ├── router.tsx                 # All routes (React Router 7), pages lazy-loaded, protected routes under <RequireAuth>
│   ├── providers.tsx              # TanStack Query, toasts (sonner), devtools (dev only, lazy)
│   └── layout/                    # RootLayout, Header, MobileNav, Footer, Logo,
│                                  # LanguageSwitcher, navigation.ts (menu items)
├── routes/                        # Pages: Home, Catalog, Product, Cart, Checkout, OrderPages (orders,
│                                  # order detail, success, fake pay, fitting), Auth, Account, AccountSubPages
│                                  # (garage, favorites, profile & addresses), InfoPages (legal: terms, privacy,
│                                  # cookies; contact), AIStudioPage, ErrorPages
├── features/                      # Each: api.ts (types + calls), hooks, components/, index.ts
│   ├── auth/                      # Web cookie + native Bearer auth API, Login/Register/Reset forms, GoogleButton
│   │                              # (hidden on native), RequireAuth, useMe, PrivacySection (GDPR export + delete)
│   ├── vehicle/                   # Make→model→generation selector, FindWheelsPanel, ActiveVehicleBar, garage hooks
│   ├── catalog/                   # Filters (URL <-> API, mobile filter sheet), ProductCard/Grid/Photo, WheelVisual,
│   │                              # FitmentBadge, OpenAPI-derived catalog types
│   ├── favorites/                 # Heart button, favorites hooks
│   ├── cart/                      # Guest store (localStorage / test memory fallback), server cart hooks, integer
│   │                              # minor-unit (`bani`) totals, bulk merge after login
│   ├── checkout/                  # Quote (preview), create order (card / COD / pay-at-garage), zod schema, addresses
│   ├── garages/                   # Garage cards, garage + date + slot picker
│   ├── orders/                    # Orders API (invoice PDF + AWB tracking), status badges, totals table
│   ├── reviews/                   # Reviews list + form, stars
│   ├── showroom3d/                # Wheel/car API, procedural fallback wheel, car geometry, lazy R3F + Draco scenes
│   └── ai-studio/                 # AI studio API + hooks (jobs, polling, retry, private image blobs)
├── api/                           # http.ts (axios: single-flight CSRF, cookie/Bearer auth, coalesced 401 refresh),
│                                  # errors.ts, queryClient.ts, generated/ (Orval OpenAPI models, hooks & MSW mocks)
├── components/                    # FormField, PageLoader, ui/ (button, input, label, native-select, skeleton)
├── lib/                           # format.ts (RON + integer `bani` math), chunkReload.ts, useLocale.ts, utils.ts,
│                                  # sentry.ts, native/ (auth-storage.ts Keystore cache, deep-links.ts checkout routing,
│                                  # camera, share, push, storage)
├── i18n/                          # i18next setup + locales/ro|en/common.json
├── styles/globals.css             # Tailwind 4 + brand tokens from the prototype
└── types/google.d.ts              # Google Identity Services typings
scripts/                           # check-android-env.mjs (VITE_API_URL HTTPS preflight), android-build.mjs (Capacitor
                                   # web build without Service Worker + cross-platform Gradle wrapper)
android/                           # Capacitor 8 Android project (`ro.onlywheels.app`, splash/icons, deep-link manifest)
tests/unit/                        # 20 Vitest suites (145 tests): auth, native-auth, native-deep-links, GoogleButton,
                                   # android-config, catalog, cart, checkout, orders (invoice/shipment), showroom3d,
                                   # WheelViewer, AIStudioPage, Header, PrivacySection, chunkReload
public/                            # Brand logos/marks (.webp/.png), favicons, PWA icons (pwa-192/512, maskable,
                                   # apple-touch-icon), _redirects + _headers (Cloudflare Pages: SPA routing, CSP)
capacitor.config.json              # Capacitor 8 Android config (`ro.onlywheels.app`, HTTPS scheme, no mixed content)
vite.config.ts                     # React, Tailwind, Draco decoder, vite-plugin-pwa (disabled on CAPACITOR_BUILD=1)
```

### 0.2 Backend (`backend/`)

```
config/                # settings/{base,dev,prod,test}.py (base: logging, Sentry, CSP, storage switches;
                       # prod: security headers, WhiteNoise), urls.py, celery.py (Beat: expire orders, tracking, AI cleanup)
apps/
├── core/              # TimeStampedModel (UUID), error format, pagination, health + csrf, seed_demo
├── accounts/          # User (email), Address, web cookie JWT + native Bearer JWT (`/auth/native/*`), active-user
│                      # refresh validation, Google login, password reset, GDPR export (me/export) + delete (me/delete)
├── vehicles/          # Make/Model/Generation, UserVehicle, seed_vehicles, wheelsize.py + tasks.py (read-through +
│                      # stale-while-revalidate Celery sync, atomic bulk make reconciliation)
├── fitment/           # FitmentSpec, normalize.py, declarative FitmentRule engine in services.py (Python + SQL Q)
├── catalog/           # Brand, Category, Product, ProductVariant, Model3D and CarModel3D (showroom GLBs),
│                      # wheel-anchor detection, deterministic filters, selectors, seed_catalog, search_index.py
├── inventory/         # StockItem (quantity, reserved), CSV import in admin
├── pricing/           # Voucher (`reserved_count` + `used_count` lifecycle), validation/discount, seed_vouchers
├── cart/              # Cart, CartItem, atomic bulk merge
├── garages/           # Garage (hours, capacity, fitting price, partner users), slots API, seed_garages
├── appointments/      # Appointment, slot calculation/holding, late-payment capacity guard, partner-restricted admin
├── orders/            # Order (`card_online`, `cash_on_delivery`, `pay_at_garage`), OrderItem, OrderStatusChange,
│                      # services.py (lifecycle + scoped reservation expiry), expire_orders
├── payments/          # Payment, WebhookEvent, providers/ (fake, stripe, netopia), payment webhooks
├── notifications/     # Email tasks (order paid/status, garage booking), push.py stub
├── reviews/           # Favorite, Review (moderation), urls/{favorites,reviews}.py
├── shipping/          # Shipment, AWB/label/tracking tasks, carrier providers (demo, Sameday, FAN Courier)
├── invoicing/         # Invoice, SmartBill + demo PDF providers, private PDF streaming
└── ai_studio/         # AIGeneration, quota + daily budget, EXIF-stripping private storage, providers (Replicate, fal)
templates/emails/      # password_reset, order_confirmation, order_status, garage_booking (.txt, ro + en)
tests/                 # factories.py, test_health.py, test_seed.py (+ tests/ inside each app – 399 tests total)
conftest.py            # api_client, user, auth_client fixtures
.dockerignore
```

Other top-level items:

```
infra/
├── docker-compose.yml          # Development: PostgreSQL only (optional)
├── docker-compose.prod.yml     # Production on one server: postgres, redis, web, worker, beat, nginx
├── .env.prod.example           # Values for the production compose file
├── docker/backend.Dockerfile   # Django image (web = gunicorn, worker/beat = celery), static files baked in
├── docker/frontend.Dockerfile  # Builds the SPA, serves it with nginx
└── nginx/default.conf          # SPA + proxy /api /admin /static to Django, /media from a volume, headers
.github/workflows/ci.yml        # Backend (PostgreSQL service), frontend, Docker build
```

`docs/` (architecture, prototype, [SETUP](SETUP.md), [ANDROID](ANDROID.md), [API conventions](api/CONVENTIONS.md),
[DEPLOYMENT](DEPLOYMENT.md), [VM hosting runbook](VM_HOSTING_RUNBOOK.md), [ROADMAP](ROADMAP.md)),
`.gitignore`, `.dockerignore`, `.editorconfig`, `.gitattributes`, `QUICKSTART.md`, `README.md`.

### 0.3 Target items not created yet

| Item | When |
|---|---|
| Top-level `scripts/`, Redis/MinIO/Mailpit in the development compose file | When the team develops with full Docker services (`frontend/scripts/` exists for Android builds) |
| `features/home`, `features/fitting`, `features/account` as separate folders | Not needed: home/fitting/account are pages in `routes/` |
| Separate `search/` app | Replaced by `catalog/search_index.py` |
| `lib/analytics.ts` (PostHog), `tests/e2e/` (Playwright) | Before going live |
| `docs/adr/` | Decisions are recorded in [ARCHITECTURE.md §13](architecture/ARCHITECTURE.md#13-implementation-status-as-built) |

---

## 1. Top level

```
onlywheels/
├── frontend/            # Customer app: React + Vite PWA, later wrapped as Android app (Capacitor)
├── backend/             # Django monolith: REST API, Django Admin back-office, Celery workers
├── infra/               # Docker Compose for local dev, Dockerfiles, Nginx, deployment config
├── docs/                # Architecture, diagrams, API notes, the HTML prototype
├── scripts/             # Helper scripts (generate API client, seed data, reset local DB)
├── .github/
│   └── workflows/       # CI/CD: lint + type-check + tests, build images, deploy, Android build
├── .env.example         # All environment variables with dummy values (never commit real secrets)
├── .editorconfig
├── .gitignore
└── README.md            # How to run everything locally, links to docs
```

| Folder | Purpose |
|---|---|
| `frontend/` | Everything the customer sees on web and Android. Talks to the backend only through the REST API. |
| `backend/` | Single Django project split into focused apps (catalog, orders, payments …). Also hosts the admin panel used by staff. |
| `infra/` | Reproducible environments: local services (PostgreSQL, Redis, MinIO, Mailpit, Meilisearch) and production containers. |
| `docs/` | Project documentation: `architecture/`, `prototype/` (HTML demos), setup and API conventions. |
| `scripts/` | One-off developer commands so nobody has to remember long CLI invocations. |
| `.github/workflows/` | Automated checks on every pull request and deployment pipelines. |

---

## 2. Frontend (`frontend/`)

Feature-based layout: every screen/section from the demo becomes a **feature** folder that owns its
components, hooks and state. Shared building blocks live outside `features/`.

```
frontend/
├── public/
│   ├── favicon.png / favicon.ico  # Brand favicons, apple-touch-icon, pwa-192/512, onlywheels-logo.webp/.png
│   ├── models/                    # Optional local 3D placeholders (real GLB files come from media/CDN)
│   └── manifest.webmanifest       # Generated/extended by vite-plugin-pwa (web builds only)
├── src/
│   ├── main.tsx                 # Entry point: mounts <App/>, providers (Query, Router, i18n)
│   ├── app/
│   │   ├── App.tsx              # Root component
│   │   ├── router.tsx           # React Router 7 route tree
│   │   ├── providers.tsx        # QueryClientProvider, theme, i18n, auth context
│   │   └── layout/              # Page shell seen in the demo
│   │       ├── Header.tsx            # Logo, desktop nav, garage/account/cart buttons + cart count
│   │       ├── MobileNav.tsx         # Bottom tab bar: Acasă, Catalog, Showroom, AI Studio, Coș
│   │       └── Footer.tsx
│   ├── routes/                  # Thin route files that compose features into pages
│   │   ├── index.tsx            # /            → Home
│   │   ├── catalog/             # /catalog, /catalog/$slug (product page)
│   │   ├── showroom.tsx         # /showroom
│   │   ├── ai-studio.tsx        # /ai-studio
│   │   ├── cart.tsx             # /cart
│   │   ├── checkout/            # /checkout, /checkout/success
│   │   ├── account/             # /account, /account/orders, /account/garage, /account/favorites
│   │   └── auth/                # /login, /register, /reset-password
│   ├── features/
│   │   ├── home/                # Hero, car stage, benefits row, category grid, brand strip,
│   │   │                        # featured products, Showroom/AI teasers, partner-fitting banner
│   │   ├── vehicle/             # Make → Model → Generation selector ("Totul începe cu mașina ta"),
│   │   │                        # "Garajul meu" (saved vehicles), active-vehicle store
│   │   ├── catalog/             # Product grid, product card, type tabs (Jante/Anvelope/Roți complete/
│   │   │                        # Accesorii), search box, filters (brand, size, PCD, ET, finish, price),
│   │   │                        # product detail page, fitment badge
│   │   ├── favorites/           # Heart toggle, favorites list (synced to backend when logged in)
│   │   ├── showroom3d/          # wheel-only and optional car + wheel scenes; API, geometry and viewer controls
│   │   ├── ai-studio/           # Photo upload/camera, scene/angle/style picker, job status polling,
│   │   │                        # result gallery, quota display
│   │   ├── cart/                # Cart drawer/page, line items, sets of 4, fitting add-on, totals
│   │   ├── checkout/            # Address, delivery vs. garage fitting, slot picker, payment redirect
│   │   ├── fitting/             # Partner garages map/list, services, availability slots
│   │   ├── orders/              # Order history, order detail, tracking (AWB status)
│   │   ├── account/             # Profile, addresses, settings, language
│   │   └── auth/                # Login/register forms, Google/Apple login, token refresh logic
│   │       # Each feature folder typically contains:
│   │       #   components/  hooks/  store.ts (Zustand, if needed)  schemas.ts (Zod)  index.ts
│   ├── api/
│   │   ├── generated/           # AUTO-GENERATED by orval from Django OpenAPI – do not edit
│   │   ├── http.ts              # Fetch/axios instance: base URL, JWT header, refresh on 401
│   │   └── queryClient.ts       # TanStack Query defaults (stale times, retries)
│   ├── components/
│   │   ├── ui/                  # shadcn/ui primitives: Button, Dialog (modal), Select, Tabs, Toast …
│   │   ├── WheelVisual.tsx      # Reusable wheel illustration (silver/black/bronze finishes)
│   │   ├── Price.tsx            # RON formatting (Intl ro-RO)
│   │   └── Icon.tsx             # SVG sprite icons (car, cart, cube, spark, tool, pin …)
│   ├── lib/
│   │   ├── native/              # Platform adapters – Web API on browser, Capacitor plugin on Android
│   │   │   ├── auth-storage.ts  # Keystore JWT storage (@aparajita/capacitor-secure-storage) + memory cache
│   │   │   ├── deep-links.ts    # Custom-scheme `onlywheels://checkout/success` + native checkout routing
│   │   │   ├── camera.ts
│   │   │   ├── share.ts
│   │   │   ├── push.ts
│   │   │   └── storage.ts       # Non-sensitive preferences adapter (never used for auth tokens)
│   │   ├── analytics.ts         # PostHog wrapper
│   │   ├── sentry.ts            # Error tracking init
│   │   └── utils.ts             # cn(), formatters, small helpers
│   ├── stores/                  # Global Zustand stores shared across features (UI, toasts)
│   ├── i18n/
│   │   ├── index.ts             # i18next setup (ro default, en)
│   │   └── locales/
│   │       ├── ro/              # common.json, catalog.json, checkout.json …
│   │       └── en/
│   ├── styles/
│   │   └── globals.css          # Tailwind layers + design tokens (colors, fonts from the demo)
│   └── types/                   # Hand-written shared types not covered by the generated API
├── tests/
│   ├── unit/                    # Vitest + Testing Library (components, hooks, stores)
│   └── e2e/                     # Playwright (search → cart → checkout happy path)
├── android/                     # Capacitor 8 Android native project (`ro.onlywheels.app`)
├── scripts/                     # check-android-env.mjs + android-build.mjs (Capacitor web + Gradle wrapper)
├── capacitor.config.json        # App id, name, HTTPS Android scheme, mixed content disabled
├── orval.config.ts              # Points to backend /api/schema/ → writes src/api/generated
├── vite.config.ts               # React plugin, vite-plugin-pwa, path aliases
├── tailwind.config.ts
├── tsconfig.json
├── eslint.config.js
├── .env.example                 # VITE_API_URL, VITE_SENTRY_DSN, VITE_POSTHOG_KEY …
└── package.json                 # pnpm
```

### Mapping demo → frontend

| Demo element ([prototype/index.html](prototype/index.html)) | Frontend location |
|---|---|
| Header, footer, mobile bottom nav | `src/app/layout/` |
| Hero, benefits, category cards, brand strip | `src/features/home/` |
| Make / Model / Generation form, "Garajul meu" | `src/features/vehicle/` |
| Product tabs, search, product grid & cards | `src/features/catalog/` |
| Heart button on cards | `src/features/favorites/` |
| "Showroom 3D" section and modal | `src/features/showroom3d/` |
| "AI Photo Studio" section, local photo preview | `src/features/ai-studio/` + `src/lib/native/camera.ts` |
| Cart modal and cart count | `src/features/cart/` |
| "Montaj partener" banner | `src/features/fitting/` |
| Account button | `src/features/account/`, `src/features/auth/` |
| `<dialog>` modal, toast | `src/components/ui/` |
| Hard-coded `catalog` / `vehicles` arrays | Replaced by API calls via `src/api/generated/` |

---

## 3. Backend (`backend/`)

A Django **monolith** made of focused apps. Each app owns its models, API and admin; apps talk to each
other through `services.py` and signals, never by reaching into another app's internals.

```
backend/
├── config/
│   ├── settings/
│   │   ├── base.py              # Shared settings: installed apps, DRF, JWT, storages, Celery
│   │   ├── dev.py               # DEBUG, local MinIO/Mailpit, relaxed CORS
│   │   ├── prod.py              # Security headers, CSP, Sentry, S3/R2, WhiteNoise
│   │   └── test.py              # Fast password hasher, eager Celery, in-memory storage
│   ├── urls.py                  # /admin/, /api/v1/…, /api/schema/, /api/docs/ (Swagger)
│   ├── api_router.py            # Registers all DRF ViewSets under /api/v1/
│   ├── celery.py                # Celery app + Beat schedule
│   ├── asgi.py
│   └── wsgi.py
├── apps/
│   ├── core/                    # Base models (UUID pk, timestamps), permissions, pagination,
│   │                            # exceptions, shared utils
│   ├── accounts/                # Custom User, profile, addresses, roles, auth endpoints (simplejwt cookies + Google ID token)
│   ├── vehicles/                # Makes, models, generations, user's saved vehicles ("Garajul meu");
│   │                            # wheelsize.py = Wheel-Size API import (fetched on first use, stored in DB)
│   ├── fitment/                 # FitmentSpec + compatibility engine (PCD, center bore, ET, diameter)
│   ├── catalog/                 # Brands, categories, products, variants, media, 3D models (GLB);
│   │                            # search (as built: catalog/filters.py + search_index.py, no search/ app)
│   ├── pricing/                 # Promotions, vouchers, old/new price rules
│   ├── inventory/               # Stock per variant, 30-min reservations, expiry task
│   ├── cart/                    # Cart & items, sets of 4, fitting add-on
│   ├── orders/                  # Checkout, order lifecycle & status history, VAT calculation
│   ├── payments/                # Stripe / Netopia sessions, webhooks, installments
│   ├── shipping/                # Sameday / Fan Courier AWB creation and tracking
│   ├── invoicing/               # SmartBill invoices + e-Factura (ANAF)
│   ├── garages/                 # Partner garages, services offered, opening hours, availability
│   ├── appointments/            # Fitting bookings linked to orders, garage confirmation
│   ├── ai_studio/               # AIGeneration jobs, gallery, quotas, cost tracking
│   │   └── providers/           # base.py (interface) + replicate.py, fal.py, openai.py, stability.py
│   ├── reviews/                 # Ratings & reviews, moderation, favorites
│   └── notifications/           # Email (anymail), push (FCM), in-app notifications, templates
├── templates/
│   ├── emails/                  # Order confirmation, shipping, appointment reminder …
│   └── admin/                   # django-unfold overrides
├── static/                      # Admin static assets (collected by WhiteNoise / S3)
├── tests/
│   ├── conftest.py              # pytest fixtures, factory_boy factories
│   ├── integration/             # Cross-app flows (checkout → payment webhook → invoice/AWB)
│   └── fixtures/                # Demo data (vehicles, products) – same as the prototype
├── manage.py
├── pyproject.toml               # uv dependencies + ruff, mypy, pytest config
├── uv.lock
└── .env.example                 # DATABASE_URL, REDIS_URL, S3_*, STRIPE_*, AI provider keys …
```

### Inside a Django app (example: `apps/catalog/`)

```
catalog/
├── migrations/          # Auto-generated database schema changes
├── models.py            # Product, ProductVariant, ProductMedia, Model3D, CarModel3D, Brand, Category
├── car_model_detection.py # GLB metadata parser and wheel-anchor detection for admin uploads
├── serializers.py       # DRF serializers (JSON in/out)
├── views.py             # DRF ViewSets (list, retrieve, filters)
├── urls.py              # Router registration for this app
├── filters.py           # django-filter FilterSets (brand, size, PCD, finish, price)
├── services.py          # Business logic – the only entry point other apps may call
├── selectors.py         # Read-only query helpers (optimized querysets)
├── tasks.py             # Celery tasks (e.g. thumbnail generation, search reindex)
├── signals.py           # Reactions to events (e.g. product saved → reindex)
├── admin.py             # Django Admin config (+ import/export, history)
├── apps.py
└── tests/               # test_models.py, test_api.py, test_services.py
```

---

## 4. Infrastructure (`infra/`)

How these files work together (images, compose services, operations): [DEPLOYMENT.md](DEPLOYMENT.md).

```
infra/
├── docker-compose.yml           # Local: postgres (built) – redis, minio, mailpit, meilisearch later
├── docker-compose.prod.yml      # Production on one server: postgres, redis, web, worker, beat, nginx (built)
├── .env.prod.example            # Values for docker-compose.prod.yml (built)
├── docker/
│   ├── backend.Dockerfile       # One image → web (gunicorn, WSGI), worker or beat (built)
│   └── frontend.Dockerfile      # SPA build served by nginx; not needed with Cloudflare Pages (built)
├── nginx/
│   └── default.conf             # SPA, proxy /api /admin /static, /media, caching, security headers (built;
│                                # TLS terminates before nginx, at Cloudflare or Caddy)
└── monitoring/                  # Flower, Grafana/Loki config, uptime checks (planned)
```

| Service | Role | Status |
|---|---|---|
| `postgres` | Main database (source of truth) | Development + production compose |
| `redis` | Cache, Celery broker, rate limiting | Production compose |
| `minio` | Local S3 replacement for images, GLB models, AI results, invoices | Planned (R2/S3 supported via env) |
| `mailpit` | Catches outgoing emails locally | Planned (emails print to the console) |
| `meilisearch` | Catalog search (phase 4) | Planned |

---

## 5. Documentation (`docs/`)

```
docs/
├── architecture/
│   ├── ARCHITECTURE.md          # System architecture (+ §13 as-built status and changed decisions)
│   ├── ARCHITECTURE.html
│   └── ARCHITECTURE.pdf
├── prototype/
│   ├── index.html               # Homepage concept (static HTML)
│   └── app_concept.html
├── superpowers/                 # Feature design specs and step-by-step implementation plans
├── api/CONVENTIONS.md           # API conventions, endpoints, error format
├── ANDROID.md                   # Step-by-step Capacitor Android debug build & device acceptance checklist
├── SETUP.md                     # Development setup on a new machine
├── DEPLOYMENT.md                # Environments, Docker images, production stack, CI pipeline, hosting options
├── VM_HOSTING_RUNBOOK.md        # Current Azure demo deployment, operations, backups, and service status
├── ROADMAP.md                   # Current build status, manual walkthrough, known limitations, next steps
└── PROJECT_STRUCTURE.md         # This file
```

---

## 6. CI/CD (`.github/workflows/`)

Built: one workflow, `ci.yml` – details, failure fixes and the deploy-job sketch in
[DEPLOYMENT.md §6–7](DEPLOYMENT.md#6-ci--githubworkflowsciyml).

| Job in `ci.yml` | What it does |
|---|---|
| `backend` | `uv sync --locked`, `ruff`, missing-migrations check, strict OpenAPI validation, `pytest` on a PostgreSQL 16 service |
| `frontend` | `pnpm install --frozen-lockfile`, `tsc`, `eslint`, `vitest`, production build |
| `docker` | Builds both production images (after `backend` and `frontend` pass) |

Planned later (not created):

| Workflow / job | What it would do |
|---|---|
| `mypy` step | Static type checks for the backend |
| API client check | Verify `src/api/generated` matches the schema |
| `e2e.yml` | Playwright tests against the Docker Compose stack |
| `deploy` job | After `docker` on `main`: deploy to the server (manual approval via GitHub Environments) |
| `android.yml` | `npx cap sync` + Gradle build → Play Console internal track (phase 3) |
| `dependabot.yml` | Weekly dependency update pull requests |

---

## 7. Scripts (`scripts/`)

Planned, not created yet – the commands are documented in [SETUP.md](SETUP.md) instead.

| Script | Purpose |
|---|---|
| `generate-api-client` | Export OpenAPI schema from Django and run orval |
| `seed-demo-data` | Load the prototype's vehicles and products into the local DB |
| `reset-db` | Drop, recreate and migrate the local database |
| `dev` | Start Docker services + Django + Celery + Vite together |
