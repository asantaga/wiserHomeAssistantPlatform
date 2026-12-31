# Wiser Home pour Home Assistant

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · **Français** · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home intègre à Home Assistant les appareils associés aux hubs Wiser compatibles de Drayton et Schneider Electric. L’intégration communique avec le hub sur votre réseau local.

Selon votre hub et les appareils associés, vous pouvez piloter le chauffage et l’eau chaude, les éclairages et variateurs, les stores et volets, les prises connectées et la recharge des véhicules électriques. Home Assistant peut aussi suivre la consommation des appareils compatibles, comme les compteurs PowerTag.

Installez **Wiser Home** depuis Home Assistant Marketplace ou le Community Store (HACS). Pour essayer les versions bêta, activez les préversions dans la fiche du dépôt. Pour une installation manuelle depuis la branche `dev`, suivez les instructions du wiki.

**Cette intégration nécessite Home Assistant 2026.7 ou une version ultérieure.**

Consultez notre [wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki) pour en savoir plus sur l’intégration.

[Obtenir l’empreinte du certificat du hub et configurer le HTTPS vérifié](docs/verified-https.md).

Retrouvez la communauté sur le [forum Home Assistant](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Nouveautés de la version 2027.01.0

Avec la version `2027.01.0`, l’intégration prend le nom **Wiser Home** et adopte une numérotation calendaire. Voici les principaux changements depuis la version `4.1.2`.

- **Tarifs d’électricité et suivi énergétique.** Consultez le prix actuel, la moyenne journalière, les plages tarifaires du jour et les prévisions disponibles. Les PowerTag triphasés compatibles fournissent davantage de mesures par phase. La tension et l’intensité prennent en charge les statistiques à long terme. [Configurer les tarifs](docs/tariffs.md)
- **Programmes intelligents pour les prises et les bornes de recharge.** Consultez les programmes générés par votre hub Wiser pour les prises et la recharge des véhicules électriques. Le panneau signale l’indisponibilité du hub et s’actualise lors de sa reconnexion. Les interrupteurs de recharge sont disponibles pour les bornes qui signalent les deux états de commande. [Programmes intelligents](docs/smart-schedules.md)
- **Confort saisonnier des volets.** Les hubs compatibles de deuxième génération et ultérieurs proposent un mode Confort saisonnier pour tout le hub et des réglages par volet. Selon le matériel, l’intégration affiche aussi la position cible, la pièce de référence, le type de protection, la façade et les températures extérieures actuelles et prévues.
- **Chauffage et mode passif.** L’avance du programme applique les limites du mode passif de la plage choisie, y compris au lever ou au coucher du soleil. Utilisez le bouton du calendrier de la carte Wiser Controls pour lancer ou annuler une avance. L’annulation des dérogations gère plus fiablement les mises à jour en attente. Les automatisations peuvent détecter une avance active grâce au nouvel attribut climatique `schedule_advanced`.
- **Commandes du thermostat et traductions.** Les cartes Thermostat natives peuvent afficher l’humidité de la pièce et régler l’intensité du halo de chauffe. Wiser utilise les traductions Home Assistant pour les états, les préréglages, les diagnostics et les panneaux.
- **Connexion aux hubs.** Configurez le HTTPS vérifié pour chaque hub. Si l’adresse IP d’un hub configuré change, l’intégration peut se reconnecter après l’avoir redécouvert. [Configurer le HTTPS vérifié](docs/verified-https.md)

### Mise à niveau depuis la version 4.1.2

- **Home Assistant 2026.7 ou une version ultérieure est nécessaire.**
- **Vérifiez les automatisations, modèles et tableaux de bord qui utilisent les valeurs brutes de Wiser.** Plusieurs états, identifiants de préréglages et attributs utilisent des clés en minuscules. Certains attributs marche/arrêt sont désormais booléens et le format de certains attributs de date et de diagnostic a changé. Mettez à jour les références aux anciens identifiants des interrupteurs de confort d’été et de confort saisonnier des volets s’ils sont utilisés. [Changements d’états et d’attributs](CHANGELOG.md#v420b0) · [Changements des préréglages](CHANGELOG.md#v420b4)
- **Déplacez les fichiers de programmes dans `<config>/wiser/schedules`** et adaptez les automatisations qui indiquent des noms de fichiers. L’importation et l’exportation de programmes, la modification des programmes partagés et le réglage des paramètres OpenTherm nécessitent des droits d’administration quand un utilisateur lance ces actions. [Programmes et autorisations](CHANGELOG.md#v420b4)

Consultez le [journal des modifications](CHANGELOG.md#v2027010) pour la liste complète des changements depuis `4.1.2`.

## Installation

[![Ouvrir Wiser Home dans le Community Store de Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Journal des modifications

Retrouvez l’historique complet dans [CHANGELOG.md](CHANGELOG.md).

Les versions antérieures à v3.3.5 sont répertoriées [dans le wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Créer un paquet

Consultez la section [Créer un paquet](CONTRIBUTING.md#building-a-package) du guide de contribution.

## Contribuer

Les signalements, les pull requests et les corrections sont les bienvenus. Basez votre pull request sur la branche `dev`, où se déroule le développement.

Le fichier [CONTRIBUTING.md](CONTRIBUTING.md) explique comment signaler un problème, configurer un environnement de développement, exécuter les tests et préparer une pull request pour sa fusion.

L’équipe de l’intégration Wiser Home
