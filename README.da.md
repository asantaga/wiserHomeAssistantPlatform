# Wiser Home til Home Assistant

[English](README.md) · **Dansk** · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home forbinder enheder på kompatible Wiser-hubs fra Drayton og Schneider Electric med Home Assistant. Integrationen kommunikerer med din hub via dit lokale netværk.

Afhængigt af din hub og de tilsluttede enheder kan du styre varme og varmt vand, lys og lysdæmpere, persienner og rulleskodder, smarte stikkontakter og opladning af elbiler. Home Assistant kan også følge energiforbruget fra understøttede enheder som PowerTag-målere.

Installer **Wiser Home** via Home Assistant Marketplace eller Community Store (HACS). Slå forhåndsudgivelser til på projektets side i butikken for at prøve betaversioner. Følg vejledningen i wikien for at installere manuelt fra `dev`-grenen.

**Integrationen kræver Home Assistant 2026.7 eller nyere.**

Du kan læse mere om integrationen i vores [wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki).

[Find din hubs certifikatfingeraftryk, og opsæt verificeret HTTPS](docs/verified-https.md).

Deltag i samtalen på [Home Assistant-forummet](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Nyheder i 2027.01.0

Version `2027.01.0` introducerer navnet **Wiser Home** og skifter til kalenderbaserede versionsnumre. Her er de vigtigste ændringer siden `4.1.2`.

- **Elpriser og energiovervågning.** Se den aktuelle elpris, dagens gennemsnitspris, dagens prisintervaller og tilgængelige prisprognoser. Understøttede trefasede PowerTag-målere viser flere værdier pr. fase. Spænding og strøm understøtter langtidsstatistik. [Opsætning af elpriser](docs/tariffs.md)
- **Smarte tidsplaner for stikkontakter og elbilladere.** Se de tidsplaner, din Wiser-hub opretter for stikkontakter og opladning af elbiler. Panelet viser, når hubben er utilgængelig, og opdateres, når den kommer online igen. Opladningskontakter findes for ladere, som rapporterer begge understøttede styringstilstande. [Smarte tidsplaner](docs/smart-schedules.md)
- **Sæsonkomfort for rulleskodder.** Understøttede hubs fra anden generation og frem har en fælles sæsonkomforttilstand og indstillinger for hver rulleskodde. Når data er tilgængelige, vises også målposition, referencerum, afskærmningstype, facade samt den aktuelle og forventede udetemperatur.
- **Varme og passiv tilstand.** Når tidsplanen fremrykkes, bruges grænserne for passiv tilstand i den valgte periode, også ved solopgang og solnedgang. Brug kalenderknappen på Wiser Controls-kortet til at starte eller annullere en fremrykning. Annullering af tilsidesættelser håndterer ventende opdateringer mere pålideligt. Automatiseringer kan bruge den nye klimaattribut `schedule_advanced` til at se, om en fremrykning er aktiv.
- **Termostatstyring og oversættelser.** Indbyggede termostatkort kan vise rummets luftfugtighed og justere baggrundsgløden ved opvarmning. Wiser bruger Home Assistants oversættelser til entitetstilstande, forvalg, diagnostik og paneler.
- **Hubforbindelser.** Opsæt verificeret HTTPS for hver hub. Hvis en konfigureret hub får en ny IP-adresse, kan integrationen genoprette forbindelsen, når den finder hubben igen. [Opsæt verificeret HTTPS](docs/verified-https.md)

### Opgradering fra 4.1.2

- **Home Assistant 2026.7 eller nyere er påkrævet.**
- **Gennemgå automatiseringer, skabeloner og dashboards, der bruger rå Wiser-værdier.** Flere tilstande, forvalgs-id’er og attributter bruger nu nøgler med små bogstaver. Nogle til/fra-attributter er booleske, og visse dato- og diagnostikattributter har skiftet format. Opdater henvisninger til tidligere entitets-id’er for rulleskoddernes kontakter til sommerkomfort og sæsonkomfort, hvis du bruger dem. [Ændringer i tilstande og attributter](CHANGELOG.md#v420b0) · [Ændringer i klimaforvalg](CHANGELOG.md#v420b4)
- **Flyt tidsplanfiler til `<config>/wiser/schedules`** og opdater automatiseringer, der angiver filnavne. Import og eksport af tidsplanfiler, redigering af delte tidsplaner og ændring af OpenTherm-parametre kræver administratorrettigheder, når handlingen startes af en bruger. [Ændringer i tidsplaner og tilladelser](CHANGELOG.md#v420b4)

Se [ændringsloggen](CHANGELOG.md#v2027010) for alle ændringer siden `4.1.2`.

## Installation

[![Åbn Wiser Home i Home Assistant Community Store](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Ændringslog

Se den fulde udgivelseshistorik i [CHANGELOG.md](CHANGELOG.md).

Udgivelser før v3.3.5 står [i wikien](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Byg en pakke

Se [Byg en pakke](CONTRIBUTING.md#building-a-package) i vejledningen til bidragydere.

## Bidrag

Vi tager gerne imod fejlrapporter, pull requests og fejlrettelser. Brug `dev`-grenen som grundlag for din pull request, da udviklingen foregår dér.

I [CONTRIBUTING.md](CONTRIBUTING.md) kan du læse, hvordan du rapporterer en fejl, opsætter et udviklingsmiljø, kører test og gør en pull request klar til at blive flettet.

Teamet bag Wiser Home-integrationen
