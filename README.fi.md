# Wiser Home Home Assistantille

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · **Suomi** · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home tuo yhteensopiviin Draytonin ja Schneider Electricin Wiser-keskittimiin liitetyt laitteet Home Assistantiin. Integraatio on yhteydessä keskittimeen paikallisverkon kautta.

Keskittimen ja siihen liitettyjen laitteiden mukaan voit ohjata lämmitystä ja käyttövettä, valoja ja himmentimiä, kaihtimia ja rullaverhoja, älypistorasioita ja sähköautojen latausta. Home Assistant voi seurata myös tuettujen laitteiden, kuten PowerTag-mittareiden, energiankulutusta.

Asenna **Wiser Home** Home Assistant Marketplacesta tai Community Storesta (HACS). Voit kokeilla beetaversioita sallimalla ennakkoversiot projektin kauppasivulla. Jos asennat integraation käsin `dev`-haarasta, noudata wikin ohjeita.

**Integraatio edellyttää vähintään Home Assistantin versiota 2026.7.**

Lisätietoa integraatiosta löydät [wikistä](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki).

[Hae keskittimesi varmenteen sormenjälki ja ota varmennettu HTTPS käyttöön](docs/verified-https.md).

Tule keskustelemaan [Home Assistantin foorumille](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Version 2027.01.0 uutuudet

Versio `2027.01.0` tuo käyttöön nimen **Wiser Home** ja kalenteriin perustuvan versionumeroinnin. Tässä ovat tärkeimmät muutokset version `4.1.2` jälkeen.

- **Sähkötariffit ja energian seuranta.** Katso sähkön nykyinen hinta, päivän keskiarvo, tämän päivän hintajaksot ja saatavilla olevat hintaennusteet. Tuetut kolmivaiheiset PowerTag-mittarit näyttävät enemmän vaihekohtaisia mittaustietoja. Jännite ja virta tukevat pitkäaikaistilastoja. [Sähkötariffien määritys](docs/tariffs.md)
- **Älykkäät aikataulut pistorasioille ja sähköautolatureille.** Tarkastele Wiser-keskittimen luomia aikatauluja pistorasioille ja sähköautojen lataukselle. Paneeli kertoo, jos keskitin ei ole käytettävissä, ja päivittyy yhteyden palauduttua. Latauskytkimet ovat käytettävissä latureissa, jotka ilmoittavat molemmat tuetut ohjaustilat. [Älykkäät aikataulut](docs/smart-schedules.md)
- **Rullaverhojen kausimukavuus.** Tuetut toisen sukupolven ja sitä uudemmat keskittimet tarjoavat yhteisen kausimukavuustilan ja verhokohtaiset asetukset. Saatavilla oleviin tietoihin kuuluvat myös tavoiteasento, vertailuhuone, suojuksen tyyppi ja julkisivu sekä ulkolämpötila ja sen ennuste.
- **Lämmitys ja passiivinen tila.** Aikataulua aikaistettaessa käytetään valitun jakson passiivisen tilan rajoja, myös auringonnousuun ja -laskuun sidotuilla jaksoilla. Voit aikaistaa aikataulua tai perua aikaistuksen Wiser Controls -kortin kalenteripainikkeella. Ohitusten peruminen käsittelee odottavat päivitykset aiempaa luotettavammin. Automaatiot voivat tunnistaa aktiivisen aikaistuksen uudesta `schedule_advanced`-ilmastointiattribuutista.
- **Termostaattiohjaus ja käännökset.** Home Assistantin omat termostaattikortit voivat näyttää huoneen ilmankosteuden ja säätää lämmityksen taustahehkua. Wiser käyttää Home Assistantin käännöksiä entiteettien tiloissa, esiasetuksissa, diagnostiikassa ja paneeleissa.
- **Keskittimen yhteydet.** Määritä varmennettu HTTPS erikseen jokaiselle keskittimelle. Jos määritetyn keskittimen IP-osoite muuttuu, integraatio voi muodostaa yhteyden uudelleen löydettyään keskittimen. [Varmennetun HTTPS:n määritys](docs/verified-https.md)

### Päivitys versiosta 4.1.2

- **Tarvitset Home Assistantin version 2026.7 tai uudemman.**
- **Tarkista automaatiot, mallit ja hallintapaneelit, jotka käyttävät Wiserin raaka-arvoja.** Useiden tilojen, esiasetusten tunnisteiden ja attribuuttien avaimet ovat nyt pienaakkosin. Osa päälle/pois-attribuuteista on totuusarvoja, ja joidenkin päivämäärä- ja diagnostiikka-attribuuttien muoto on muuttunut. Jos käytit rullaverhojen kesä- tai kausimukavuuskytkinten vanhoja entiteettitunnuksia, päivitä viittaukset. [Tila- ja attribuuttimuutokset](CHANGELOG.md#v420b0) · [Lämmityksen ja käyttöveden esiasetusten muutokset](CHANGELOG.md#v420b4)
- **Siirrä aikataulutiedostot hakemistoon `<config>/wiser/schedules`** ja päivitä automaatiot, joissa annetaan tiedostonimi. Aikataulutiedostojen tuonti ja vienti, jaettujen aikataulujen muokkaus ja OpenTherm-parametrien muuttaminen vaativat ylläpitäjän oikeudet, kun toiminnon käynnistää käyttäjä. [Aikataulu- ja käyttöoikeusmuutokset](CHANGELOG.md#v420b4)

Katso [muutoslokista](CHANGELOG.md#v2027010) kaikki muutokset version `4.1.2` jälkeen.

## Asennus

[![Avaa Wiser Home Home Assistant Community Storessa](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Muutosloki

Koko julkaisuhistoria löytyy tiedostosta [CHANGELOG.md](CHANGELOG.md).

Versiota v3.3.5 edeltävät julkaisut on lueteltu [wikissä](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Paketin koostaminen

Katso osallistumisoppaan kohta [Paketin koostaminen](CONTRIBUTING.md#building-a-package).

## Osallistuminen

Virheilmoitukset, pull requestit ja korjaukset ovat tervetulleita. Tee pull request `dev`-haaran pohjalta, sillä kehitys tapahtuu siinä haarassa.

Tiedostossa [CONTRIBUTING.md](CONTRIBUTING.md) kerrotaan, miten ilmoitat virheestä, määrität kehitysympäristön, suoritat testit ja valmistelet pull requestin yhdistettäväksi.

Wiser Home -integraatiotiimi
