# Build and run OnlyWheels on your Android phone

This guide covers building and installing the OnlyWheels debug app from Windows
on a USB-connected Android phone. It assumes the repository is at `D:\OnlyWheelz`
and uses the hosted Azure demo backend at `https://onlywheels.tech`. For the full
device-acceptance checklist, see [docs/ANDROID.md](docs/ANDROID.md).

The APK contains a bundled frontend, so it does not automatically receive website
UI updates. It calls the configured backend for live data; rebuild and reinstall
the APK after frontend changes.

## One-time setup

1. Install Node.js 22 or newer.
2. From `D:\OnlyWheelz\frontend`, confirm Corepack can select the pnpm version
   pinned by this project:
   `npm exec --yes --package=corepack -- corepack pnpm --version`.
   It should report `10.34.8`.
3. Install Android Studio and its Android SDK, including **Platform 36** and **Platform-Tools**.
4. Install Microsoft JDK 21. Android Gradle builds must not use Java 8.
5. On the phone, enable **Developer options** and **USB debugging**, connect it
   by USB, and accept the debugging prompt.

Node.js 26 does not include the `corepack` command. The `npm exec` form runs
Corepack without installing global shims, then Corepack selects the pnpm version
pinned in `package.json`.

## Each time you build or install

### 1. Set up PowerShell and check the phone

Open PowerShell at the repository root. Set these variables in the same
PowerShell window that you will use to build; they do not carry over to a new
terminal:

```powershell
Set-Location D:\OnlyWheelz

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
```

Confirm Java reports version 21 and the phone appears with status `device`.
If it says `unauthorized`, unlock the phone and accept the USB debugging prompt.

### 2. Confirm the hosted backend and Android CORS origin

Use the hosted Azure backend. Open this URL in the phone's browser:

`https://onlywheels.tech/api/v1/health/`

It should show `{"status":"ok"}`. If the phone cannot reach it, the app cannot
reach the backend either.

The Android WebView origin is `https://localhost` (the app's internal origin,
not a backend running on your PC). On the VM, check the VM-only
`~/onlywheels/infra/.env.prod` and make sure its existing
`CORS_ALLOWED_ORIGINS` includes both `https://onlywheels.tech` and
`https://localhost`. Keep `DJANGO_ALLOWED_HOSTS` containing
`onlywheels.tech,www.onlywheels.tech`, and keep `FRONTEND_URL=https://onlywheels.tech`.
Do not replace other existing allowed origins.

The wheel and car GLB files are served directly by Nginx from `/media/`, so
Django's CORS setting alone is not enough for the Android WebView. The updated
`infra/nginx/default.conf` also allows the `https://localhost` origin for media.
After deploying this Nginx config change, rebuild Nginx from `~/onlywheels`:

```bash
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --build nginx
```

This server-side change does not require rebuilding the Android app.

If you add `https://localhost` to CORS, recreate the backend services from
`~/onlywheels` so Django reloads the setting:

```bash
sudo docker compose -f infra/docker-compose.prod.yml --env-file infra/.env.prod up -d --force-recreate web worker beat nginx
```

### 3. Confirm the app API URL (already configured)

You said you already set `frontend\.env.local`. It should contain:

```dotenv
VITE_API_URL=https://onlywheels.tech
```

The value must be the HTTPS origin only: no `/api/v1` and no trailing slash.
The Android build validates it and embeds it into the app.

### 4. Build, install, and launch the app

In the PowerShell window where you set `JAVA_HOME` and the Android SDK variables:

```powershell
Set-Location D:\OnlyWheelz\frontend
npm exec --yes --package=corepack -- corepack pnpm install        # first time, or after dependency changes
npm exec --yes --package=corepack -- corepack pnpm android:run
```

Confirm `adb devices` lists the phone with status `device`. This command builds
the web app, syncs the Android project, builds the debug APK, installs it, and
launches it. Keep the phone connected by USB until installation finishes; you
can unplug it afterward.

To build an APK without installing it:

```powershell
npm exec --yes --package=corepack -- corepack pnpm android:build
```

The APK is written to
`frontend\android\app\build\outputs\apk\debug\app-debug.apk`.

## Test and use the installed app

Use a dedicated test account. The app talks to the hosted demo, so account and
order changes persist on the VM. The Azure backend uses Stripe Sandbox; never
use live payment credentials. The mobile Stripe return flow still needs
device-level testing.

The app stays installed when you unplug the phone. It needs internet access to
reach `onlywheels.tech`. Server-side data and compatible backend changes are
available without rebuilding; frontend/UI changes require running
`npm exec --yes --package=corepack -- corepack pnpm android:run` again to
rebuild and reinstall the app.

Invoice and personal-data downloads use Android's share sheet; choose a save or
share destination when it appears. The personal-data export remains available
as JSON and also has a readable PDF option.

## Common fixes

| Error | Fix |
|---|---|
| `corepack` is not recognized | Use `npm exec --yes --package=corepack -- corepack pnpm --version`; Node.js 26 does not bundle Corepack, and this avoids replacing existing global pnpm shims. |
| `adb` is not recognized | Re-run the SDK setup commands above; they add `platform-tools` to `PATH`. |
| Gradle reports Java 8 | Set `JAVA_HOME` to JDK 21 in the same PowerShell window, then confirm with `java -version`. |
| `SDK location not found` | Set `ANDROID_HOME` and `ANDROID_SDK_ROOT` as above; confirm Android Studio installed the SDK at that path. |
| App opens but cannot load data | Check phone internet, `https://onlywheels.tech/api/v1/health/`, VM `CORS_ALLOWED_ORIGINS` includes `https://localhost`, and `VITE_API_URL` is correct. |
| `VITE_API_URL` is missing or rejected | Check `frontend\.env.local` contains `https://onlywheels.tech` with no trailing slash or `/api/v1`; rebuild afterward. |
| Website changed but installed app did not | Expected: frontend assets are bundled in the APK. Run `npm exec --yes --package=corepack -- corepack pnpm android:run` to rebuild and reinstall. |

## Legacy: local backend through a temporary HTTPS tunnel

This is the previous development setup, retained only for testing against a
local backend. The normal phone build should use `https://onlywheels.tech` and
does not need this section.

1. Start local PostgreSQL from `D:\OnlyWheelz`:

   ```powershell
   docker compose -f infra\docker-compose.yml up -d
   ```

2. In another PowerShell window, start Django:

   ```powershell
   Set-Location D:\OnlyWheelz\backend
   uv run python manage.py runserver
   ```

3. Start a Cloudflare Quick Tunnel to the local API:

   ```powershell
   cloudflared tunnel --url http://localhost:8000
   ```

4. For this temporary setup only, add the tunnel hostname to `DJANGO_ALLOWED_HOSTS`
   in `backend\.env`, keep `https://localhost` in `CORS_ALLOWED_ORIGINS`, and
   temporarily set `VITE_API_URL` in `frontend\.env.local` to the tunnel's full
   HTTPS URL. Rebuild and reinstall the app. Quick Tunnel URLs can change when
   restarted, and the PC, Django server, and tunnel must remain running.

Restore `VITE_API_URL=https://onlywheels.tech` and rebuild to return to the
hosted demo. Use `PAYMENT_PROVIDER=fake` only with a local/development backend;
the Azure host must remain on Stripe Sandbox.

