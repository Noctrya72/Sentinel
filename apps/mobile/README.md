# Sentinel Mobile (V1)

Companion mobile read-only for Sentinel Desktop. Android is the first target; the app is built with Capacitor 9 and React/TypeScript.

## Requirements

- Node.js 24+
- Android Studio 2026.1.4+
- Android SDK Platform 26+
- A physical Android phone connected to the same trusted private Wi-Fi as the PC running Sentinel Desktop

## Install and build

From this directory:

```powershell
npm install
npm run build
npx cap add android
powershell -ExecutionPolicy Bypass -File .\scripts\configure-android-v1.ps1
npm run cap:sync
npm run android:open
```

Build and run the app from Android Studio. `npx cap add android` is a one-time operation. After later web-code changes, run `npm run cap:sync` again.

## Pair with Sentinel Desktop

1. Start the Sentinel API on the PC with `python -m uvicorn sentinel_api.main:app --reload --host 0.0.0.0`.
2. Start the Sentinel web UI as usual on the PC.
3. Connect the phone and PC to the same trusted private Wi-Fi (not a guest network).
4. In Sentinel Desktop, open **Appareils mobiles** and create a QR code.
5. In Sentinel Mobile, scan the QR code. The PC displays a pending device request; approve it only if the device name is the phone you are pairing.
6. The app stores its own revocable token in native secure storage and opens its read-only dashboard.

The QR payload is single-use, expires after 180 seconds, and is accepted only for an RFC1918 private IPv4 address over HTTP or an HTTPS server URL. The QR does not contain the permanent device token.

## V1 security boundary

- The phone can read dashboard/project monitoring data only. It cannot change source files, schedules, projects, or repair proposals.
- Desktop approval is mandatory. Each phone has a separate token and can be revoked in Desktop.
- The API stores only hashes of pairing codes, claim secrets, and device tokens. A newly issued token is delivered once from in-memory storage after approval.
- The Android script enables cleartext traffic only because V1 uses HTTP over the private LAN. This is **not end-to-end encrypted**. Never pair on public/guest Wi-Fi, do not port-forward the Sentinel port, and never expose the API to the public Internet.
- The backend denies non-local access to all existing desktop routes; only one-time pairing and authenticated read-only mobile routes are allowed remotely.
- Before any remote/cloud mode, add HTTPS with certificate pinning and a stronger network identity/trust model.

The browser preview uses session-only storage for development and is not a production credential store.
