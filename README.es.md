# Wiser Home para Home Assistant

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · **Español** · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · [Português](README.pt.md) · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

Wiser Home integra en Home Assistant los dispositivos conectados a concentradores Wiser compatibles de Drayton y Schneider Electric. La integración se comunica con el concentrador a través de tu red local.

Según tu concentrador y los dispositivos conectados, puedes controlar la calefacción y el agua caliente, las luces y los reguladores, las persianas, los enchufes inteligentes y la carga de vehículos eléctricos. Home Assistant también puede registrar el consumo de dispositivos compatibles, como los medidores PowerTag.

Instala **Wiser Home** desde Home Assistant Marketplace o Community Store (HACS). Para probar las versiones beta, activa las versiones preliminares en la ficha del repositorio. Si prefieres instalar desde la rama `dev` de forma manual, sigue las instrucciones de la wiki.

**Esta integración requiere Home Assistant 2026.7 o posterior.**

Encontrarás más información sobre la integración en nuestra [wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki).

[Obtén la huella del certificado del concentrador y configura HTTPS con verificación](docs/verified-https.md).

Participa en la conversación en el [foro de Home Assistant](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Novedades de 2027.01.0

La versión `2027.01.0` introduce el nombre **Wiser Home** y la numeración de versiones basada en el calendario. Estos son los cambios principales desde `4.1.2`.

- **Tarifas eléctricas y monitorización energética.** Consulta el precio actual, la media diaria, los intervalos tarifarios del día y las previsiones disponibles. Los PowerTag trifásicos compatibles ofrecen más lecturas por fase. La tensión y la corriente admiten estadísticas a largo plazo. [Configurar tarifas](docs/tariffs.md)
- **Horarios inteligentes para enchufes y cargadores.** Consulta los horarios de enchufes y recarga de vehículos eléctricos que genera tu concentrador Wiser. El panel avisa cuando el concentrador no está disponible y se actualiza al volver a conectarse. Los interruptores de carga están disponibles en cargadores que indican ambos estados de control. [Horarios inteligentes](docs/smart-schedules.md)
- **Confort estacional para persianas.** Los concentradores compatibles de segunda generación o posteriores ofrecen un modo de confort estacional para todo el concentrador y opciones por persiana. Cuando el dispositivo lo admite, la integración también muestra la posición objetivo, la habitación de referencia, el tipo de cubierta, la fachada y las temperaturas exteriores actuales y previstas.
- **Calefacción y modo pasivo.** Al adelantar el horario se aplican los límites del modo pasivo del periodo seleccionado, incluidos los periodos vinculados al amanecer o al atardecer. Usa el botón de calendario de la tarjeta Wiser Controls para iniciar o cancelar un adelanto. La cancelación de anulaciones gestiona mejor las actualizaciones pendientes. Las automatizaciones pueden detectar un adelanto activo mediante el nuevo atributo de climatización `schedule_advanced`.
- **Controles del termostato y traducciones.** Las tarjetas nativas de termostato pueden mostrar la humedad de la habitación y permiten ajustar el brillo de fondo de la calefacción. Wiser usa las traducciones de Home Assistant en estados, preajustes, diagnósticos y paneles.
- **Conexiones con el concentrador.** Configura HTTPS con verificación por concentrador. Si cambia la dirección IP de un concentrador configurado, la integración puede volver a conectarse cuando lo detecte de nuevo. [Configurar HTTPS con verificación](docs/verified-https.md)

### Actualización desde 4.1.2

- **Se requiere Home Assistant 2026.7 o posterior.**
- **Revisa las automatizaciones, plantillas y paneles que usan valores sin procesar de Wiser.** Varios estados, identificadores de preajustes y atributos usan ahora claves en minúsculas. Algunos atributos de encendido y apagado son booleanos y algunos atributos de fecha y diagnóstico cambiaron de formato. Si usabas los identificadores anteriores de los interruptores de confort de verano o confort estacional de las persianas, actualiza sus referencias. [Cambios de estados y atributos](CHANGELOG.md#v420b0) · [Cambios de preajustes de climatización](CHANGELOG.md#v420b4)
- **Mueve los archivos de horarios a `<config>/wiser/schedules`** y actualiza las automatizaciones que indican nombres de archivo. Importar o exportar archivos de horarios, modificar horarios compartidos y cambiar parámetros de OpenTherm requiere permisos de administrador cuando la acción la ejecuta un usuario. [Cambios de horarios y permisos](CHANGELOG.md#v420b4)

Consulta el [registro de cambios](CHANGELOG.md#v2027010) para ver todos los cambios desde `4.1.2`.

## Instalación

[![Abrir Wiser Home en Community Store de Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Registro de cambios

Consulta [CHANGELOG.md](CHANGELOG.md) para ver el historial completo de versiones.

Encontrarás las versiones anteriores a v3.3.5 [en la wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Compilación

Consulta [Cómo crear un paquete](CONTRIBUTING.md#building-a-package) en la guía de contribución.

## Contribuciones

Agradecemos los informes de errores, las pull requests y las correcciones. Basa tu pull request en la rama `dev`, donde se lleva a cabo el desarrollo.

Consulta [CONTRIBUTING.md](CONTRIBUTING.md) para saber cómo informar de un error, configurar el entorno de desarrollo, ejecutar las pruebas y preparar una pull request para su integración.

El equipo de la integración Wiser Home
