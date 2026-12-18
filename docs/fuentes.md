Archivo generado por `memoria docs`; no editar a mano.

<div align="center">

# Inventario de fuentes

[![Botín](https://img.shields.io/badge/Botín-0760ab?style=for-the-badge)](../README.md)
[![Fuentes](https://img.shields.io/badge/Fuentes-b08800?style=for-the-badge)](fuentes.md)
[![Series](https://img.shields.io/badge/Series-008575?style=for-the-badge)](cobertura.md)

</div>

Solo se incorporan las fuentes activas del [catálogo](../config/sources.yaml). Abre cada ficha para ver su procedencia, licencia y cobertura.

## Series estadísticas · 6

<details>
<summary><b>XLSX</b> · Maddison Project Database 2023</summary>

`maddison_project` · Groningen Growth and Development Centre (Bolt y van Zanden, 2024)

- [Página de origen](<https://dataverse.nl/api/access/datafile/421302>) · `download` · 2026-11-29
- **Licencia** · CC BY 4.0
- **Cobertura** · 1900–2022

PIB real por habitante y población a largo plazo (169 países). DOI 10.34894/INZBF2. Se descartan las estimaciones anteriores a 1820, que son dispersas.

</details>

<details>
<summary><b>XLSX</b> · Jordà-Schularick-Taylor Macrohistory Database, release 6</summary>

`jst_macrohistory` · Òscar Jordà, Moritz Schularick y Alan M. Taylor

- [Página de origen](<https://www.macrohistory.net/app/download/9834512569/JSTdatasetR6.xlsx>) · `download` · 2026-11-29
- **Licencia** · Uso académico citando la fuente
- **Cobertura** · 1870–2020; ESP, DEU, FRA, ITA, PRT, IRL, GBR, USA, JPN, CAN, AUS, SWE, NLD

18 economías avanzadas, 1870-2020, anual. La deuda viene como fracción del PIB (0,95) y se pasa a porcentaje. No se usan el PIB nominal ni el comercio, que están en moneda nacional histórica (pesetas, marcos…), ni rgdpmad, que repite Maddison.

</details>

<details>
<summary><b>JSON</b> · World Development Indicators</summary>

`wb_wdi` · Banco Mundial

- [Página de origen](<https://datatopics.worldbank.org/world-development-indicators/>) · `download` · 2026-12-17
- **Licencia** · CC BY 4.0
- **Cobertura** · 1960–2025

API v2 del Banco Mundial, un archivo por indicador. Incluye los agregados WLD (mundo), EMU (zona euro), EUU (UE) y, a la espera de definir Europa y Asia, ECS (Europa y Asia Central), EAS (Asia Oriental y Pacífico), SAS (Asia Meridional) y LCN (América Latina y Caribe). Desempleo desde 1991; deuda solo del gobierno central.

</details>

<details>
<summary><b>CSV</b> · Eurostat (cuentas nacionales, IAPC, desempleo y deuda)</summary>

`eurostat` · Oficina Estadística de la Unión Europea

- [Página de origen](<https://ec.europa.eu/eurostat/data/database>) · `download` · 2026-12-17
- **Licencia** · Reutilización libre citando la fuente (Decisión 2011/833/UE)
- **Cobertura** · 1995–2025

API SDMX de Eurostat: nama_10_gdp, nama_10_pc, prc_hicp_aind, une_rt_a y gov_10dd_edpt1. Zona euro = EA21 (composición fija de 2026, con Bulgaria), salvo en el IAPC, que no publica EA21 y usa EA (composición de cada año); UE = EU27_2020. PIB desde 1995, IAPC desde 1996, desempleo desde 2009 y deuda desde 1995.

</details>

<details>
<summary><b>CSV</b> · World Economic Outlook database, octubre de 2026</summary>

`imf_weo` · Fondo Monetario Internacional

- [Página de origen](<https://data.imf.org/en/datasets/IMF.RES:WEO>) · `manual` · 2026-11-29
- **Licencia** · © Fondo Monetario Internacional; uso con cita de la fuente
- **Cobertura** · 1980–2025

Descargado a mano desde el portal de datos del FMI (edición de octubre de 2026). Se descartan las proyecciones: por país, los años posteriores a LATEST_ACTUAL_ANNUAL_DATA; en los grupos, que no traen ese dato, los posteriores a 2025. Grupos: G001 mundo, G163 zona euro, G998 UE y, a la espera de definir Europa y Asia, G903 Europa emergente y en desarrollo y G505 Asia emergente y en desarrollo. Pesa 55 MB: no se versiona.

</details>

<details>
<summary><b>CSV</b> · FRED (precio del petróleo WTI e IPC de EE. UU.)</summary>

`fred` · Banco de la Reserva Federal de St. Louis

- [Página de origen](<https://fred.stlouisfed.org/graph/fredgraph.csv?id=WTISPLC,CPIAUCNS>) · `manual` · 2026-11-29
- **Licencia** · Dominio público (series de fuentes oficiales de EE. UU.)
- **Cobertura** · 1913–2025; USA; oil_crises_stagflation

Descargado a mano: FRED no responde a descargas automáticas desde este equipo. Series mensuales convertidas en medias anuales (solo años completos): WTISPLC, petróleo WTI desde 1946, y CPIAUCNS, IPC urbano sin desestacionalizar desde 1913.

</details>

## Documentos · 76

<details>
<summary><b>JSON</b> · Nombres de países en español (CLDR, Banco Mundial y Wikidata)</summary>

`country_names` · Unicode CLDR, Banco Mundial y Wikidata

- [Página de origen](<https://cldr.unicode.org/>) · `download` · 2026-12-17
- **Licencia** · Unicode License v3 (CLDR), CC BY 4.0 (Banco Mundial) y CC0 (Wikidata)
- **Cobertura** · 1900–2026

Alimenta el catálogo de territorios (countries_source en config/territories.yaml): nombre común de cada país (CLDR), código ISO3 y nombre oficial en español e inglés (Banco Mundial) y los Estados que ya no existen con su código ISO3 (Wikidata). Así cualquier país que publiquen las fuentes de datos se ingiere y se reconoce en las preguntas sin añadirlo a mano.

</details>

<details>
<summary><b>HTML</b> · Federal Reserve History, ensayos</summary>

`fed_history_essays` · Sistema de la Reserva Federal

- [Página de origen](<https://www.federalreservehistory.org/essays>) · `download` · 2026-11-29
- **Licencia** · Uso con cita de la fuente
- **Cobertura** · 1913–2010; USA

Ensayos breves y revisados sobre episodios de la historia económica de EE. UU.

</details>

<details>
<summary><b>TXT</b> · The Economic Consequences of the Peace</summary>

`keynes_consequences_peace` · John Maynard Keynes (1919), edición de Project Gutenberg

- [Página de origen](<https://gutenberg.pglaf.org/1/5/7/7/15776/15776-0.txt>) · `download` · 2026-11-29
- **Licencia** · Dominio público
- **Cobertura** · 1914–1919; DEU, FRA, GBR, USA; gold_standard_ww1_interwar

Texto completo en TXT. Reparaciones de guerra y economía europea tras la Primera Guerra Mundial.

</details>

<details>
<summary><b>PDF</b> · Final Act and Related Documents, United Nations Monetary and Financial Conference</summary>

`bretton_woods_final_act` · Departamento de Estado de EE. UU. (1944), digitalizado por FRASER

- [Página de origen](<https://fraser.stlouisfed.org/files/docs/historical/eccles/036%5F17%5F0004.pdf>) · `download` · 2026-11-29
- **Licencia** · Dominio público
- **Cobertura** · 1944–1944; bretton_woods_postwar

Documento escaneado de 127 páginas con una capa de texto OCR hecha por FRASER. Incluye los convenios constitutivos del FMI y del BIRD. Sirve para comparar OCR.

</details>

<details>
<summary><b>PDF</b> · History of the Eighties: Lessons for the Future, cap. 5: The LDC Debt Crisis</summary>

`fdic_ldc_debt_crisis` · Federal Deposit Insurance Corporation (1997)

- [Página de origen](<https://www.fdic.gov/bank/historical/history/191_210.pdf>) · `download` · 2026-11-29
- **Licencia** · Dominio público
- **Cobertura** · 1970–1989; USA, MEX, BRA, ARG; latam_debt_crisis

Capítulo de 20 páginas sobre la crisis de la deuda de los países en desarrollo.

</details>

<details>
<summary><b>PDF</b> · One market, one money (European Economy n.º 44)</summary>

`ec_one_market_one_money` · Comisión Europea (1990)

- [Página de origen](<https://ec.europa.eu/economy_finance/publications/pages/publication7454_en.pdf>) · `download` · 2026-11-29
- **Licencia** · Reutilización autorizada citando la fuente
- **Cobertura** · 1989–1999; EUU; globalization_euro

Evaluación de los costes y beneficios de la unión monetaria. 341 páginas escaneadas con capa de texto.

</details>

<details>
<summary><b>PDF</b> · EMU@10: Successes and challenges after ten years of Economic and Monetary Union</summary>

`ec_emu_at_10` · Comisión Europea (2008)

- [Página de origen](<https://ec.europa.eu/economy_finance/publications/pages/publication12682_en.pdf>) · `download` · 2026-11-29
- **Licencia** · Reutilización autorizada citando la fuente
- **Cobertura** · 1999–2008; EMU; globalization_euro

Balance de los diez primeros años del euro (352 páginas).

</details>

<details>
<summary><b>PDF</b> · World Trade Report 2008, sección B: Globalization and trade</summary>

`wto_wtr_2008_globalization` · Organización Mundial del Comercio (2008)

- [Página de origen](<https://www.wto.org/english/res_e/booksp_e/anrep_e/wtr08-2b_e.pdf>) · `download` · 2026-11-29
- **Licencia** · Uso con cita de la fuente
- **Cobertura** · 1850–2008; WLD; globalization_euro

Historia y causas de la globalización comercial.

</details>

<details>
<summary><b>PDF</b> · The Economic Adjustment Programme for Greece (Occasional Papers n.º 61)</summary>

`ec_greece_programme_2010` · Comisión Europea (2010)

- [Página de origen](<https://ec.europa.eu/economy_finance/publications/occasional_paper/2010/pdf/ocp61_en.pdf>) · `download` · 2026-11-29
- **Licencia** · Reutilización autorizada citando la fuente
- **Cobertura** · 2009–2013; GRC, EMU; euro_debt_crisis

Primer programa de rescate de Grecia.

</details>

<details>
<summary><b>PDF</b> · European Economic Forecast, Spring 2020 (Institutional Paper n.º 125)</summary>

`ec_spring_forecast_2020` · Comisión Europea (2020)

- [Página de origen](<https://economy-finance.ec.europa.eu/system/files/2020-05/ip125_en.pdf>) · `download` · 2026-11-29
- **Licencia** · Reutilización autorizada citando la fuente
- **Cobertura** · 2019–2021; EUU, EMU, ESP, DEU, FRA, ITA; covid19

Previsiones de primavera de 2020, con el primer impacto de la pandemia por país.

</details>

<details>
<summary><b>HTML</b> · Discursos y comunicados de bancos centrales</summary>

`central_bank_speeches` · Reserva Federal y Banco Central Europeo

- [Página de origen](<https://www.ecb.europa.eu/press/key/html/index.en.html>) · `download` · 2026-11-29
- **Licencia** · Uso con cita de la fuente
- **Cobertura** · 1929–2020; USA, EMU

Bernanke reconoce el papel de la Fed en la Gran Depresión; Draghi, «whatever it takes»; el BCE lanza el PEPP.

</details>

<details>
<summary><b>PDF</b> · Informe sobre la crisis financiera y bancaria en España, 2008-2014</summary>

`bde_crisis_2008_2014` · Banco de España (2017)

- [Página de origen](<https://www.bde.es/f/webbde/GAP/Secciones/SalaPrensa/InformacionInteres/ReestructuracionSectorFinanciero/Arc/Fic/InformeCrisis_Completo_web.pdf>) · `download` · 2026-11-29
- **Licencia** · Reutilización autorizada citando la fuente
- **Cobertura** · 2000–2014; ESP; gfc_2008, euro_debt_crisis

En español. Antecedentes (2000-2007), inicio (2008-2011), agravamiento (2012-2013) y normalización (2014).

</details>

<details>
<summary><b>PDF</b> · Informe Anual 2020</summary>

`bde_informe_anual_2020` · Banco de España (2021)

- [Página de origen](<https://www.bde.es/wbe/es/publicaciones/informes-memorias-anuales/informe-anual/informe-anual-2020.html>) · `manual` · 2026-11-29
- **Licencia** · Reutilización autorizada citando la fuente
- **Cobertura** · 2020–2021; ESP; covid19

En español, 322 páginas; el capítulo 1 trata el impacto económico de la pandemia. Descargado a mano.

</details>

<details>
<summary><b>PDF</b> · Los Pactos de la Moncloa (texto completo)</summary>

`pactos_moncloa` · Presidencia del Gobierno (1977)

- [Página de origen](<https://transicion.org/60hitos/TextoIntegroPactosMoncloa.pdf>) · `download` · 2026-11-29
- **Licencia** · Texto oficial de 1977 reproducido por la Fundación Transición Española
- **Cobertura** · 1977–1978; ESP; oil_crises_stagflation

En español, 46 páginas: criterios del 9 de octubre y acuerdo del 27 de octubre de 1977. Respuesta española a la crisis del petróleo y la inflación. Copia de la Fundación Transición Española; la edición de la Biblioteca Cervantes bloquea las descargas automáticas.

</details>

<details>
<summary><b>HTML</b> · Wikipedia en español, artículos de historia económica</summary>

`wikipedia_es` · Wikimedia Foundation

- [Página de origen](<https://es.wikipedia.org>) · `download` · 2026-12-11
- **Licencia** · CC BY-SA 4.0
- **Cobertura** · 1840–2026; gold_standard_ww1_interwar, weimar_hyperinflation, great_depression, bretton_woods_postwar, marshall_plan, oil_crises_stagflation, latam_debt_crisis, japan_lost_decade, post_soviet_transition, china_reform, asian_crisis_1997, dotcom_enron, argentina_2001, gfc_2008, euro_debt_crisis, spain_stabilization_1959, spain_housing_bubble, covid19, globalization_euro, china_mao_era, japan_meiji_modernization, scramble_for_africa, south_africa_apartheid, decolonization_africa, cfa_franc_devaluation, zimbabwe_crisis, biafra_war, suez_crisis, resource_curse_africa, rwanda_post_genocide, mexico_revolution_agrarian, mexico_oil_expropriation_1938, nafta, argentina_peronism, brazil_miracle, brazil_plan_real_1994, chile_pinochet_chicago_boys, chile_allende, cuba_revolution, latam_hyperinflations, venezuela_collapse, ecuador_crisis_dollarization, bolivia_1952_revolution, latam_isi_cepal, mercosur, united_fruit, panama_canal, mossadegh_nationalization, opec_founding, soviet_collectivization, german_reunification, iceland_crisis_2008, manhattan_project, physics_20th_century, cold_war_arms_race

Artículos fijados a una revisión (revid en la URL de la API REST). Sirven de contexto y de enlace entre episodios; no son fuente primaria de cifras.

</details>

<details>
<summary><b>HTML</b> · Wikipedia in English, economic history articles</summary>

`wikipedia_en` · Wikimedia Foundation

- [Página de origen](<https://en.wikipedia.org>) · `download` · 2026-12-11
- **Licencia** · CC BY-SA 4.0
- **Cobertura** · 1500–2026; gold_standard_ww1_interwar, weimar_hyperinflation, great_depression, bretton_woods_postwar, marshall_plan, oil_crises_stagflation, latam_debt_crisis, black_monday_1987, japan_lost_decade, post_soviet_transition, china_reform, ems_crisis_1992_1993, asian_crisis_1997, russia_ltcm_1998, dotcom_enron, argentina_2001, gfc_2008, euro_debt_crisis, spain_crisis_1977_1985, spain_housing_bubble, covid19, inflation_2022, svb_2023, china_mao_era, china_property_crisis, china_republic_era, india_planning_era, green_revolution, india_1991_liberalization, india_2016_demonetisation, japan_postwar_miracle, japan_bubble_1980s, korea_han_river_miracle, east_asian_miracle, indonesia_suharto_new_order, vietnam_doi_moi, pakistan_economic_history, bangladesh_economic_history, scramble_for_africa, south_africa_apartheid, zimbabwe_crisis, decolonization_africa, biafra_war, resource_curse_africa, african_debt_adjustment, cfa_franc_devaluation, ethiopia_economy, rwanda_post_genocide, suez_crisis, africa_china, mexico_revolution_agrarian, mexico_tequila_1994, cuba_revolution, commodity_boom_2003_2014, mossadegh_nationalization, opec_founding, iran_revolution_1979, gulf_sovereign_funds, turkey_crises, iran_iraq_sanctions, rogernomics, australia_recession_1991, soviet_collectivization, soviet_planning, brezhnev_stagnation, thatcherism, brexit, nordic_model, german_reunification, yugoslavia_economy, iceland_crisis_2008, ireland_celtic_tiger, manhattan_project, civil_nuclear_power, physics_20th_century, ww2_war_economy, cold_war_arms_race, space_race, semiconductor_revolution, internet_arpanet, industrial_revolutions, container_shipping, cold_war_end

Artículos fijados a una revisión (revid en la URL de la API REST). Sirven de contexto y de enlace entre episodios; no son fuente primaria de cifras.

</details>

<details>
<summary><b>PDF</b> · Informes del Congressional Research Service sobre crisis financieras</summary>

`crs_reports` · Congressional Research Service (EE. UU.)

- [Página de origen](<https://www.everycrsreport.com>) · `download` · 2026-12-11
- **Licencia** · Dominio público (EE. UU.)
- **Cobertura** · 1985–2010; dotcom_enron, black_monday_1987, asian_crisis_1997, russia_ltcm_1998, argentina_2001, japan_lost_decade, gfc_2008

Informes de análisis para el Congreso de EE. UU. sobre Enron, Asia 1997, Rusia y LTCM, Argentina, Japón y la crisis de 2008. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Informes de la Government Accountability Office sobre crisis financieras</summary>

`gao_reports` · Government Accountability Office (EE. UU.)

- [Página de origen](<https://www.gao.gov>) · `download` · 2026-12-11
- **Licencia** · Dominio público (EE. UU.)
- **Cobertura** · 1997–1999; asian_crisis_1997, russia_ltcm_1998

Informes sobre la reforma financiera tras la crisis asiática y sobre LTCM. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>HTML</b> · Federal Reserve History, ensayos sobre crisis y política monetaria</summary>

`fed_history_crisis` · Sistema de la Reserva Federal

- [Página de origen](<https://www.federalreservehistory.org/essays>) · `download` · 2026-12-11
- **Licencia** · Dominio público (EE. UU.)
- **Cobertura** · 1933–1999; black_monday_1987, asian_crisis_1997, russia_ltcm_1998, great_depression

Ensayos complementarios a fed_history_essays. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Investigaciones y audiencias del Congreso de EE. UU.</summary>

`us_inquiries_hearings` · Congreso de EE. UU. y comisiones de investigación

- [Página de origen](<https://www.govinfo.gov>) · `download` · 2026-12-11
- **Licencia** · Dominio público (EE. UU.)
- **Cobertura** · 1932–2010; dotcom_enron, argentina_2001, gfc_2008, great_depression

Enron, Argentina, la crisis de 2008 y las audiencias Pecora sobre la bolsa de los años veinte. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Junta de la Reserva Federal: informes y documentos de trabajo</summary>

`fed_board_papers` · Junta de Gobernadores de la Reserva Federal

- [Página de origen](<https://www.federalreserve.gov>) · `download` · 2026-12-11
- **Licencia** · Dominio público (EE. UU.)
- **Cobertura** · 1929–2023; russia_ltcm_1998, japan_lost_decade, svb_2023, great_depression, latam_debt_crisis, dotcom_enron

Informe de política monetaria, nota del personal del FOMC, revisión de SVB y documentos FEDS e IFDP. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Publicaciones del Banco de Pagos Internacionales (BIS)</summary>

`bis_publications` · Bank for International Settlements

- [Página de origen](<https://www.bis.org/publ>) · `download` · 2026-12-11
- **Licencia** · Uso libre citando la fuente (términos del BIS)
- **Cobertura** · 1929–2009; russia_ltcm_1998, gfc_2008, great_depression, marshall_plan, bretton_woods_postwar, oil_crises_stagflation, uk_1976_imf_crisis, iran_revolution_1979, nordic_banking_crisis_1990

Capítulo del informe anual de 2009, informe del CGFS de 1998 y documento de trabajo 348 (los informes anuales históricos están en bis_annual_reports_historical). La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Informes y documentos de trabajo del Banco Mundial</summary>

`world_bank_reports` · Banco Mundial

- [Página de origen](<https://documents.worldbank.org>) · `download` · 2026-12-11
- **Licencia** · CC BY 3.0 IGO
- **Cobertura** · 1945–2025; post_soviet_transition, china_reform, east_asian_miracle, china_mao_era, india_planning_era, japan_postwar_miracle, korea_han_river_miracle, indonesia_suharto_new_order, vietnam_doi_moi, pakistan_economic_history, bangladesh_economic_history, african_debt_adjustment

Transición poscomunista, privatización y reformas en China. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Estudios de historia económica (varios)</summary>

`varios_historia` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1944–1999; asian_crisis_1997, bretton_woods_postwar, oil_crises_stagflation

Documentos sueltos sobre Bretton Woods, estanflación, deuda latinoamericana y crisis asiática. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>HTML</b> · Clásicos de la economía en dominio público (varios)</summary>

`varios_clasicos` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Dominio público
- **Cobertura** · 1929–1936; great_depression

Obras completas de Keynes alojadas en Project Gutenberg Australia. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos del Banco de España sobre la economía española</summary>

`bde_documentos` · Banco de España

- [Página de origen](<https://www.bde.es>) · `download` · 2026-12-11
- **Licencia** · Uso con cita de la fuente (Banco de España)
- **Cobertura** · 1957–2022; spain_stabilization_1959, spain_crisis_1977_1985, ems_crisis_1992_1993, globalization_euro, euro_debt_crisis, inflation_2022

Informes de estabilidad financiera, memorias de supervisión y estudios históricos. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos de la DG ECFIN de la Comisión Europea sobre España</summary>

`ec_ecfin_papers` · Comisión Europea, DG ECFIN

- [Página de origen](<https://economy-finance.ec.europa.eu/publications_en>) · `download` · 2026-12-11
- **Licencia** · CC BY 4.0 / reutilización con cita
- **Cobertura** · 1997–2012; gfc_2008, euro_debt_crisis

Desequilibrios macroeconómicos y programa de ajuste del sector financiero español. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Publicaciones del Banco Central Europeo</summary>

`ecb_publications` · Banco Central Europeo

- [Página de origen](<https://www.ecb.europa.eu/pub>) · `download` · 2026-12-11
- **Licencia** · Reutilización con cita de la fuente (BCE)
- **Cobertura** · 1997–2023; globalization_euro, euro_debt_crisis, asian_crisis_1997, dotcom_enron, covid19, inflation_2022

Boletines mensuales de 2012, informe anual de 1998 y documentos de trabajo sobre crisis monetarias, vivienda e inflación. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Estudios sobre la economía española (varios)</summary>

`varios_espana` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1973–2012; spain_crisis_1977_1985, globalization_euro, euro_debt_crisis

Artículos sueltos sobre la reconversión industrial, la adhesión a la CEE y el memorando de 2012. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Brookings: papers sobre crisis financieras e inflación</summary>

`brookings_papers` · Brookings Institution

- [Página de origen](<https://www.brookings.edu>) · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1989–2022; asian_crisis_1997, gfc_2008, euro_debt_crisis, inflation_2022, mexico_tequila_1994, iceland_crisis_2008, post_soviet_transition

Incluye artículos de Brookings Papers on Economic Activity. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Peterson Institute for International Economics, documentos de trabajo</summary>

`piie_papers` · Peterson Institute for International Economics

- [Página de origen](<https://www.piie.com>) · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1982–2023; latam_debt_crisis, asian_crisis_1997, inflation_2022

Crisis asiática y europea, deuda de los años ochenta e inflación tras la pandemia. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos de los bancos de la Reserva Federal (Richmond, San Francisco, Nueva York, Dallas)</summary>

`fed_regional_papers` · Bancos de la Reserva Federal

- [Página de origen](<https://www.richmondfed.org/research>) · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1870–2022; weimar_hyperinflation, great_depression, oil_crises_stagflation, gold_standard_ww1_interwar, latam_debt_crisis, dotcom_enron, gfc_2008, covid19, inflation_2022, china_reform, japan_postwar_miracle, asian_crisis_1997

Documentos de trabajo, informes del personal y Economic Letters. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos sobre Asia de distintos editores (varios)</summary>

`varios_asia` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1950–2001; india_1991_liberalization

Documentos sueltos de distintos editores. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos del IMES del Banco de Japón</summary>

`boj_imes_papers` · Bank of Japan, IMES

- [Página de origen](<https://www.imes.boj.or.jp>) · `download` · 2026-12-11
- **Licencia** · Uso publico segun el editor
- **Cobertura** · 1980–1991; japan_bubble_1980s

Estudios monetarios e históricos sobre Japón. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos del Banco Asiático de Desarrollo</summary>

`adb_papers` · Asian Development Bank

- [Página de origen](<https://www.adb.org>) · `download` · 2026-12-11
- **Licencia** · Uso publico segun el editor
- **Cobertura** · 1950–2019; east_asian_miracle, bangladesh_economic_history

Estudios sobre el desarrollo y las crisis de Asia. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos sobre África de distintos editores (varios)</summary>

`varios_africa` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1980–2009; african_debt_adjustment, zimbabwe_crisis, cfa_franc_devaluation

Documentos sueltos de distintos editores. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos del IISEC sobre la economía de Bolivia</summary>

`iisec_bolivia` · IISEC, Universidad Católica Boliviana

- [Página de origen](<https://iisec.ucb.edu.bo>) · `download` · 2026-12-11
- **Licencia** · Acceso abierto
- **Cobertura** · 1982–1994; latam_hyperinflations

Estudios sobre la hiperinflación y las reformas de Bolivia. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Textos del IPEA sobre Brasil y Perú</summary>

`ipea_brasil` · IPEA

- [Página de origen](<https://www.ipea.gov.br>) · `download` · 2026-12-11
- **Licencia** · Acceso abierto
- **Cobertura** · 1990–1996; brazil_plan_real_1994, latam_hyperinflations

Textos para discusión del Instituto de Pesquisa Econômica Aplicada. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>HTML</b> · Documentos web sobre América Latina de distintos editores (varios)</summary>

`varios_latam_html` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1988–1994; mexico_tequila_1994

Documentos sueltos de distintos editores.

</details>

<details>
<summary><b>PDF</b> · Documentos sobre América Latina de distintos editores (varios)</summary>

`varios_latam` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1870–2024; mexico_tequila_1994, ecuador_crisis_dollarization, panama_canal, venezuela_collapse, united_fruit, latam_isi_cepal, mexico_oil_expropriation_1938, chile_allende

Documentos sueltos de distintos editores. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Artículos de Redalyc sobre América Latina</summary>

`redalyc_papers` · Redalyc

- [Página de origen](<https://www.redalyc.org>) · `download` · 2026-12-11
- **Licencia** · Acceso abierto
- **Cobertura** · 1991–2012; argentina_2001, commodity_boom_2003_2014

Artículos de revistas iberoamericanas de acceso abierto.

</details>

<details>
<summary><b>PDF</b> · Artículos de Problemas del Desarrollo (UNAM)</summary>

`problemas_desarrollo_unam` · Problemas del Desarrollo, UNAM

- [Página de origen](<https://probdes.iiec.unam.mx>) · `download` · 2026-12-11
- **Licencia** · Acceso abierto
- **Cobertura** · 1968–2014; nafta, brazil_miracle

Artículos de la revista del Instituto de Investigaciones Económicas de la UNAM. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos sobre Europa, Oriente Medio y Oceanía de distintos editores (varios)</summary>

`varios_europa_mundo` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1953–2019; uk_1976_imf_crisis, ireland_celtic_tiger, iceland_crisis_2008, post_soviet_transition, turkey_crises, rogernomics, italy_public_debt, gulf_sovereign_funds, brezhnev_stagnation

Documentos sueltos de distintos editores. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Documentos del Sveriges Riksbank</summary>

`riksbank_papers` · Sveriges Riksbank

- [Página de origen](<https://www.riksbank.se>) · `download` · 2026-12-11
- **Licencia** · Riksbank, uso con atribución
- **Cobertura** · 1990–2018; nordic_banking_crisis_1990

Estudios sobre la crisis bancaria sueca y la política monetaria. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>HTML</b> · Milestones del Office of the Historian</summary>

`us_office_historian` · Office of the Historian

- [Página de origen](<https://history.state.gov>) · `download` · 2026-12-11
- **Licencia** · Dominio publico (obra del gobierno de EE.UU.)
- **Cobertura** · 1914–1992; ww2_war_economy, gold_standard_ww1_interwar, manhattan_project, cold_war_arms_race, space_race, cold_war_end

Hitos de la diplomacia estadounidense en el siglo XX.

</details>

<details>
<summary><b>HTML</b> · Hitos de la reconstrucción económica europea</summary>

`state_economic_milestones` · Office of the Historian, U.S. Department of State

- [Página de origen](<https://history.state.gov/milestones>) · `download` · 2026-12-14
- **Licencia** · Dominio público (obra del gobierno de EE. UU.)
- **Cobertura** · 1919–1952; gold_standard_ww1_interwar, weimar_hyperinflation, marshall_plan

</details>

<details>
<summary><b>HTML</b> · Documentos diplomáticos sobre la cooperación económica europea</summary>

`frus_european_recovery` · Office of the Historian, U.S. Department of State

- [Página de origen](<https://history.state.gov/historicaldocuments/frus1950v03>) · `download` · 2026-12-14
- **Licencia** · Dominio público (obra del gobierno de EE. UU.)
- **Cobertura** · 1949–1950; marshall_plan

</details>

<details>
<summary><b>HTML</b> · Historia del Banco de Pagos Internacionales</summary>

`bis_history` · Bank for International Settlements

- [Página de origen](<https://www.bis.org/about/history/overview>) · `download` · 2026-12-14
- **Licencia** · © Bank for International Settlements; uso privado con cita
- **Cobertura** · 1930–1999; marshall_plan, globalization_euro

</details>

<details>
<summary><b>HTML</b> · Historia de la integración europea en los años ochenta</summary>

`eu_integration_history` · Unión Europea

- [Página de origen](<https://european-union.europa.eu/principles-countries-history/history-eu/1980-89_en>) · `download` · 2026-12-14
- **Licencia** · © Unión Europea; uso privado con cita
- **Cobertura** · 1980–1989; globalization_euro

</details>

<details>
<summary><b>HTML</b> · Cronología histórica del Deutsche Bundesbank</summary>

`bundesbank_history` · Deutsche Bundesbank

- [Página de origen](<https://www.bundesbank.de/en/bundesbank/history/timeline-838282>) · `download` · 2026-12-14
- **Licencia** · © Deutsche Bundesbank; uso privado con cita
- **Cobertura** · 1948–2002; german_reunification, globalization_euro

</details>

<details>
<summary><b>HTML</b> · Páginas sobre historia de la ciencia y la tecnología de distintos editores (varios)</summary>

`varios_ciencia_historia` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1939–1958; space_race, manhattan_project

Documentos sueltos de distintos editores.

</details>

<details>
<summary><b>TXT</b> · Clásicos del pensamiento en Project Gutenberg</summary>

`gutenberg_classics` · Project Gutenberg

- [Página de origen](<https://www.gutenberg.org>) · `download` · 2026-12-11
- **Licencia** · Dominio publico (Project Gutenberg)
- **Cobertura** · 1500–2026; physics_20th_century

Textos completos en dominio público de Project Gutenberg.

</details>

<details>
<summary><b>PDF</b> · Historias oficiales de la NASA</summary>

`nasa_history` · NASA History

- [Página de origen](<https://history.nasa.gov>) · `download` · 2026-12-11
- **Licencia** · Dominio publico (obra del gobierno de EE.UU.)
- **Cobertura** · 1958–1975; space_race

Historias oficiales de programas espaciales.

</details>

<details>
<summary><b>HTML</b> · Textos del Marxists Internet Archive</summary>

`marxists_archive` · Marxists Internet Archive

- [Página de origen](<https://www.marxists.org>) · `download` · 2026-12-11
- **Licencia** · Dominio público el texto original; MIA aplica copyleft CC BY-SA a su edición web (ver aviso de cada página)
- **Cobertura** · 1848–2026

Obras del pensamiento marxista y socialista. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Textos clásicos del pensamiento económico y social en PDF (varios)</summary>

`clasicos_pensamiento_pdf` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1867–2026

Documentos sueltos de distintos editores.

</details>

<details>
<summary><b>HTML</b> · Encíclicas y documentos de la Santa Sede</summary>

`vatican_documents` · Santa Sede (vatican.va)

- [Página de origen](<https://www.vatican.va>) · `download` · 2026-12-11
- **Licencia** · Documento pontificio de difusión libre; © Libreria Editrice Vaticana (citar la fuente)
- **Cobertura** · 1891–2026

Doctrina social de la Iglesia sobre economía y trabajo. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Textos del Mises Institute</summary>

`mises_institute` · Mises Institute

- [Página de origen](<https://mises.org>) · `download` · 2026-12-11
- **Licencia** · Descarga gratuita del Mises Institute; verificar condiciones en mises.org
- **Cobertura** · 1871–2026

Textos clásicos de la escuela austriaca. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>HTML</b> · Textos clásicos del pensamiento económico y social (varios)</summary>

`clasicos_pensamiento` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1942–2026

Documentos sueltos de distintos editores. La fecha de publicación solo es fiable en el año (se anota 1 de enero).

</details>

<details>
<summary><b>PDF</b> · Manuales de economía de OpenStax</summary>

`openstax_textbooks` · OpenStax

- [Página de origen](<https://openstax.org>) · `download` · 2026-12-11
- **Licencia** · CC BY 4.0
- **Cobertura** · —

Manuales universitarios de acceso abierto.

</details>

<details>
<summary><b>HTML</b> · Explicaciones del BCE sobre conceptos económicos</summary>

`ecb_conceptos` · Banco Central Europeo

- [Página de origen](<https://www.ecb.europa.eu>) · `download` · 2026-12-11
- **Licencia** · Reutilización BCE con atribución (https://www.ecb.europa.eu/services/disclaimer/html/index.en.html)
- **Cobertura** · —

Páginas divulgativas del BCE (BCE Explainers).

</details>

<details>
<summary><b>HTML</b> · Conceptos económicos básicos de organismos oficiales (varios)</summary>

`conceptos_basicos` · Varios

- — · `download` · 2026-12-11
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · —

Documentos sueltos de distintos editores.

</details>

<details>
<summary><b>HTML</b> · Estudios académicos y de centros de análisis sobre causas y desarrollo económico (varios)</summary>

`analisis_academicos_html` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1924–2024

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Estudios académicos y de centros de análisis sobre causas y desarrollo económico (parte 1) (varios)</summary>

`analisis_academicos_pdf_1` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1900–2024

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Estudios académicos y de centros de análisis sobre causas y desarrollo económico (parte 3) (varios)</summary>

`analisis_academicos_pdf_3` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1914–2023

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>HTML</b> · Estudios de bancos centrales sobre historia, causas y consecuencias de las crisis (varios)</summary>

`analisis_bancos_centrales_html` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1900–2024

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Estudios de bancos centrales sobre historia, causas y consecuencias de las crisis (parte 1) (varios)</summary>

`analisis_bancos_centrales_pdf_1` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1921–2024

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Estudios de bancos centrales sobre historia, causas y consecuencias de las crisis (parte 3) (varios)</summary>

`analisis_bancos_centrales_pdf_3` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1929–2022

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>HTML</b> · Artículos de enciclopedias de economía (Econlib y otras) (varios)</summary>

`analisis_enciclopedias_html` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1900–2000

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>HTML</b> · Documentos de gobiernos e instituciones públicas sobre historia económica (varios)</summary>

`analisis_gobiernos_html` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1900–2004

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Documentos de gobiernos e instituciones públicas sobre historia económica (varios)</summary>

`analisis_gobiernos_pdf` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1939–2023

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>HTML</b> · Informes de organismos internacionales sobre desarrollo, crisis y política económica (varios)</summary>

`analisis_organismos_html` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1950–2015

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Informes de organismos internacionales sobre desarrollo, crisis y política económica (parte 1) (varios)</summary>

`analisis_organismos_pdf_1` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1950–2020

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Informes de organismos internacionales sobre desarrollo, crisis y política económica (parte 2) (varios)</summary>

`analisis_organismos_pdf_2` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1930–2025

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Informes de organismos internacionales sobre desarrollo, crisis y política económica (parte 3) (varios)</summary>

`analisis_organismos_pdf_3` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1929–2026

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Informes de organismos internacionales sobre desarrollo, crisis y política económica (parte 4) (varios)</summary>

`analisis_organismos_pdf_4` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1950–2026

Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Estudios clásicos sobre las causas de las crisis (copias abiertas de autores; varios)</summary>

`analisis_crisis_clasicos_pdf` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Copias de acceso abierto de los autores o de la revista (verificar licencia de cada documento)
- **Cobertura** · 1919–2009; bretton_woods_postwar, gold_standard_ww1_interwar, great_depression

Sustituyen a los documentos de trabajo del NBER que usaban otros grupos: el NBER rechaza las descargas automáticas.

</details>

## Candidatas fuera del corpus · 6

<details>
<summary><b>PDF</b> · Informes anuales históricos del BIS (1934–1992)</summary>

`bis_annual_reports_historical` · Bank for International Settlements

- [Página de origen](<https://www.bis.org/publ>) · `download` · —
- **Licencia** · Uso libre citando la fuente (términos del BIS)
- **Cobertura** · 1929–1992; great_depression, marshall_plan, bretton_woods_postwar, oil_crises_stagflation, uk_1976_imf_crisis, iran_revolution_1979, nordic_banking_crisis_1990

Separados de bis_publications: PDF largos y escaneados cuyo OCR con Docling tarda horas. Pendientes de ingerir aparte.

</details>

<details>
<summary><b>PDF</b> · Policy Debates on Public Finance between the Ministry of Finance and the Bank of Japan from 1930 to 1936</summary>

`imes_takahashi` · Bank of Japan, IMES

- [Página de origen](<https://www.imes.boj.or.jp/research/papers/english/me21-4-4.pdf>) · `download` · —
- **Licencia** · —
- **Cobertura** · 1930–1936; JPN; great_depression

Debates sobre la financiación del déficit y el papel de Takahashi. Revisar derechos de uso antes de incorporar.

</details>

<details>
<summary><b>PDF</b> · Mahatma, Volume 4 (1934–1938)</summary>

`gandhi_village_industries` · M. K. Gandhi website

- [Página de origen](<https://www.mkgandhi.org/ebks/Mahatma_Vol4.pdf>) · `download` · —
- **Licencia** · —
- **Cobertura** · 1934–1938; IND

El capítulo inicial trata la industria rural y el programa de Gandhi. Revisar edición y derechos de uso antes de incorporar.

</details>

<details>
<summary><b>HTML</b> · No Great Wall: Trade, Tariffs, and Nationalism in Republican China, 1927–1945</summary>

`fairbank_china_tariffs` · Fairbank Center for Chinese Studies, Harvard University

- [Página de origen](<https://fairbank.fas.harvard.edu/research/publications/no-great-wall-trade-tariffs-and-nationalism-in-republican-china-1927-1945/>) · `download` · —
- **Licencia** · —
- **Cobertura** · 1927–1945; CHN; china_republic_era

Ficha y resumen de la obra de Felix Boecking sobre aranceles e ingresos públicos. El enlace no da acceso al libro completo.

</details>

<details>
<summary><b>PDF</b> · Estudios académicos y de centros de análisis sobre causas y desarrollo económico (parte 2) (varios)</summary>

`analisis_academicos_pdf_2` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1900–2025

Descargada pero sin ingerir: la extracción con Docling se interrumpió por tiempo. Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>

<details>
<summary><b>PDF</b> · Estudios de bancos centrales sobre historia, causas y consecuencias de las crisis (parte 2) (varios)</summary>

`analisis_bancos_centrales_pdf_2` · Varios

- — · `download` · 2026-12-18
- **Licencia** · Acceso abierto (verificar licencia de cada documento)
- **Cobertura** · 1931–2024

Descargada pero sin ingerir: la extracción con Docling se interrumpió por tiempo. Documentos que usaban otros grupos del curso y no estaban en el corpus; se comprobó que se descargan y no repiten ninguno existente. Episodios y periodo deducidos del título.

</details>
