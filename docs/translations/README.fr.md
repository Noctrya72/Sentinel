# Sentinel

**Project Guardian**

Sentinel est une plateforme de surveillance et de diagnostic de projets logiciels, associant une application de bureau à une application Android complémentaire.

## Fonctionnalités

- Analyse et diagnostic de projets logiciels.
- Vérification de la qualité du code.
- Analyse de configuration et des dépendances.
- Surveillance et vérification des URL.
- Historique des contrôles et export des diagnostics.
- Consultation mobile des projets.
- Appairage mobile par QR code avec approbation depuis le PC.

## Sentinel Mobile

Sentinel Mobile est l'application Android complémentaire de Sentinel Desktop.

**[Consulter les versions de Sentinel](https://github.com/Noctrya72/Sentinel/releases)**

Chaque version stable disposera de son propre APK dans la Release GitHub correspondante.

### Première connexion

1. Démarrer Sentinel Desktop sur l'ordinateur.
2. Connecter l'ordinateur et le téléphone au même réseau Wi-Fi privé de confiance.
3. Ouvrir la rubrique **Appareils mobiles** dans Sentinel Desktop.
4. Générer un QR code d'appairage.
5. Scanner le QR code avec Sentinel Mobile.
6. Approuver le nouvel appareil depuis le PC.

Après approbation, le téléphone peut accéder aux informations autorisées par Sentinel.

> Sentinel Mobile V1 est principalement en lecture seule. Les analyses et les modifications de projets restent effectuées depuis Sentinel Desktop.

## Installation depuis les sources

Les instructions suivantes concernent l'environnement de développement Windows.

### Backend

Dans une première fenêtre PowerShell :

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\api
.\.venv\Scripts\Activate.ps1
python -m uvicorn sentinel_api.main:app --reload --host 0.0.0.0 --port 8000
```

### Interface PC

Dans une deuxième fenêtre PowerShell :

```powershell
cd C:\sentinel\sentinel-phase5-dev\apps\web
npm install
npm run dev
```

Ouvrir ensuite l'adresse locale indiquée par Vite.

## Sécurité réseau

- Utiliser uniquement un réseau privé de confiance pour l'appairage.
- Ne pas exposer le port 8000 sur Internet.
- Ne pas utiliser de Wi-Fi public ou invité.
- Ne pas configurer de redirection du port 8000 sur le routeur.

**Important :** Mobile V1 utilise HTTP sur le réseau local. La communication ne bénéficie pas d'un chiffrement TLS de bout en bout.

## Documentation

- [Documentation technique](README-TECHNIQUE.fr.md)
- [Modèle de sécurité](SECURITY.fr.md)
- [Feuille de route](ROADMAP.fr.md)

## Langues

- English : [Original documentation](../../README.md)
- Français : documentation actuelle.

## Projet

[Dépôt GitHub : Noctrya72/Sentinel](https://github.com/Noctrya72/Sentinel)

Sentinel est un projet en développement. Les fonctionnalités et les interfaces peuvent évoluer entre les versions.