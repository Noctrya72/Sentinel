# Sentinel - Technical Documentation

**Project Guardian**

This document describes Sentinel's architecture, development environment, API, mobile application, security model and release process.

## 1. Architecture

Sentinel consists of three main applications:

| Component | Directory | Technologies |
|---|---|---|
| Backend API | `apps/api/` | Python, FastAPI, SQLite |
| Desktop application | `apps/web/` | React, TypeScript, Vite |
| Mobile application | `apps/mobile/` | React, TypeScript, Vite, Capacitor |

The backend manages project data, monitoring operations and diagnostics. The desktop and mobile applications communicate with the backend.

Mobile V1 is a read-only companion client. It does not implement a separate analysis engine.

## 2. Development requirements

The current development environment uses:

- Windows 10 or 11.
- Python 3.13.
- Node.js 24 or later.
- npm.
- Git.
- Android Studio and Android SDK.
- Java Runtime provided by Android Studio (JBR).

Current Android configuration:

- Capacitor 9.
- Android Gradle Plugin 9.3.0.
- Gradle Wrapper 9.8.2.
- Minimum Android SDK: 26.

Keep these versions compatible when updating the Android toolchain.

## 3. Repository structure

```text
Sentinel/
├── apps/
│   ├── api/
│   │   ├── src/sentinel_api/
│   │   └── tests/
│   ├── web/
│   │   └── src/
│   └── mobile/
│       ├── src/
│       ├── scripts/
│       ├── android/
│       └── capacitor.config.ts
├── docs/
│   ├── README-TECHNIQUE.md
│   ├── ROADMAP.md
│   └── SECURITY.md
└── README.md
```

## 4. Backend API

### Activate the Python environment

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\api
.\.venv\Scripts\Activate.ps1
```

### Start the API

```powershell
python -m uvicorn sentinel_api.main:app --reload --host 0.0.0.0 --port 8000
```

The API listens on port 8000.

Binding to `0.0.0.0` allows devices on the local network to reach the backend. It must not be used to expose the API to the public Internet.

### Run tests

```powershell
python -m pytest
```

### Important modules

- `main.py`: FastAPI application, API routes and access control.
- `models.py`: database models.
- `mobile_pairing.py`: mobile pairing and device management.
- `url_monitoring.py`: URL monitoring logic.
- `url_check_service.py` and `url_checker.py`: URL checking services.

Backend tests are located in `apps/api/tests/`.

## 5. Desktop application

### Install dependencies

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\web
npm install
```

### Start the development server

```powershell
npm run dev
```

### Production build

```powershell
npm run build
```

The desktop interface communicates with the backend.

The **Mobile Devices** section allows users to create pairing sessions, approve or reject devices, list registered devices and revoke access.

## 6. Mobile application

The mobile application uses Capacitor to package the React web application as a native Android application.

### Install dependencies

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\mobile
npm install
```

### Build the web application

```powershell
npm run build
```

### Synchronize Capacitor

```powershell
npm run cap:sync
```

This command rebuilds the mobile frontend and copies the generated assets into the Android project.

### Open Android Studio

```powershell
npm run android:open
```

The native Android project is located in `apps/mobile/android/`.

To generate the Android project for the first time only:

```powershell
npx cap add android
```

### Apply the Android V1 configuration

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\configure-android-v1.ps1
```

The script configures the camera permission, local-network HTTP communication and selected Android storage settings.

After making frontend changes, run:

```powershell
npm run cap:sync
```

Then rebuild and run the application from Android Studio.

## 7. Build a debug APK

From the Android project directory:

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\mobile\android

$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:Path = "$env:JAVA_HOME\bin;$env:Path"

