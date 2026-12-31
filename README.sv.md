# Wiser Home för Home Assistant

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · **Svenska**

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home ansluter enheter på kompatibla Wiser-hubbar från Drayton och Schneider Electric till Home Assistant. Integrationen kommunicerar med hubben via det lokala nätverket.

Beroende på hubb och anslutna enheter kan du styra värme och varmvatten, belysning och dimrar, persienner och jalusier, smarta uttag och elbilsladdning. Home Assistant kan också följa energianvändningen för kompatibla enheter som PowerTag-mätare.

Installera **Wiser Home** via Home Assistant Marketplace eller Community Store (HACS). Aktivera förhandsversioner på projektets sida i butiken för att prova betaversioner. Följ instruktionerna i wikin för att installera manuellt från grenen `dev`.

**Integrationen kräver Home Assistant 2026.7 eller senare.**

Mer information om integrationen finns i vår [wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki).

[Hämta hubbens certifikatfingeravtryck och konfigurera verifierad HTTPS](docs/verified-https.md).

Delta gärna i diskussionen på [Home Assistant-forumet](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Nyheter i 2027.01.0

Version `2027.01.0` introducerar namnet **Wiser Home** och övergår till kalenderbaserade versionsnummer. Här är de viktigaste ändringarna sedan `4.1.2`.

- **Elpriser och energiövervakning.** Se aktuellt elpris, dagens genomsnittspris, dagens prisintervall och tillgängliga prisprognoser. Trefasiga PowerTag-mätare som stöds visar fler värden per fas. Spänning och strömstyrka stöder långtidsstatistik. [Konfigurera elpriser](docs/tariffs.md)
- **Smarta scheman för uttag och elbilsladdare.** Se de scheman som Wiser-hubben tar fram för uttag och elbilsladdning. Panelen visar när hubben är otillgänglig och uppdateras när den återansluter. Laddningsreglage finns för laddare som rapporterar båda styrtillstånden. [Smarta scheman](docs/smart-schedules.md)
- **Säsongskomfort för jalusier.** Kompatibla hubbar från andra generationen och framåt har ett gemensamt läge för säsongskomfort samt inställningar per jalusi. Där det stöds visas även målläge, referensrum, typ av solskydd, fasad samt aktuell och prognostiserad utomhustemperatur.
- **Värme och passivt läge.** När schemat tidigareläggs används gränserna för passivt läge i den valda perioden, även vid soluppgång och solnedgång. Använd kalenderknappen på kortet Wiser Controls för att starta eller avbryta en tidigareläggning. Avbrytning av åsidosättningar hanterar väntande uppdateringar säkrare. Automatiseringar kan använda det nya klimattributet `schedule_advanced` för att se om en tidigareläggning är aktiv.
- **Termostatstyrning och översättningar.** Inbyggda termostatkort kan visa luftfuktigheten i rummet och justera bakgrundsglöden vid uppvärmning. Wiser använder Home Assistants översättningar för entitetstillstånd, förval, diagnostik och paneler.
- **Hubbanslutningar.** Konfigurera verifierad HTTPS för varje hubb. Om en konfigurerad hubb byter IP-adress kan integrationen återansluta när hubben upptäcks igen. [Konfigurera verifierad HTTPS](docs/verified-https.md)

### Uppgradering från 4.1.2

- **Home Assistant 2026.7 eller senare krävs.**
- **Granska automatiseringar, mallar och instrumentpaneler som använder råa Wiser-värden.** Flera tillstånd, förvals-ID:n och attribut använder nu nycklar med gemener. Vissa av/på-attribut är booleska och vissa datum- och diagnostikattribut har fått ett nytt format. Uppdatera hänvisningar till tidigare entitets-ID:n för jalusiernas reglage för sommarkomfort och säsongskomfort om du använde dem. [Ändringar i tillstånd och attribut](CHANGELOG.md#v420b0) · [Ändringar i klimatförval](CHANGELOG.md#v420b4)
- **Flytta schemafiler till `<config>/wiser/schedules`** och uppdatera automatiseringar som anger filnamn. Import och export av schemafiler, ändring av delade scheman och ändring av OpenTherm-parametrar kräver administratörsbehörighet när en användare startar åtgärden. [Ändringar i scheman och behörigheter](CHANGELOG.md#v420b4)

Se [ändringsloggen](CHANGELOG.md#v2027010) för alla ändringar sedan `4.1.2`.

## Installation

[![Öppna Wiser Home i Home Assistant Community Store](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Ändringslogg

Se [CHANGELOG.md](CHANGELOG.md) för hela versionshistoriken.

Versioner före v3.3.5 finns listade [i wikin](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Bygga ett paket

Se [Bygga ett paket](CONTRIBUTING.md#building-a-package) i guiden för bidragsgivare.

## Bidra

Vi välkomnar felrapporter, pull requests och felrättningar. Utgå från grenen `dev` när du skapar en pull request. Det är där utvecklingen sker.

I [CONTRIBUTING.md](CONTRIBUTING.md) kan du läsa hur du rapporterar fel, konfigurerar en utvecklingsmiljö, kör testerna och förbereder en pull request för sammanslagning.

Teamet bakom Wiser Home-integrationen
