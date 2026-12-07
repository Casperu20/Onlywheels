# Build and run OnlyWheels on your Android phone

This guide covers the Windows setup used to build and install the debug app on a
USB-connected Android phone. It assumes the repository is at `D:\OnlyWheelz`.
For more Android testing details, see [docs/ANDROID.md](docs/ANDROID.md).

## One-time setup

1. Install Android Studio and its Android SDK, including **Platform-Tools**.
2. Install Microsoft JDK 21. Android Gradle builds must not use Java 8.
3. On the phone, enable **Developer options** and **USB debugging**, connect it
   by USB, and accept the debugging prompt.
4. Install Cloudflare Tunnel (`cloudflared`) if it is not already installed.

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

### 2. Start the backend and HTTPS tunnel

If PostgreSQL is not already running, start it from the repository root:

```powershell
docker compose -f infra\docker-compose.yml up -d
```

In a separate PowerShell window, start Django:

```powershell
Set-Location D:\OnlyWheelz\backend
uv run python manage.py runserver
```

In another window, start a Cloudflare Quick Tunnel to Django:

```powershell
cloudflared tunnel --url http://localhost:8000
```

Keep both Django and the tunnel running while using the app. Copy the
`https://...trycloudflare.com` URL printed by Cloudflare. If PowerShell says
`cloudflared` is not recognized, run `cloudflared.exe` by its installed path or
add its folder to `PATH`.

### 3. Update the backend and app URLs

Quick Tunnel URLs can change each time the tunnel starts. For the new hostname:

1. In `backend\.env`, add the hostname (without `https://`) to
   `DJANGO_ALLOWED_HOSTS`. Keep `CORS_ALLOWED_ORIGINS` including
   `https://localhost` for the Android WebView. Leave `FRONTEND_URL` as your
   normal web-app URL.
2. In `frontend\.env.local`, set `VITE_API_URL` to the full HTTPS tunnel URL,
   without a trailing slash. If the file does not exist yet:

   ```powershell
   Set-Location D:\OnlyWheelz\frontend
   if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
   notepad .env.local
   ```

   Example values (replace the hostname with the one Cloudflare printed):

   ```dotenv
   # backend/.env
   DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,your-subdomain.trycloudflare.com
   CORS_ALLOWED_ORIGINS=http://localhost:5173,https://localhost
   ```

   ```dotenv
   # frontend/.env.local
   VITE_API_URL=https://your-subdomain.trycloudflare.com
   ```

Do not paste placeholder text such as `<new-tunnel-host>` literally. Restart
Django after changing `backend\.env`, then check the URL using the real hostname:

```powershell
Invoke-RestMethod "https://your-subdomain.trycloudflare.com/api/v1/health/"
```

The health endpoint should return a response instead of a connection or
hostname error.

### 4. Build, install, and launch the app

In the PowerShell window where you set `JAVA_HOME` and the Android SDK variables:

```powershell
Set-Location D:\OnlyWheelz\frontend
pnpm android:run
```

Choose your phone if prompted. This command builds the web app, syncs the
Android project, builds the debug APK, installs it, and launches it. Keep the
phone connected by USB until installation finishes; you can unplug it afterward.

To build an APK without installing it:

```powershell
pnpm android:build
```

The APK is written to
`frontend\android\app\build\outputs\apk\debug\app-debug.apk`.

## Using the installed app later

The app stays installed when you unplug the phone. For its backend features to
work, the computer must be on and reachable, Django and the tunnel must be
running, and the phone needs internet access.

The app's `VITE_API_URL` is bundled into the build. If a restarted Quick Tunnel
prints a different URL, update both environment files, restart Django, then run
`pnpm android:run` again to rebuild and reinstall the app. If the URL has not
changed, you can use the installed app without rebuilding.

## Common fixes

| Error | Fix |
|---|---|
| `adb` is not recognized | Re-run the SDK setup commands above; they add `platform-tools` to `PATH`. |
| Gradle reports Java 8 | Set `JAVA_HOME` to JDK 21 in the same PowerShell window, then confirm with `java -version`. |
| `SDK location not found` | Set `ANDROID_HOME` and `ANDROID_SDK_ROOT` as above; confirm Android Studio installed the SDK at that path. |
| App opens but cannot load data | Keep Django and the tunnel running; check the current tunnel URL, `DJANGO_ALLOWED_HOSTS`, and `VITE_API_URL`. |
| `VITE_API_URL` is missing or rejected | Check `frontend\.env.local` contains a reachable HTTPS URL, not `localhost` and not a placeholder. |

