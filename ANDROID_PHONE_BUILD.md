# Build and run OnlyWheels on your Android phone

This guide covers the normal Android app workflow on Windows using the hosted
backend at `https://onlywheels.tech`.

## Normal workflow: build, install, and launch

Connect your phone by USB, unlock it, enable **USB debugging**, and accept the
debugging prompt. Then run this in PowerShell:

```powershell
Set-Location D:\OnlyWheelz\frontend
pnpm android:run
```

That single command builds the frontend, syncs Android, builds the debug app,
installs it on the connected phone, and launches it. You do not need to run
`android:build` as well.

Run it again after frontend/UI changes or native plugin changes. Backend-only
updates are live through the hosted API and do not require rebuilding the app.

### First-time setup

Install Node.js 22 or newer, pnpm 10.34.8, Android Studio with **Platform 36**
and **Platform-Tools**, and Microsoft JDK 21. Confirm `frontend\.env.local`
contains:

```dotenv
VITE_API_URL=https://onlywheels.tech
```

Install frontend dependencies from `D:\OnlyWheelz\frontend` the first time, or
after dependency changes:

```powershell
pnpm install
```

If `pnpm android:run` reports a missing Java or Android SDK, set up the
environment in the same PowerShell window before running it:

```powershell
$jdk21 = Get-ChildItem "$env:ProgramFiles\Microsoft" -Directory |
  Where-Object { $_.Name -like "jdk-21*" } |
  Select-Object -First 1 -ExpandProperty FullName
if (-not $jdk21) { throw "Microsoft JDK 21 was not found." }

$androidSdk = "$env:LOCALAPPDATA\Android\Sdk"
if (-not (Test-Path "$androidSdk\platform-tools\adb.exe")) {
  throw "Android SDK Platform-Tools were not found at $androidSdk."
}

$env:JAVA_HOME = $jdk21
$env:ANDROID_HOME = $androidSdk
$env:ANDROID_SDK_ROOT = $androidSdk
$env:Path = "$env:JAVA_HOME\bin;$androidSdk\platform-tools;$env:Path"

java -version
adb devices
Set-Location D:\OnlyWheelz\frontend
pnpm android:run
```

Java should report version 21, and `adb devices` should show the phone as
`device`. If it shows `unauthorized`, unlock the phone and accept the prompt.

### Optional: build an APK without installing it

Use this only when you want to transfer or install the APK yourself:

```powershell
Set-Location D:\OnlyWheelz\frontend
pnpm android:build
```

The APK is written to
`frontend\android\app\build\outputs\apk\debug\app-debug.apk`.
Unlike `android:run`, this command does not install or launch the app.

### Optional: if `pnpm` is not recognized

Since `pnpm` works on your PC, use the normal commands above. On a different
PC without a `pnpm` command, this Corepack invocation can run the
project-pinned pnpm version without installing a global Corepack shim:

```powershell
npm exec --yes --package=corepack -- corepack pnpm android:run
```

Do not use bare `corepack pnpm` on a PC where `corepack` is not installed.

## Hosted backend checks

The app needs internet access to reach `onlywheels.tech`. To check the API,
open `https://onlywheels.tech/api/v1/health/` in the phone's browser; it should
return `{"status":"ok"}`.

Android's WebView uses the origin `https://localhost`. If the app cannot access
the API or load showroom models, the VM's existing
`CORS_ALLOWED_ORIGINS` must include `https://localhost`, and the deployed Nginx
config must allow that origin for `/media/`. These are server-side fixes, not
routine phone-build steps; see [docs/VM_HOSTING_RUNBOOK.md](docs/VM_HOSTING_RUNBOOK.md).

Use a dedicated test account. The hosted backend uses Stripe Sandbox; never use
live payment credentials. Invoice and personal-data downloads open Android's
share sheet, where you choose a save or share destination. Personal-data export
is provided as a PDF.

## Common fixes

| Problem | What to do |
|---|---|
| `pnpm` is not recognized | Use the Corepack fallback above, or install pnpm 10.34.8. |
| `adb` is not recognized | Set the Android SDK environment above; it adds `platform-tools` to `PATH`. |
| `SDK location not found` | Set `ANDROID_HOME` and `ANDROID_SDK_ROOT` as above. |
| Gradle reports Java 8 | Set `JAVA_HOME` to Microsoft JDK 21 as above. |
| App cannot load data | Check phone internet, the health URL, and `VITE_API_URL` in `frontend\.env.local`. |
| Website UI changed but app did not | Expected: the frontend is bundled in the app. Run `pnpm android:run` again. |

## Legacy: local backend through a temporary HTTPS tunnel

Use this only for local development. The normal phone build uses the hosted
backend and does not need a tunnel.

1. Start PostgreSQL from `D:\OnlyWheelz`:

   ```powershell
   docker compose -f infra\docker-compose.yml up -d
   ```

2. In another PowerShell window, start Django:

   ```powershell
   Set-Location D:\OnlyWheelz\backend
   uv run python manage.py runserver
   ```

3. In another window, start a Cloudflare Quick Tunnel:

   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```

4. For this temporary setup, add the tunnel hostname to `DJANGO_ALLOWED_HOSTS`
   in `backend\.env`, keep `https://localhost` in `CORS_ALLOWED_ORIGINS`, and
   set `VITE_API_URL` in `frontend\.env.local` to the tunnel's HTTPS URL. Then
   run `pnpm android:run` from `D:\OnlyWheelz\frontend`.

The PC, Django server, and tunnel must stay running. Quick Tunnel URLs can
change after restart. To return to the hosted backend, restore
`VITE_API_URL=https://onlywheels.tech` and run `pnpm android:run` again. Use
`PAYMENT_PROVIDER=fake` only with a local/development backend; the Azure host
must remain on Stripe Sandbox.
