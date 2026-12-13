# Android app – remaining steps

**University demo scope:** the target is an installable debug app with test accounts, demo data, and simulated
payments, not a commercial release. Real merchant accounts and Play Store publication are not required.

The current Azure demo backend is available at `https://onlywheels.tech` and its health endpoint has been checked.
The Android APK bundles a local copy of the frontend and calls the backend configured at build time; it does not
automatically receive frontend updates when the website is redeployed. Backend data and compatible API changes are
available to the app immediately.

The implemented scope covers the Capacitor shell, native email/password sessions stored in Android Keystore
(`@aparajita/capacitor-secure-storage` with an in-memory write-through cache and self-healing corruption recovery),
simulated in-app checkout returning through `onlywheels://checkout/success`, hiding web Google Sign-In on native,
disabling the Workbox Service Worker during Capacitor builds (`CAPACITOR_BUILD=1`), and cross-platform Gradle
orchestration (`scripts/android-build.mjs`). Physical Android installation and device acceptance are the remaining
hands-on steps; they need a reachable HTTPS backend, Android Studio SDK tools, and a device/emulator.

Work through the sections in order and tick the boxes as you go. The detailed reference is in
[SETUP.md – Android debug app](./SETUP.md#android-debug-app-capacitor); the implementation plan is in
[plans/2026-11-15-android-app.md](./superpowers/plans/2026-11-15-android-app.md).

## Status at a glance

| Area | Status |
|---|---|
| Capacitor project (`frontend/android`, app id `ro.onlywheels.app`) | Done |
| Native JWT endpoints (`/api/v1/auth/native/...` + active-user refresh check) | Done, tested |
| Keystore token cache, self-healing parse, bearer auth, refresh | Done, tested |
| In-app fake checkout + deep link `onlywheels://checkout/success?order=...` | Done, tested |
| Web Google Sign-In hidden on native & PWA Service Worker excluded (`CAPACITOR_BUILD=1`) | Done, tested |
| Android tools installed | **To do** – step 1 |
| HTTPS backend reachable from the phone | Available: `https://onlywheels.tech`; confirm Android WebView CORS origin in step 2 |
| `VITE_API_URL` configured for the build | **To do** – use `https://onlywheels.tech` in step 3 |
| First build and install | **To do** – step 4 |
| Testing on the device | **To do** – step 5 |
| Push notifications, Google sign-in in the app, Play Store | Optional extensions - step 7 |

## 1. Install the Android tools (one time)

- [ ] Node.js 22 or newer: `node --version`
- [ ] Install Android Studio 2025.2.1 or newer. It includes the JDK that Gradle uses.
- [ ] In Android Studio → **SDK Manager**, install:
  - [ ] Android SDK Platform 36
  - [ ] Android SDK Platform-Tools
- [ ] Add the `platform-tools` folder to `PATH` (usually
      `%LOCALAPPDATA%\Android\Sdk\platform-tools`), then open a new terminal.
- [ ] Get a device:
  - Emulator: Android Studio → **Device Manager** → create and start a virtual device, or
  - Phone: enable Developer options and USB debugging, connect it by cable and accept the prompt on the phone.
- [ ] Check that the device is listed:

  ```powershell
  adb devices
  ```

  You should see one line ending in `device` (not `unauthorized` or `offline`).

## 2. Make the backend reachable over HTTPS

The app runs on the phone, so `localhost` means the phone, not your computer. The app also only accepts HTTPS. The
current Azure demo is the simplest backend to use:

- [ ] Use `https://onlywheels.tech` as the backend origin. From the phone's browser, confirm
      `https://onlywheels.tech/api/v1/health/` responds.
- [ ] On the VM, confirm `CORS_ALLOWED_ORIGINS` in `~/onlywheels/infra/.env.prod` includes both
      `https://onlywheels.tech` and `https://localhost`. Capacitor's Android WebView uses the `https://localhost`
      origin (`androidScheme` is `https`). Keep any existing origins in the list.
- [ ] Wheel and car GLBs are served directly by Nginx under `/media/`, outside Django's CORS middleware. The
      repository's `infra/nginx/default.conf` allows the Capacitor origin for these public media files; after pulling
      a change to that config, rebuild Nginx:

  ```bash
  sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --build nginx
  ```
- [ ] Keep `DJANGO_ALLOWED_HOSTS` containing `onlywheels.tech` and `www.onlywheels.tech`. Keep
      `FRONTEND_URL=https://onlywheels.tech`; it remains the web checkout return address.
- [ ] If you change `CORS_ALLOWED_ORIGINS`, recreate the services from `~/onlywheels` so Django reloads its
      environment:

  ```bash
  sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --force-recreate web worker beat nginx
  ```

- [ ] Alternative for local development: expose the local backend through a trusted HTTPS tunnel, point the tunnel
      at `http://localhost:8000`, and use the tunnel's HTTPS URL. Add `https://localhost` to that backend's CORS
      origins and the tunnel hostname to `DJANGO_ALLOWED_HOSTS`.

Do not use a self-signed certificate and do not turn off TLS checks.
The local development settings trust `X-Forwarded-Proto` from the tunnel so Django generates HTTPS media URLs.
Use this only behind a trusted tunnel; do not expose Django's development server directly.

For a local backend, update `backend/.env` on the machine that runs it:

- [ ] Keep `FRONTEND_URL` as the normal web address (for example `http://localhost:5173`).
- [ ] Allow the app's WebView origin in CORS, next to the web origin:

  ```dotenv
  CORS_ALLOWED_ORIGINS=http://localhost:5173,https://localhost
  ```

- [ ] Add the backend's public hostname (no `https://`, no port) to `DJANGO_ALLOWED_HOSTS`, for example:

  ```dotenv
  DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,abc123.trycloudflare.com
  ```

- [ ] For local checkout testing without a payment account: `PAYMENT_PROVIDER=fake` (development only – production
      refuses it). The Azure demo remains on Stripe Sandbox; do not switch its payment provider to `fake` or live mode.
- [ ] Restart Django.
- [ ] Check from the phone's browser that `https://<your-backend>/api/v1/health/` responds. If the phone cannot open it, the
      app cannot either.

For the smooth in-app fake-checkout demo, use a local/development backend configured with the fake provider. On the
Azure host, checkout uses Stripe Sandbox; its mobile return flow still needs device acceptance testing. Payment status
comes from the server/webhook, not the redirect. Keep `FRONTEND_URL` set to the normal web address for browser checkout.

## 3. Point the app at the backend

From `frontend`:

```powershell
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
notepad .env.local
```

- [ ] Set the backend origin, without `/api/v1` and without a trailing slash:

  ```dotenv
  VITE_API_URL=https://onlywheels.tech
  ```

The build refuses empty, non-HTTPS, malformed and `localhost`/`127.0.0.1`/`::1` values. `.env.local` stays on your
machine and is not committed. The value is baked into the APK: if the backend URL changes, update it and rebuild.

## 4. Build and install

From `frontend`:

```powershell
corepack pnpm install        # first time, or after dependency changes
corepack pnpm android:sync   # checks VITE_API_URL, builds the web app, copies it into the Android project
corepack pnpm android:run    # builds, installs and starts the app on the device
```

- [ ] `android:sync` finishes without errors.
- [ ] `android:run` installs the app and OnlyWheels opens on the device.
- [ ] The OnlyWheels icon appears in the app drawer and opens the app.

Optional – make an APK file to share or install by hand:

```powershell
corepack pnpm android:build
adb install -r android\app\build\outputs\apk\debug\app-debug.apk
```

Run `android:sync` again whenever frontend code, `.env.local` or the Android manifest changes.

## 5. Test on the device

Use a dedicated test account. On the Azure host, keep payments in Stripe Sandbox and never use live credentials. The
fake payment provider is only for local/development backends; production settings refuse it.

**Catalog and account**

- [ ] The catalog loads and images show.
- [ ] Register a new account with email and password; the profile shows the new user.
- [ ] Close the app completely and open it again – you are still signed in.
- [ ] Log out, then log in again with the same account.
- [ ] Download an invoice and the JSON/PDF personal-data exports; Android should open its share sheet so you can save or share each file.
- [ ] The **Continue with Google** button is not shown in the app (expected for now).

**Cart and checkout** (use a dedicated test account)

- [ ] Add a product to the cart; the cart survives closing and reopening the app.
- [ ] The order appears in account order history.

For a local/development backend with `PAYMENT_PROVIDER=fake`:

- [ ] Place an order and reach the in-app fake payment page.
- [ ] Complete the fake payment; the app opens the order success page.
- [ ] The success page shows the order as paid (the status comes from the backend).

For the Azure backend, keep Stripe in Sandbox and do not change the VM to `PAYMENT_PROVIDER=fake` or live mode.
Native payment return is not yet device-verified; test it only with Stripe test credentials and confirm the webhook
updates the order.

**Deep links** – replace the order number with a real order of the signed-in user:

- [ ] App open (warm start):

  ```powershell
  adb shell am start -a android.intent.action.VIEW `
    -d "onlywheels://checkout/success?order=OW260615-ABC123" ro.onlywheels.app
  ```

  The success page shows that order's real status.
- [ ] App closed (cold start): close the app from recent apps, run the same command, same result.
- [ ] An unpaid order opened this way is **not** shown as paid – the link alone never marks a payment.
- [ ] Wrong links do not open the success page, for example:

  ```powershell
  adb shell am start -a android.intent.action.VIEW -d "onlywheels://checkout/other?order=OW260615-ABC123" ro.onlywheels.app
  adb shell am start -a android.intent.action.VIEW -d "onlywheels://checkout/success" ro.onlywheels.app
  ```

**Web still works** – on the computer, in the browser:

- [ ] Login, logout and checkout on the web site behave as before.

## 6. Close out

- [ ] Tick Task 1 Step 7, Task 4 Step 6 and Task 5 Step 2 in
      [plans/2026-11-15-android-app.md](./superpowers/plans/2026-11-15-android-app.md).
- [ ] Mark the Android debug build as verified in [ROADMAP.md](./ROADMAP.md).
- [ ] Write down anything that behaved differently from this list and fix it before moving on.

## 7. Optional extensions (outside the current university demo)

These are not unfinished requirements for the university demo. Consider them only if explicitly chosen for an
additional demonstration or required by the coursework:

- **Push notifications (FCM)** – Firebase project, `google-services.json`, device token registration in the backend,
  sending order-status notifications.
- **Google sign-in in the app** – native Google login flow; the web Google login does not work inside the app.
- **Real payments in the app** – Stripe/NETOPIA return URLs that come back into the app instead of the web site.
- **Play Store release** – app icon and splash screen, release signing key (kept out of the repository), version
  numbers, privacy policy, store listing, internal testing track.

## Troubleshooting

| Problem | What to check |
|---|---|
| `VITE_API_URL is required` or rejected | `frontend/.env.local` exists and holds an `https://` address that is not `localhost`. |
| App opens but the catalog is empty or shows errors | Open the backend URL in the phone's browser; check `https://localhost` is in `CORS_ALLOWED_ORIGINS`, the hostname is in `DJANGO_ALLOWED_HOSTS`, and Django was restarted. |
| Worked yesterday, fails today with a tunnel | The tunnel address changed – update `VITE_API_URL` and `DJANGO_ALLOWED_HOSTS`, restart Django, run `android:sync` again. |
| `adb` not recognized / no devices | Install Platform-Tools, fix `PATH`, open a new terminal; accept the USB debugging prompt on the phone. |
| Gradle cannot find the SDK | Open `frontend\android` in Android Studio once so it creates `local.properties`, then retry. |
| Fake payment not offered | The backend needs `PAYMENT_PROVIDER=fake`. |
| Deep link does not open the app | Run `android:sync` and reinstall; check the link is exactly `onlywheels://checkout/success?order=...`. |
| Signed out after every restart | Secure storage or token refresh failed – look for errors in Android Studio's Logcat and check the backend logs for `/auth/native/refresh/`. |
