# Sentinel

**Project Guardian**

Sentinel is a source-available project monitoring and diagnostics platform. It combines a desktop application with an Android companion app to help developers monitor and inspect their software projects.

## Features

- Project scanning and diagnostics.
- Code quality and configuration analysis.
- Dependency monitoring.
- URL extraction and availability checks.
- Monitoring history and diagnostic exports.
- Mobile project dashboard.
- QR-code device pairing with desktop approval.
- Individual mobile device management and revocation.

## Sentinel Mobile

Sentinel Mobile is the Android companion app for Sentinel Desktop.

**[Browse Sentinel Releases](https://github.com/Noctrya72/Sentinel/releases)**

When a stable version is published, its APK will be available in the corresponding GitHub Release.

### First-time setup

1. Start Sentinel Desktop on your computer.
2. Connect your computer and Android phone to the same trusted private Wi-Fi network.
3. Open **Mobile Devices** in Sentinel Desktop.
4. Generate a pairing QR code.
5. Scan the QR code using Sentinel Mobile.
6. Approve the new device on your computer.

Once approved, the phone can access the information made available by Sentinel.

> Sentinel Mobile V1 is primarily read-only. Project analysis and project modifications are still performed from Sentinel Desktop.

## Development setup

The following instructions describe the Windows development environment.

### Backend

Open a PowerShell terminal:

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\api
.\.venv\Scripts\Activate.ps1
python -m uvicorn sentinel_api.main:app --reload --host 0.0.0.0 --port 8000
```

### Desktop frontend

Open a second PowerShell terminal:

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\web
npm install
npm run dev
```

Open the local URL displayed by Vite.

## Network security

- Use a trusted private network for mobile pairing.
- Do not expose port 8000 to the Internet.
- Do not use public or guest Wi-Fi for pairing.
- Do not configure router port forwarding for the Sentinel API.

**Important:** Mobile V1 uses HTTP over the local network. It does not provide end-to-end TLS encryption.

## Languages

- English: original documentation.
- [Français](docs/translations/README.fr.md)

French translations:
- [Technical documentation](docs/translations/README-TECHNIQUE.fr.md)
- [Security model](docs/translations/SECURITY.fr.md)
- [Roadmap](docs/translations/ROADMAP.fr.md)
## Documentation

- [Technical documentation](docs/README-TECHNIQUE.md)
- [Security documentation](docs/SECURITY.md)
- [Project roadmap](docs/ROADMAP.md)

## Repository

[GitHub: Noctrya72/Sentinel](https://github.com/Noctrya72/Sentinel)

Sentinel is under active development. Features and interfaces may change between versions.