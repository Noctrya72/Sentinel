# Modèle de sécurité

Sentinel pourra éventuellement lire les fichiers sources d'un projet et proposer des modifications de code. L'agent, les plugins, les sorties des modèles, les pages web, les fichiers du dépôt et les résultats des outils doivent être considérés comme des sources non fiables.

Prérequis avant d'activer des réparations autonomes :

- Définir des listes d'autorisation du système de fichiers pour chaque projet ; ne jamais accorder par défaut un accès à l'ensemble du disque.
- Utiliser des espaces de travail ou des conteneurs isolés, une exécution sans privilèges administrateur ainsi que des limites de ressources et de durée.
- Ne pas monter par défaut de secrets ni de fichiers d'environnement dans les espaces de travail de l'agent.
- Définir des autorisations explicites pour l'accès réseau, l'installation de paquets, les opérations Git push et le déploiement.
- Fournir des différences de code lisibles par un humain et des événements d'audit en ajout uniquement.
- Exécuter des tests et des vérifications de santé avant d'appliquer un correctif.
- Prévoir un retour arrière atomique et tester les procédures de récupération.
- Se protéger contre les injections de prompt présentes dans les pages web, issues, documents ou contenus des dépôts.

Ne jamais exécuter des commandes arbitraires copiées depuis un site web ou une réponse de modèle sans validation préalable par une politique de sécurité.

## Limites réseau de la surveillance des URL

Le module de surveillance des URL contacte uniquement les adresses extraites des fichiers explicitement sélectionnés par l'utilisateur.

Les métadonnées des fichiers sélectionnés sont vérifiées toutes les 30 secondes. Le contenu des fichiers n'est relu que lorsque leur taille ou leur date de modification change.

Les vérifications HTTP :

- Désactivent les proxys définis dans l'environnement.
- Limitent la concurrence et la durée des requêtes.
- Demandent une seule plage d'octets.
- Ne consomment pas le corps des réponses.
- Suivent les redirections manuellement.
- Vérifient à nouveau chaque destination de redirection.
- Bloque les adresses localhost, privées, de liaison locale ou réservées, les noms d'hôtes locaux, les identifiants intégrés et les ports non standards.

La résolution DNS est vérifiée avant chaque requête, mais le client effectue sa propre résolution lors de la connexion. Le DNS rebinding reste donc un risque résiduel.

Utiliser Sentinel uniquement dans un environnement réseau de confiance et ne pas considérer cette vérification comme un scanner de sécurité.

## Appairage mobile (V1)

- Une invitation d'appairage est générée uniquement depuis l'interface PC locale, expire après 180 secondes et ne peut être utilisée qu'une fois. Seule l'interface PC peut approuver ou refuser l'appareil en attente.
- Les codes d'appairage, secrets de demande et jetons d'appareils sont des valeurs aléatoires à forte entropie. SQLite ne stocke que leurs empreintes hachées. Un nouveau jeton d'appareil est conservé en mémoire du processus jusqu'à sa récupération unique par le téléphone. Un redémarrage du serveur pendant cette période impose de recommencer l'appairage.
- Chaque téléphone possède un jeton indépendant et peut être révoqué depuis l'application PC. L'application mobile est en lecture seule dans la V1.
- Le trafic API non local est refusé, à l'exception des routes de demande et de statut d'appairage à usage unique ainsi que des routes mobiles de lecture authentifiées par jeton. Les API existantes de projets, de diagnostics et d'écriture restent réservées à l'accès local.
- La V1 utilise HTTP sur un réseau local privé de confiance afin que le téléphone puisse joindre l'instance PC sans relais public. HTTP ne protège pas le contenu des requêtes et réponses contre un appareil hostile présent sur le même Wi-Fi. Ne jamais effectuer d'appairage sur un réseau public ou invité, ne jamais configurer de redirection de port sur le routeur et ne pas activer l'accès distant depuis Internet. Ajouter HTTPS avec épinglage de certificat avant de prendre en charge des réseaux non fiables.
- Sur Android, les identifiants des appareils sont stockés par le plugin de stockage sécurisé, adossé à Android Keystore. Sur iOS, ils utilisent le Trousseau (Keychain). L'aperçu navigateur utilise uniquement un stockage limité à la session et ne constitue pas un stockage de secrets adapté à la production.