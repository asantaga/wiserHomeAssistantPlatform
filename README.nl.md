# Wiser Home voor Home Assistant

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · **Nederlands** · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home koppelt apparaten die zijn verbonden met compatibele Wiser-hubs van Drayton en Schneider Electric aan Home Assistant. De integratie communiceert via je lokale netwerk met de hub.

Afhankelijk van je hub en aangesloten apparaten kun je verwarming en warm water, verlichting en dimmers, zonwering en rolluiken, slimme stekkers en het laden van elektrische auto's bedienen. Home Assistant kan ook het energieverbruik van ondersteunde apparaten zoals PowerTag-meters bijhouden.

Installeer **Wiser Home** via Home Assistant Marketplace of de Community Store (HACS). Schakel voorlopige versies in bij de vermelding van de repository om bètaversies te proberen. Volg voor een handmatige installatie vanaf de `dev`-branch de instructies in de wiki.

**Deze integratie vereist Home Assistant 2026.7 of nieuwer.**

Meer informatie over de integratie vind je in de [wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki).

[De certificaatvingerafdruk van je hub opvragen en geverifieerde HTTPS instellen](docs/verified-https.md).

Praat mee op het [Home Assistant-forum](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Nieuw in 2027.01.0

Met versie `2027.01.0` krijgt de integratie de naam **Wiser Home** en stapt deze over op kalenderversies. Dit zijn de belangrijkste wijzigingen sinds `4.1.2`.

- **Elektriciteitstarieven en energiemonitoring.** Bekijk de huidige stroomprijs, het daggemiddelde, de tariefperioden van vandaag en beschikbare prijsvoorspellingen. Ondersteunde driefasige PowerTags geven meer meetwaarden per fase. Voor spanning en stroomsterkte zijn langetermijnstatistieken beschikbaar. [Tarieven instellen](docs/tariffs.md)
- **Slimme schema's voor stekkers en laadpunten.** Bekijk de schema's die je Wiser-hub maakt voor stekkers en het laden van elektrische auto's. Het paneel meldt wanneer de hub onbereikbaar is en ververst zodra de verbinding terugkeert. Laadschakelaars zijn beschikbaar voor laadpunten die beide ondersteunde bedieningsstanden rapporteren. [Slimme schema's](docs/smart-schedules.md)
- **Seizoenscomfort voor rolluiken.** Ondersteunde hubs vanaf de tweede generatie bieden een hubbrede seizoenscomfortmodus en instellingen per rolluik. Waar beschikbaar toont de integratie ook de doelpositie, referentieruimte, het type zonwering, de gevel en de huidige en verwachte buitentemperatuur.
- **Verwarming en passieve modus.** Bij het vervroegen van het schema gelden de grenzen van de passieve modus voor de gekozen periode, ook bij zonsopkomst of zonsondergang. Gebruik de kalenderknop op de Wiser Controls-kaart om een schema te vervroegen of die vervroeging te annuleren. Het annuleren van overrides verwerkt openstaande updates betrouwbaarder. Automatiseringen kunnen een actieve vervroeging herkennen aan het nieuwe klimaatkenmerk `schedule_advanced`.
- **Thermostaatbediening en vertalingen.** Ingebouwde thermostaatkaarten kunnen de luchtvochtigheid in de kamer tonen en de gloed van de verwarmingsachtergrond aanpassen. Wiser gebruikt Home Assistant-vertalingen voor entiteitsstatussen, voorinstellingen, diagnoses en panelen.
- **Hubverbindingen.** Stel per hub geverifieerde HTTPS in. Als het IP-adres van een geconfigureerde hub verandert, kan de integratie opnieuw verbinding maken wanneer de hub opnieuw wordt gevonden. [Geverifieerde HTTPS instellen](docs/verified-https.md)

### Upgraden vanaf 4.1.2

- **Home Assistant 2026.7 of nieuwer is vereist.**
- **Controleer automatiseringen, sjablonen en dashboards die ruwe Wiser-waarden gebruiken.** Verschillende statussen, voorinstellings-ID's en kenmerken gebruiken nu sleutels in kleine letters. Sommige aan/uit-kenmerken zijn booleaans en enkele datum- en diagnosekenmerken hebben een ander formaat. Werk verwijzingen naar oude ID's van de rolluikschakelaars voor zomercomfort en seizoenscomfort bij als je die gebruikte. [Wijzigingen aan statussen en kenmerken](CHANGELOG.md#v420b0) · [Wijzigingen aan klimaatvoorinstellingen](CHANGELOG.md#v420b4)
- **Verplaats schemabestanden naar `<config>/wiser/schedules`** en pas automatiseringen aan waarin bestandsnamen staan. Als een gebruiker een actie uitvoert, zijn beheerdersrechten vereist voor het importeren of exporteren van schemabestanden, het bewerken van gedeelde schema's en het wijzigen van OpenTherm-parameters. [Wijzigingen aan schema's en machtigingen](CHANGELOG.md#v420b4)

Bekijk het [wijzigingslogboek](CHANGELOG.md#v2027010) voor alle wijzigingen sinds `4.1.2`.

## Installeren

[![Wiser Home openen in de Home Assistant Community Store](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Wijzigingslogboek

In [CHANGELOG.md](CHANGELOG.md) staat de volledige versiegeschiedenis.

Versies van vóór v3.3.5 staan [in de wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Een pakket bouwen

Zie [Een pakket bouwen](CONTRIBUTING.md#building-a-package) in de handleiding voor bijdragen.

## Bijdragen

Probleemmeldingen, pull requests en bugfixes zijn welkom. Baseer je pull request op de `dev`-branch, waar de ontwikkeling plaatsvindt.

In [CONTRIBUTING.md](CONTRIBUTING.md) lees je hoe je een bug meldt, een ontwikkelomgeving inricht, de tests uitvoert en een pull request voorbereidt om samen te voegen.

Het Wiser Home-integratieteam
