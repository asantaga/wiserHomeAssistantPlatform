# Wiser Home para o Home Assistant

[English](README.md) · [Dansk](README.da.md) · [Deutsch](README.de.md) · [Español](README.es.md) · [Suomi](README.fi.md) · [Français](README.fr.md) · [Magyar](README.hu.md) · [Norsk bokmål](README.nb.md) · [Nederlands](README.nl.md) · **Português** · [Svenska](README.sv.md)

[![marketplace](https://img.shields.io/badge/Marketplace-HACS?style=for-the-badge&logo=home-assistant&color=41BDF5&label=Install)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)
[![downloads](https://shields.io/github/downloads/asantaga/wiserHomeAssistantPlatform/latest/total?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![version](https://shields.io/github/v/release/asantaga/wiserHomeAssistantPlatform?style=for-the-badge)](https://github.com/asantaga/wiserHomeAssistantPlatform)
[![Latest Release](https://img.shields.io/badge/dynamic/json?style=for-the-badge&color=41BDF5&logo=home-assistant&label=integration%20usage&suffix=%20installs&cacheSeconds=15600&url=https://analytics.home-assistant.io/custom_integrations.json&query=$.wiser.total)](https://analytics.home-assistant.io/custom_integrations.json)

O Wiser Home integra no Home Assistant os dispositivos ligados a hubs Wiser compatíveis da Drayton e da Schneider Electric. A integração comunica com o hub através da rede local.

Consoante o hub e os dispositivos ligados, é possível controlar o aquecimento e a água quente, a iluminação e os reguladores de intensidade, as persianas e os estores, as tomadas inteligentes e o carregamento de veículos elétricos. O Home Assistant também pode acompanhar o consumo de energia de dispositivos compatíveis, como os contadores PowerTag.

Instale o **Wiser Home** através do Home Assistant Marketplace ou da Community Store (HACS). Para experimentar versões beta, ative as versões de pré-lançamento na página do repositório na loja. Para instalar manualmente a partir do ramo `dev`, siga as instruções da wiki.

**Esta integração requer o Home Assistant 2026.7 ou posterior.**

Consulte a [wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki) para obter mais informações sobre a integração.

[Obter a impressão digital do certificado do hub e configurar HTTPS verificado](docs/verified-https.md).

Participe na conversa no [fórum do Home Assistant](https://community.home-assistant.io/t/drayton-wiser-home-assistant-integration/80965).

## Novidades da versão 2027.01.0

A versão `2027.01.0` apresenta o nome **Wiser Home** e adota uma numeração de versões baseada no calendário. Estas são as principais alterações desde `4.1.2`.

- **Tarifas de eletricidade e monitorização de energia.** Consulte o preço atual, a média diária, os intervalos tarifários de hoje e as previsões disponíveis. Os PowerTag trifásicos compatíveis apresentam mais leituras por fase. A tensão e a corrente suportam estatísticas de longo prazo. [Configurar tarifas](docs/tariffs.md)
- **Horários inteligentes para tomadas e carregadores.** Consulte os horários que o hub Wiser cria para tomadas e para o carregamento de veículos elétricos. O painel indica quando o hub está indisponível e é atualizado quando este volta a ligar-se. Os interruptores de carregamento estão disponíveis nos carregadores que indicam os dois estados de controlo. [Horários inteligentes](docs/smart-schedules.md)
- **Conforto sazonal para estores.** Os hubs compatíveis de segunda geração ou posterior oferecem um modo de conforto sazonal comum ao hub e opções por estore. Quando disponíveis, a integração apresenta também a posição alvo, a divisão de referência, o tipo de proteção, a fachada e as temperaturas exteriores atuais e previstas.
- **Aquecimento e modo passivo.** Ao adiantar o horário, são aplicados os limites do modo passivo do período selecionado, incluindo períodos associados ao nascer ou ao pôr do sol. Use o botão do calendário no cartão Wiser Controls para iniciar ou cancelar o adianto. O cancelamento das substituições gere melhor as atualizações pendentes. As automatizações podem identificar um adianto ativo através do novo atributo de climatização `schedule_advanced`.
- **Comandos do termóstato e traduções.** Os cartões de termóstato nativos podem mostrar a humidade da divisão e ajustar o brilho de fundo do aquecimento. O Wiser usa as traduções do Home Assistant nos estados das entidades, nas predefinições, nos diagnósticos e nos painéis.
- **Ligações aos hubs.** Configure HTTPS verificado para cada hub. Se o endereço IP de um hub configurado mudar, a integração pode restabelecer a ligação quando o detetar novamente. [Configurar HTTPS verificado](docs/verified-https.md)

### Atualizar a partir de 4.1.2

- **É necessário o Home Assistant 2026.7 ou posterior.**
- **Reveja as automatizações, os modelos e os painéis que usam valores brutos do Wiser.** Vários estados, identificadores de predefinições e atributos usam agora chaves em minúsculas. Alguns atributos de ligar/desligar passaram a booleanos e alguns atributos de data e diagnóstico mudaram de formato. Se usava os identificadores antigos dos interruptores de conforto de verão ou conforto sazonal dos estores, atualize as referências. [Alterações de estados e atributos](CHANGELOG.md#v420b0) · [Alterações das predefinições de climatização](CHANGELOG.md#v420b4)
- **Mova os ficheiros de horários para `<config>/wiser/schedules`** e atualize as automatizações que indicam nomes de ficheiros. Importar ou exportar horários, alterar horários partilhados e modificar parâmetros OpenTherm requer permissões de administrador quando a ação é iniciada por um utilizador. [Alterações de horários e permissões](CHANGELOG.md#v420b4)

Consulte o [registo de alterações](CHANGELOG.md#v2027010) para ver todas as mudanças desde `4.1.2`.

## Instalação

[![Abrir o Wiser Home na Community Store do Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=asantaga&repository=wiserHomeAssistantPlatform&category=integration)

## Registo de alterações

Consulte [CHANGELOG.md](CHANGELOG.md) para ver o histórico completo de versões.

As versões anteriores à v3.3.5 estão listadas [na wiki](https://github.com/asantaga/wiserHomeAssistantPlatform/wiki/Full-Change-Log).

## Criar um pacote

Consulte [Criar um pacote](CONTRIBUTING.md#building-a-package) no guia para contribuidores.

## Contribuir

Agradecemos os relatórios de erros, as pull requests e as correções. Use o ramo `dev` como base da sua pull request, pois é nesse ramo que o desenvolvimento decorre.

Consulte [CONTRIBUTING.md](CONTRIBUTING.md) para saber como comunicar um erro, configurar um ambiente de desenvolvimento, executar os testes e preparar uma pull request para integração.

A equipa da integração Wiser Home
