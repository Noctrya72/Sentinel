# Sentinel — Documentation technique

**Project Guardian**

Ce document décrit l'architecture, l'environnement de développement, l'API, l'application mobile, le modèle de sécurité et le processus de publication de Sentinel.

## 1. Architecture

Sentinel comprend trois applications principales :

| Composant | Dossier | Technologies |
|---|---|---|
| API backend | `apps/api/` | Python, FastAPI, SQLite |
| Application PC | `apps/web/` | React, TypeScript, Vite |
| Application mobile | `apps/mobile/` | React, TypeScript, Vite, Capacitor |

Le backend centralise les données, les opérations de surveillance et les diagnostics. Les applications PC et mobile communiquent avec lui.

La V1 mobile est un client compagnon en lecture seule. Elle n'implémente pas de moteur d'analyse distinct.

## 2. Prérequis de développement

L'environnement de développement actuel utilise :

- Windows 10 ou 11.
- Python 3.13.
- Node.js 24 ou supérieur.
- npm.
- Git.
- Android Studio et Android SDK.
- Java Runtime fourni avec Android Studio (JBR).

Configuration Android actuelle :

- Capacitor 9.
- Android Gradle Plugin 9.3.0.
- Gradle Wrapper 9.8.2.
- SDK Android minimum : 26.

Vérifier la compatibilité de ces versions avant toute mise à jour de la chaîne d'outils Android.

## 3. Structure du dépôt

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

### Activer l'environnement Python

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\api
.\.venv\Scripts\Activate.ps1
```

### Démarrer l'API

```powershell
python -m uvicorn sentinel_api.main:app --reload --host 0.0.0.0 --port 8000
```

L'API écoute sur le port 8000.

L'écoute sur `0.0.0.0` permet aux appareils du réseau local de joindre le backend. Elle ne doit pas servir à exposer l'API sur Internet.

### Exécuter les tests

```powershell
python -m pytest
```

### Modules importants

- `main.py` : application FastAPI, routes et contrôle des accès.
- `models.py` : modèles de données.
- `mobile_pairing.py` : appairage et gestion des appareils mobiles.
- `url_monitoring.py` : logique de surveillance des URL.
- `url_check_service.py` et `url_checker.py` : services de vérification des URL.

Les tests du backend se trouvent dans `apps/api/tests/`.

## 5. Application de bureau

### Installer les dépendances

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\web
npm install
```

### Démarrer le serveur de développement

```powershell
npm run dev
```

### Générer le build de production

```powershell
npm run build
```

L'interface de bureau communique avec le backend.

La rubrique **Appareils mobiles** permet de créer des sessions d'appairage, d'approuver ou de refuser des appareils, de les répertorier et de révoquer leur accès.

## 6. Application mobile

L'application mobile utilise Capacitor pour intégrer l'application React dans une application Android native.

### Installer les dépendances

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\mobile
npm install
```

### Construire l'application web

```powershell
npm run build
```

### Synchroniser Capacitor

```powershell
npm run cap:sync
```

Cette commande reconstruit l'interface mobile et copie les fichiers générés dans le projet Android.

### Ouvrir Android Studio

```powershell
npm run android:open
```

Le projet Android natif se trouve dans `apps/mobile/android/`.

Pour générer le projet Android pour la première fois uniquement :

```powershell
npx cap add android
```

### Appliquer la configuration Android V1

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\configure-android-v1.ps1
```

Ce script configure notamment la permission caméra, la communication HTTP sur le réseau local et certains paramètres de stockage Android.

Après toute modification du frontend mobile :

```powershell
npm run cap:sync
```

Reconstruire ensuite l'application depuis Android Studio.

## 7. Générer un APK de débogage

Depuis le dossier du projet Android :

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\mobile\android

$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:Path = "$env:JAVA_HOME\bin;$env:Path"

