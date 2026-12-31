# Wiser Home for Home Assistant

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · **Norsk bokmål** · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home kobler enheter på kompatible Wiser-huber fra Drayton og Schneider Electric til Home Assistant. Integrasjonen kommuniserer med huben over lokalnettet.

Avhengig av huben og de tilkoblede enhetene kan du styre oppvarming og varmtvann, lys og dimmere, persienner og rulleskodder, smartplugger og elbillading. Home Assistant kan også følge energibruken fra støttede enheter som PowerTag-målere.

Installer **Wiser Home** via Home Assistant Marketplace eller Community Store (HACS). Aktiver forhåndsutgivelser på oppføringen i butikken hvis du vil prøve betaversjoner. Følg instruksjonene i wikien for å installere manuelt fra `dev`-grenen.

**Integrasjonen krever Home Assistant 2026.7 eller nyere.**

Les mer om integrasjonen i [wikien](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki).

[Finn hubens sertifikatfingeravtrykk og konfigurer verifisert HTTPS](docs/verified-https.md).

Bli med i diskusjonen på [Home Assistant-forumet](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Nyheter i 2027.01.0

Versjon `2027.01.0` introduserer navnet **Wiser Home** og går over til kalenderbaserte versjonsnumre. Her er de viktigste endringene siden `4.1.2`.

- **Strømpriser og energiovervåking.** Se gjeldende strømpris, gjennomsnittsprisen for dagen, dagens prisintervaller og tilgjengelige prisprognoser. Støttede trefase-PowerTag-målere gir flere målinger per fase. Spenning og strømstyrke støtter langtidsstatistikk. [Sett opp strømpriser](docs/tariffs.md)
- **Smarte tidsplaner for plugger og elbilladere.** Se tidsplanene Wiser-huben lager for smartplugger og elbillading. Panelet viser når huben er utilgjengelig og oppdateres når huben kobler til igjen. Ladebrytere er tilgjengelige for ladere som rapporterer begge støttede styringstilstander. [Smarte tidsplaner](docs/smart-schedules.md)
- **Sesongkomfort for rulleskodder.** Støttede huber fra andre generasjon og nyere har en felles sesongkomfortmodus og innstillinger per rulleskodde. Der det er tilgjengelig, viser integrasjonen også ønsket posisjon, referanserom, type skjerming, fasade og nåværende og forventet utetemperatur.
- **Oppvarming og passiv modus.** Når tidsplanen fremskyndes, brukes grensene for passiv modus i den valgte perioden, også ved soloppgang eller solnedgang. Bruk kalenderknappen på Wiser Controls-kortet for å starte eller avbryte en fremskynding. Avbryting av overstyringer håndterer ventende oppdateringer mer pålitelig. Automatiseringer kan bruke den nye klimaattributten `schedule_advanced` til å se om en fremskynding er aktiv.
- **Termostatstyring og oversettelser.** Innebygde termostatkort kan vise luftfuktighet i rommet og justere bakgrunnsgløden ved oppvarming. Wiser bruker Home Assistant-oversettelser for entitetstilstander, forhåndsinnstillinger, diagnostikk og paneler.
- **Hubtilkoblinger.** Konfigurer verifisert HTTPS per hub. Hvis en konfigurert hub får ny IP-adresse, kan integrasjonen koble til på nytt når den finner huben igjen. [Konfigurer verifisert HTTPS](docs/verified-https.md)

### Oppgradering fra 4.1.2

- **Home Assistant 2026.7 eller nyere er påkrevd.**
- **Gå gjennom automatiseringer, maler og dashbord som bruker råverdier fra Wiser.** Flere tilstander, forhåndsinnstillings-ID-er og attributter bruker nå nøkler med små bokstaver. Noen av/på-attributter er boolske, og enkelte dato- og diagnostikkattributter har endret format. Oppdater referanser til tidligere entitets-ID-er for rulleskoddenes sommerkomfort- og sesongkomfortbrytere hvis du har brukt dem. [Endringer i tilstander og attributter](CHANGELOG.md#v420b0) · [Endringer i klimaforhåndsinnstillinger](CHANGELOG.md#v420b4)
- **Flytt tidsplanfiler til `<config>/wiser/schedules`** og oppdater automatiseringer som oppgir filnavn. Import og eksport av tidsplanfiler, redigering av delte tidsplaner og endring av OpenTherm-parametere krever administratortilgang når handlingen startes av en bruker. [Endringer i tidsplaner og tillatelser](CHANGELOG.md#v420b4)

Se [endringsloggen](CHANGELOG.md#v2027010) for alle endringene siden `4.1.2`.

## Installasjon

[![Åpne Wiser Home i Home Assistant Community Store](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Endringslogg

Se [CHANGELOG.md](CHANGELOG.md) for fullstendig versjonshistorikk.

Utgivelser fra før v3.3.5 er oppført [i wikien](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Bygge en pakke

Se [Bygge en pakke](CONTRIBUTING.md#building-a-package) i bidragsveiledningen.

## Bidra

Vi tar gjerne imot feilrapporter, pull requests og feilrettinger. Bruk `dev`-grenen som utgangspunkt for pull requests. Det er her utviklingen foregår.

I [CONTRIBUTING.md](CONTRIBUTING.md) finner du veiledning om å rapportere feil, sette opp utviklingsmiljø, kjøre tester og klargjøre en pull request for sammenslåing.

Wiser Home-integrasjonsteamet
