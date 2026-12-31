# Wiser Home a Home Assistanthoz

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · **Magyar** · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

A Wiser Home a kompatibilis Drayton és Schneider Electric Wiser központokhoz csatlakoztatott eszközöket kapcsolja össze a Home Assistanttal. Az integráció a helyi hálózaton kommunikál a központtal.

A központtól és a csatlakoztatott eszközöktől függően vezérelheted a fűtést, a meleg vizet, a lámpákat és fényerőszabályzókat, az árnyékolókat és redőnyöket, az okoskonnektorokat és az elektromos autók töltését. A Home Assistant a támogatott eszközök, például a PowerTag mérők energiafogyasztását is követheti.

A **Wiser Home** a Home Assistant Marketplace-en vagy a Community Store-ban (HACS) telepíthető. A béta verziók kipróbálásához engedélyezd az előzetes kiadásokat a projekt áruházi adatlapján. A `dev` ágból történő kézi telepítéshez kövesd a wiki útmutatóját.

**Az integrációhoz Home Assistant 2026.7 vagy újabb verzió szükséges.**

Az integrációról részletes információt a [wikiben](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki) találsz.

[A központ tanúsítvány-ujjlenyomatának lekérése és az ellenőrzött HTTPS beállítása](docs/verified-https.md).

Kapcsolódj be a beszélgetésbe a [Home Assistant fórumán](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## A 2027.01.0 újdonságai

A `2027.01.0` verziótól az integráció neve **Wiser Home**, a verziószámozás pedig a naptárhoz igazodik. Íme a legfontosabb változások a `4.1.2` óta.

- **Villamosenergia-tarifák és energiafigyelés.** Megnézheted az aktuális áramárat, a napi átlagárat, a mai tarifa-időszakokat és az elérhető előrejelzéseket. A támogatott háromfázisú PowerTag mérők több fázisonkénti adatot adnak. A feszültséghez és az áramerősséghez hosszú távú statisztikák állnak rendelkezésre. [Tarifák beállítása](docs/tariffs.md)
- **Intelligens ütemezések okoskonnektorokhoz és autótöltőkhöz.** Megtekintheted a Wiser központ által a konnektorokhoz és az elektromos autók töltéséhez létrehozott ütemezéseket. A panel jelzi, ha a központ nem elérhető, és újracsatlakozáskor frissül. Töltéskapcsolók azokhoz a töltőkhöz érhetők el, amelyek mindkét támogatott vezérlési állapotot jelentik. [Intelligens ütemezések](docs/smart-schedules.md)
- **Szezonális komfort a redőnyökhöz.** A támogatott második generációs és újabb központokon központi szezonális komfort mód és redőnyönkénti beállítások érhetők el. Ahol elérhető, az integráció a célpozíciót, a referenciahelyiséget, az árnyékoló típusát, a homlokzatot, valamint az aktuális és várható külső hőmérsékletet is megjeleníti.
- **Fűtés és passzív mód.** Az ütemezés előrehozása a kiválasztott időszak passzív módhoz tartozó határértékeit használja, a napkeltéhez és napnyugtához kötött időszakokban is. Az előrehozást a Wiser Controls kártya naptárgombjával indíthatod vagy vonhatod vissza. A felülbírálások visszavonása megbízhatóbban kezeli a függőben lévő frissítéseket. Az automatizálások az új `schedule_advanced` klímaattribútumból állapíthatják meg, hogy aktív-e az előrehozás.
- **Termosztátvezérlés és fordítások.** A beépített termosztátkártyák megjeleníthetik a helyiség páratartalmát, és beállítható rajtuk a fűtést jelző háttérfény. A Wiser a Home Assistant fordításait használja az entitások állapotaihoz, az előbeállításokhoz, a diagnosztikához és a panelekhez.
- **Kapcsolat a központtal.** Az ellenőrzött HTTPS központonként állítható be. Ha egy beállított központ IP-címe megváltozik, az integráció újracsatlakozhat, amint újra észleli a központot. [Ellenőrzött HTTPS beállítása](docs/verified-https.md)

### Frissítés 4.1.2-ről

- **Home Assistant 2026.7 vagy újabb szükséges.**
- **Ellenőrizd a nyers Wiser-értékeket használó automatizálásokat, sablonokat és irányítópultokat.** Több állapot, előbeállítás-azonosító és attribútum mostantól kisbetűs kulcsokat használ. Egyes be/ki attribútumok logikai értékre váltottak, és néhány dátum- és diagnosztikai attribútum formátuma is megváltozott. Ha a redőnyök nyári vagy szezonális komfortkapcsolóinak korábbi entitásazonosítóit használtad, frissítsd a hivatkozásokat. [Állapotok és attribútumok változásai](CHANGELOG.md#v420b0) · [Klíma-előbeállítások változásai](CHANGELOG.md#v420b4)
- **Helyezd át az ütemezési fájlokat a `<config>/wiser/schedules` könyvtárba** és frissítsd a fájlneveket megadó automatizálásokat. Az ütemezési fájlok importálásához és exportálásához, a megosztott ütemezések szerkesztéséhez és az OpenTherm-paraméterek módosításához rendszergazdai jogosultság szükséges, ha a műveletet felhasználó indítja.

A `4.1.2` óta történt összes változás a [változásnaplóban](CHANGELOG.md#v2027010) olvasható. Az ütemezési részleteket a [jogosultságok változásai](CHANGELOG.md#v420b4) alatt találod.

## Telepítés

[![Wiser Home megnyitása a Home Assistant Community Store-ban](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Változásnapló

Az összes kiadás előzménye a [CHANGELOG.md](CHANGELOG.md) fájlban található.

A v3.3.5 előtti kiadások listája a [wikiben](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log) érhető el.

## Csomag készítése

A lépéseket a közreműködői útmutató [Csomag készítése](CONTRIBUTING.md#building-a-package) szakaszában találod.

## Közreműködés

Szívesen fogadunk hibajelentéseket, pull requesteket és hibajavításokat. A pull request alapja a `dev` ág legyen, ezen az ágon zajlik a fejlesztés.

A [CONTRIBUTING.md](CONTRIBUTING.md) bemutatja a hibajelentés, a fejlesztői környezet beállítása, a tesztek futtatása és a pull request egyesítésre való előkészítése lépéseit.

A Wiser Home integráció csapata