.\gradlew.bat assembleDebug
```

L'APK de débogage est généré ici :

```text
apps/mobile/android/app/build/outputs/apk/debug/app-debug.apk
```

Pour une distribution publique, générer un APK signé avec Android Studio.

Ne jamais ajouter les clés de signature Android au dépôt.

## 8. Appairage mobile

Le processus d'appairage V1 fonctionne ainsi :

1. L'application PC crée une session d'appairage.
2. Un QR code contient les informations nécessaires pour identifier cette session.
3. Le téléphone scanne le QR code.
4. Le téléphone transmet une demande d'appairage au backend.
5. L'application PC affiche l'appareil en attente.
6. L'utilisateur approuve ou refuse l'appareil.
7. Après approbation, le téléphone récupère son jeton individuel.
8. Le jeton est conservé dans le stockage sécurisé natif Android.

Les codes d'appairage sont à usage unique et expirent après 180 secondes.

Les jetons des appareils sont enregistrés sous forme hachée dans la base de données. Le jeton brut est transmis au téléphone uniquement après approbation depuis le PC.

### Principales routes API mobiles

| Méthode | Route | Fonction |
|---|---|---|
| POST | `/api/mobile/pairings` | Créer une session d'appairage |
| GET | `/api/mobile/pairings/{session_id}` | Consulter le statut d'une session |
| POST | `/api/mobile/pairings/{session_id}/approve` | Approuver un appareil |
| POST | `/api/mobile/pairings/{session_id}/reject` | Refuser un appareil |
| GET | `/api/mobile/devices` | Lister les appareils enregistrés |
| POST | `/api/mobile/devices/{device_id}/revoke` | Révoquer un appareil |
| POST | `/api/mobile/pairing-claims` | Envoyer une demande depuis le téléphone |
| GET | `/api/mobile/pairing-claims/{claim_id}/status` | Consulter le statut de la demande |
| GET | `/api/mobile/me` | Informations sur l'appareil actuel |
| POST | `/api/mobile/me/disconnect` | Déconnecter l'appareil actuel |
| GET | `/api/mobile/dashboard` | Charger le tableau de bord mobile |
| GET | `/api/mobile/projects/{project_id}` | Consulter les détails d'un projet |

Le secret de la demande d'appairage est transmis dans l'en-tête HTTP `X-Sentinel-Claim-Secret`.

## 9. Modèle de sécurité et limites mobiles

- Chaque appareil mobile doit être approuvé depuis Sentinel Desktop.
- Chaque appareil possède son propre jeton.
- Les appareils peuvent être révoqués indépendamment depuis le PC.
- Les routes API desktop existantes ne sont pas ouvertes aux appareils distants.
- La V1 mobile est limitée à la consultation et à la déconnexion.
- Le lancement d'analyses et la modification des projets depuis le téléphone ne sont pas implémentés dans la V1.

### Limitation réseau

Mobile V1 utilise HTTP sur un réseau local privé. Il n'y a pas de chiffrement TLS de bout en bout.

En conséquence :

- Utiliser un réseau privé de confiance.
- Ne pas utiliser de Wi-Fi public.
- Ne pas rediriger le port 8000 depuis Internet.
- Ne pas exposer l'API par une adresse publique.
- Ne jamais publier les jetons d'appareils dans les logs, captures d'écran ou le dépôt Git.

## 10. Version Android

La configuration de la version Android se trouve dans :

`apps/mobile/android/app/build.gradle`

Dans `defaultConfig` :

- `versionCode` : numéro entier interne à Android. Il doit être augmenté à chaque nouvelle publication.
- `versionName` : numéro de version visible par l'utilisateur, par exemple `1.0.0`.

Exemple :

```gradle
defaultConfig {
    versionCode 1
    versionName "1.0.0"
}
```

## 11. Publications GitHub

Avant une publication :

1. Vérifier la branche Git actuelle.
2. Exécuter les tests backend.
3. Compiler l'application PC.
4. Compiler l'application mobile.
5. Synchroniser Capacitor.
6. Générer un APK signé.
7. Tester l'installation et le démarrage sur un véritable appareil Android.
8. Créer une Release GitHub avec le tag de version approprié.
9. Joindre l'APK à la Release.

L'APK est un artefact de publication. Il ne doit pas être ajouté au dépôt source.

Ne jamais publier :

- Les clés de signature Android (`.jks`, `.keystore`, `.p12`).
- Les certificats privés (`.pem`).
- Les fichiers d'environnement contenant des secrets.
- Les jetons des appareils.
- `local.properties`.
- Les environnements virtuels Python.
- `node_modules/`.
- Les fichiers générés lors des compilations.

## 12. Dépannage

### Le téléphone ne parvient pas à joindre le backend

- Vérifier que le PC et le téléphone utilisent le même Wi-Fi privé.
- Vérifier que le backend écoute sur `0.0.0.0:8000`.
- Vérifier l'adresse IP locale inscrite dans le QR code.
- Vérifier que le pare-feu Windows autorise Python sur les réseaux privés.

### Le scan QR ne fonctionne pas

- Vérifier que l'autorisation caméra est accordée.
- Vérifier si le QR code a expiré.
- Générer un nouveau QR code.

### Gradle ne trouve pas Java

Dans PowerShell :

```powershell
$env:JAVA_HOME = "C:\Program Files\Android\Android Studio\jbr"
$env:Path = "$env:JAVA_HOME\bin;$env:Path"
java -version
```

### Les dernières modifications ne sont pas visibles sur le téléphone

Reconstruire et synchroniser le projet mobile :

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\mobile
npm run cap:sync
```

Reconstruire et relancer ensuite l'application Android depuis Android Studio.

---

Documentation technique de référence de Sentinel. Ce document doit être mis à jour lorsque l'architecture, les routes API ou les fonctionnalités évoluent.