.\gradlew.bat assembleDebug
```

The debug APK is generated at:

```text
apps/mobile/android/app/build/outputs/apk/debug/app-debug.apk
```

For public distribution, generate a signed APK using Android Studio.

Never commit Android signing keys or passwords to the repository.

## 8. Mobile pairing

The V1 pairing process works as follows:

1. The desktop application creates a pairing session.
2. A QR code contains the information required to identify that session.
3. The phone scans the QR code.
4. The phone submits a pairing request to the backend.
5. The desktop application displays the pending device.
6. The user approves or rejects the device.
7. After approval, the phone retrieves its individual device token.
8. The token is stored using native secure storage on Android.

Pairing codes are single-use and expire after 180 seconds.

Device tokens are stored as hashes in the database. The raw token is delivered to the phone only after desktop approval.

### Main mobile API routes

| Method | Route | Purpose |
|---|---|---|
| POST | `/api/mobile/pairings` | Create a pairing session |
| GET | `/api/mobile/pairings/{session_id}` | Retrieve pairing status |
| POST | `/api/mobile/pairings/{session_id}/approve` | Approve a device |
| POST | `/api/mobile/pairings/{session_id}/reject` | Reject a device |
| GET | `/api/mobile/devices` | List registered devices |
| POST | `/api/mobile/devices/{device_id}/revoke` | Revoke a device |
| POST | `/api/mobile/pairing-claims` | Submit a phone pairing request |
| GET | `/api/mobile/pairing-claims/{claim_id}/status` | Retrieve claim status |
| GET | `/api/mobile/me` | Retrieve current device information |
| POST | `/api/mobile/me/disconnect` | Disconnect the current device |
| GET | `/api/mobile/dashboard` | Retrieve the mobile dashboard |
| GET | `/api/mobile/projects/{project_id}` | Retrieve project details |

The pairing claim secret is sent through the `X-Sentinel-Claim-Secret` HTTP header.

## 9. Mobile security model and limitations

- Every mobile device must be approved from Sentinel Desktop.
- Each device has its own token.
- Devices can be revoked independently from the desktop application.
- Existing desktop API routes are not made accessible to remote devices.
- Mobile V1 is limited to read-only access and device disconnection.
- Project analysis and project modifications from mobile are not implemented in V1.

### Network limitation

Mobile V1 uses HTTP over a private local network. It does not provide end-to-end TLS encryption.

Therefore:

- Use a trusted private network.
- Do not use public Wi-Fi.
- Do not forward port 8000 from the Internet.
- Do not expose the API through a public address.
- Never publish device tokens in logs, screenshots or the Git repository.

## 10. Android versioning

The Android version configuration is located in:

`apps/mobile/android/app/build.gradle`

Inside `defaultConfig`:

- `versionCode`: Android's internal integer version. Increase it for every published update.
- `versionName`: user-visible version string, such as `1.0.0`.

Example:

```gradle
defaultConfig {
    versionCode 1
    versionName "1.0.0"
}
```

## 11. GitHub releases

Before publishing a release:

1. Verify the current Git branch.
2. Run the backend test suite.
3. Build the desktop frontend.
4. Build the mobile frontend.
5. Synchronize Capacitor.
6. Generate a signed APK.
7. Test installation and startup on a real Android device.
8. Create a GitHub Release with the appropriate version tag.
9. Attach the APK to the release.

The APK is a release artifact and should not be committed to the source repository.

Never commit:

- Android signing keys (`.jks`, `.keystore`, `.p12`).
- Private certificates (`.pem`).
- Environment files containing secrets.
- Device tokens.
- `local.properties`.
- Python virtual environments.
- `node_modules/`.
- Generated build output.

## 12. Troubleshooting

### The phone cannot connect to the backend

- Confirm that the PC and phone use the same private Wi-Fi network.
- Confirm that the backend listens on `0.0.0.0:8000`.
- Check the local IP address included in the pairing QR code.
- Confirm that Windows Firewall allows Python on private networks.

### QR scanning does not work

- Check that camera permission is granted.
- Check whether the QR code has expired.
- Generate a new pairing QR code.

### Gradle cannot find Java

In PowerShell:

```powershell
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
java -version
```

### Mobile changes are not visible on the phone

Rebuild and synchronize the mobile project:

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\mobile
npm run cap:sync
```

Then rebuild and run the Android application from Android Studio.

---

Technical reference for Sentinel. Keep this document updated whenever the architecture, API routes or application features change.