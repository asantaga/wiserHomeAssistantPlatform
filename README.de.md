# Wiser Home für Home Assistant

[English](README.md) · [Dansk](README.da.md) · **Deutsch** · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home bindet Geräte, die mit kompatiblen Wiser Hubs von Drayton und Schneider Electric verbunden sind, in Home Assistant ein. Die Integration kommuniziert über dein lokales Netzwerk mit dem Hub.

Je nach Hub und angeschlossenen Geräten kannst du Heizung, Warmwasser, Lampen und Dimmer, Jalousien und Rollläden, smarte Steckdosen und das Laden von Elektroautos steuern. Home Assistant kann außerdem den Energieverbrauch unterstützter Geräte wie PowerTag-Zähler erfassen.

Installiere **Wiser Home** über den Home Assistant Marketplace oder den Community Store (HACS). Aktiviere Vorabversionen im Store-Eintrag des Repositorys, wenn du Betaversionen ausprobieren möchtest. Die Anleitung zur manuellen Installation aus dem Branch `dev` findest du im Wiki.

**Diese Integration erfordert Home Assistant 2026.7 oder neuer.**

Weitere Informationen findest du in unserem [Wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki).

[Zertifikatfingerabdruck des Hubs ermitteln und verifiziertes HTTPS einrichten](docs/verified-https.md).

Im [Forum von Home Assistant](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965) kannst du dich mit der Community austauschen.

## Was ist neu in 2027.01.0?

Mit Version `2027.01.0` erhält die Integration den Namen **Wiser Home** und wechselt zu kalenderbasierter Versionierung. Hier sind die wichtigsten Änderungen seit `4.1.2`.

- **Stromtarife und Energieüberwachung.** Sieh dir den aktuellen und den durchschnittlichen Tagesstrompreis, die heutigen Tarifintervalle und verfügbare Preisprognosen an. Unterstützte dreiphasige PowerTag-Zähler liefern mehr Messwerte pro Phase. Für Spannung und Stromstärke sind Langzeitstatistiken verfügbar. [Tarife einrichten](docs/tariffs.md)
- **Intelligente Zeitpläne für Steckdosen und Ladestationen.** Sieh dir die Zeitpläne an, die dein Wiser Hub für Steckdosen und das Laden von Elektroautos erstellt. Das Panel meldet, wenn der Hub nicht verfügbar ist, und aktualisiert sich nach der Wiederverbindung. Schalter zum Steuern des Ladevorgangs stehen bei Ladestationen zur Verfügung, die beide Steuerzustände melden. [Intelligente Zeitpläne](docs/smart-schedules.md)
- **Saisonaler Komfort für Rollläden.** Unterstützte Hubs ab der zweiten Generation bieten einen gemeinsamen saisonalen Komfortmodus und Einstellungen pro Rollladen. Soweit verfügbar, zeigt die Integration außerdem Zielöffnung, Referenzraum, Behangart, Fassade sowie aktuelle und prognostizierte Außentemperaturen an.
- **Heizung und Passivmodus.** Beim Vorziehen des Zeitplans gelten die Grenzen des Passivmodus für den gewählten Zeitraum, auch bei Sonnenauf- und Sonnenuntergang. Über die Kalenderschaltfläche der Karte Wiser Controls kannst du den Zeitplan vorziehen oder das Vorziehen abbrechen. Das Aufheben von Übersteuerungen berücksichtigt ausstehende Aktualisierungen zuverlässiger. Automatisierungen können am neuen Klimaattribut `schedule_advanced` erkennen, ob der Zeitplan vorgezogen wurde.
- **Thermostatbedienung und Übersetzungen.** Native Thermostatkarten können die Raumluftfeuchtigkeit anzeigen und den Heizschein anpassen. Wiser verwendet Home-Assistant-Übersetzungen für Entitätszustände, Voreinstellungen, Diagnosen und Panels.
- **Hub-Verbindungen.** Verifiziertes HTTPS lässt sich für jeden Hub separat einrichten. Ändert sich die IP-Adresse eines eingerichteten Hubs, kann die Integration beim erneuten Erkennen eine Verbindung herstellen. [Verifiziertes HTTPS einrichten](docs/verified-https.md)

### Upgrade von 4.1.2

- **Home Assistant 2026.7 oder neuer ist erforderlich.**
- **Prüfe Automatisierungen, Vorlagen und Dashboards, die rohe Wiser-Werte verwenden.** Mehrere Zustände, Voreinstellungs-IDs und Attribute verwenden jetzt kleingeschriebene Schlüssel. Einige Ein/Aus-Attribute sind boolesch und einige Datums- und Diagnoseattribute haben ein neues Format. Falls du die bisherigen IDs der Rollladenschalter für Sommerkomfort oder saisonalen Komfort verwendest, aktualisiere die Verweise auf die neuen IDs. [Änderungen an Zuständen und Attributen](CHANGELOG.md#v420b0) · [Änderungen an Klima-Voreinstellungen](CHANGELOG.md#v420b4)
- **Verschiebe Zeitplandateien nach `<config>/wiser/schedules`** und aktualisiere Automatisierungen, die Dateinamen angeben. Für den Import und Export von Zeitplandateien, Änderungen an gemeinsam genutzten Zeitplänen und Änderungen an OpenTherm-Parametern sind bei Benutzeraufrufen Administratorrechte erforderlich. [Änderungen an Zeitplänen und Berechtigungen](CHANGELOG.md#v420b4)

Alle Änderungen seit `4.1.2` stehen im [Änderungsprotokoll](CHANGELOG.md#v2027010).

## Installation

[![Wiser Home im Home Assistant Community Store öffnen](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Änderungsprotokoll

Den vollständigen Versionsverlauf findest du in [CHANGELOG.md](CHANGELOG.md).

Versionen vor v3.3.5 sind [im Wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log) aufgeführt.

## Paket erstellen

Die Schritte stehen im Abschnitt [Paket erstellen](CONTRIBUTING.md#building-a-package) der Anleitung für Mitwirkende.

## Mitwirken

Fehlermeldungen, Pull Requests und Fehlerbehebungen sind willkommen. Verwende für deinen Pull Request den Branch `dev`, auf dem die Entwicklung stattfindet.

In [CONTRIBUTING.md](CONTRIBUTING.md) erfährst du, wie du Fehler meldest, eine Entwicklungsumgebung einrichtest, Tests ausführst und einen Pull Request zur Übernahme vorbereitest.

Das Wiser Home Integrationsteam
