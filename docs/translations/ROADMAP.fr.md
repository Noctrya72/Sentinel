# Feuille de route

- [x] Phase 1 — Fondations : structure du dépôt, API locale, SQLite, interface adaptative et enregistrement des projets.
- [ ] Phase 2 — Moteur de surveillance : vérifications HTTP, vérifications navigateur, planifications et constats.
  - [x] Premier scanner de structure de projet en lecture seule (inventaire des fichiers, extensions et indicateurs technologiques).
  - [x] Sélection de fichiers texte et enregistrement des références d'URL avec le fichier source et le numéro de ligne.
  - [x] Vérifications planifiées de disponibilité des URL deux fois par jour avec des horaires propres à chaque projet (désactivées par défaut).
  - [x] Persistance de l'historique des exécutions de vérification d'URL et des instantanés de résultats par URL.
  - [x] Détection des modifications des fichiers sélectionnés et actualisation automatique des références d'URL.
  - [ ] Améliorer la classification de l'état des URL et la stratégie de nouvelles tentatives en cas d'échec temporaire.
  - [ ] Persister l'historique des analyses structurelles et enrichir l'analyse des manifestes et des dépendances.
- [ ] Phase 3 — Diagnostic par IA : interface fournisseur, adaptateur Ollama et propositions fondées sur des éléments vérifiables.
- [ ] Phase 4 — Réparation sécurisée : worktree isolé, revue des correctifs, tests et retour arrière.
- [ ] Phase 5 — Tableau de bord complet : constats, fil d'activité et processus d'approbation/révocation.
- [ ] Phase 6 — Profil ALPÉLYS : stations, webcams, cartes, météo, Supabase et Cloudflare.
- [ ] Phase 7 — Packaging et publication communautaire.

- [x] Sentinel Mobile V1 — Fondations : application Capacitor, appairage QR à usage unique avec approbation depuis le PC, identifiants par appareil, révocation, tableau de bord des projets en lecture seule et historique.
- [ ] Sentinel Mobile V2 — Notifications push, revue des propositions de réparation, processus d'acceptation/refus/révocation et accès distant HTTPS avec épinglage de certificat.