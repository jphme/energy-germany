"""Power adequacy facts for Germany, winter 2026/27.
Refreshes Energy-Charts installed capacity (raw JSON) and writes
data/processed/power_adequacy_facts.csv. Researched facts (from web sources, read 2026-12-08)
are listed in FACTS below; each carries its source URL. Estimates are marked [ESTIMATE]."""
import json, csv, datetime as dt, pathlib, requests
ROOT = pathlib.Path(__file__).resolve().parents[1]
RAW = ROOT/"data/raw/power_adequacy"; RAW.mkdir(parents=True, exist_ok=True)
OUT = ROOT/"data/processed/power_adequacy_facts.csv"
EC = "https://api.energy-charts.info/installed_power?country=de&time_step=yearly"
r = requests.get(EC, timeout=60); r.raise_for_status()
(RAW/"ec_installed_power_yearly.json").write_bytes(r.content)
d = r.json(); t = d["time"]
rows = []
names = {"Fossil brown coal / lignite":"lignite","Fossil hard coal":"hard coal","Fossil gas":"gas",
 "Fossil oil":"oil","Biomass":"biomass","Hydro":"run-of-river/reservoir hydro","Hydro pumped storage":"pumped storage (power)",
 "Battery storage (power)":"battery storage (power)","Battery storage (capacity)":"battery storage (energy)",
 "Wind onshore":"wind onshore","Wind offshore":"wind offshore","Solar AC":"solar (AC)"}
for p in d["production_types"]:
    if p["name"] in names:
        unit = "GWh" if "capacity" in p["name"] else "GW"
        for y in ("2024","2025","2026"):
            v = p["data"][t.index(y)]
            if v is not None:
                rows.append((f"Installed capacity {names[p['name']]} {y}", v, unit, f"{y}-12" if y!="2026" else "2026-12",
                 "https://api.energy-charts.info/installed_power?country=de&time_step=yearly"))
S = "https://www.bundesnetzagentur.de/"
FACTS = [
("Netzreserve requirement winter 2026/27 (total)",7407,"MW","2026-05-22","https://bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260522_Netzreserve.html"),
("Netzreserve requirement winter 2026/27, domestic reserve plants",4742,"MW","2026-05-22","https://bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260522_Netzreserve.html"),
("Netzreserve requirement winter 2026/27, plants abroad",2665,"MW","2026-05-22","https://bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260522_Netzreserve.html"),
("Netzreserve requirement winter 2025/26 (prior year)",6493,"MW","2026-05-22","https://bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260522_Netzreserve.html"),
("Netzreserve requirement 2028/29 (outlook)",8274,"MW","2026-05-22","https://www.bundesnetzagentur.de/netzreserve"),
("Kapazitaetsreserve contracted 3rd period (Oct 2024-Sep 2026; only gas plants per ministry)",1205,"MW","2024-10-01","https://www.bundesnetzagentur.de/DE/Fachthemen/ElektrizitaetundGas/Versorgungssicherheit/KapRes/start.html"),
("Kapazitaetsreserve volume 4th period Oct 2026-Sep 2028 (from draft KapResV; award result not found)",2000,"MW","2026-10-01","https://www.bundesnetzagentur.de/kapres.html?nn=659906"),
("Hard coal plants in electricity-market reserve that Montel analysis says could be reactivated",7.8,"GW","2026-08-31","https://www.pv-magazine.de/2026/08/31/steinkohlekraftwerke-fuer-den-winter-strompreis-runter-co2-emissionen-rauf/"),
("Draft: reserve coal/oil plants may sell on market in declared emergency until at latest 2028-03-31 (not law; open whether procedure starts)","draft","text","2026-11-14","https://www.echo24.de/welt/gasspeicher-im-winter-reiche-prueft-einsatz-von-kohlekraft-zr-94590218.html"),
("Certain hard coal system-relevant plants must stay available until 2031-03-31, not allowed on electricity market","2031-03-31","date","2026-12-08","https://www.bundesnetzagentur.de/DE/Fachthemen/ElektrizitaetundGas/Versorgungssicherheit/Erzeugungskapazitaeten/Systemrelevante_KW/start.html"),
("StromVKG 1st long-duration capacity tender: awarded",5160,"MW (reduced)","2026-11-03","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20261103_StromVKG.html"),
("StromVKG 1st tender: tender volume",4500,"MW (reduced)","2026-11-03","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20261103_StromVKG.html"),
("StromVKG 1st tender: bids submitted (41 bids)",11958,"MW (reduced)","2026-11-03","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20261103_StromVKG.html"),
("StromVKG 1st tender: average award price",155.3,"EUR/kW/year","2026-11-03","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20261103_StromVKG.html"),
("StromVKG 1st tender: price cap",244,"EUR/kW/year","2026-11-03","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20261103_StromVKG.html"),
("StromVKG 1st tender: awards 11 (7 LEAG, 3 RWE, 1 not stated in source); 6 of 7 LEAG awards are fuel-switch (Jaenschwalde, Boxberg)",11,"awards","2026-11-11","https://www.pv-magazine.de/2026/11/11/zweite-ausschreibungsrunde-fuer-reservekraftwerke-laesst-umruestung-stillgelegter-kohlekraftwerke-weiter-zu/"),
("StromVKG 2nd tender bid date (volume reported as 3,840 MW by search snippet, unverified)","2026-12-29","date","2026-12-29","https://bundesnetzagentur.de/DE/Fachthemen/ElektrizitaetundGas/Kapazitaetsmarkt/Ausschreibung/Gebotstermin_Dez26/start.html"),
("StromVKG passed Bundestag","2026-07-09","date","2026-07-09","https://www.zfk.de/politik/deutschland/kohlekraftwerke-netzreserve-strompreis"),
("New capacity from tender not available this winter (earliest commissioning later; date not stated on BNetzA page)","n/a","text","2026-12-08","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20261103_StromVKG.html"),
("Peak load Germany approx. [ESTIMATE; not an official annual max]",80,"GW","2025-09-15","https://www.wko.at/oe/oegew/ausbau-netzinfrastruktur-fuer-versorgungssicherheit.pdf"),
("Net imports/imports 2025 (gross import volume)",76.2,"TWh","2025-12-31","https://www.bundesregierung.de/breg-de/themen/klimaschutz/stromausfall-blackout-2129818"),
("Electricity exports H1 2026",33.9,"TWh","2026-06-30","https://www.cleanthinking.de/dunkelflaute/"),
("Gas-fired generation 2025",60.6,"TWh","2025-12-31","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260105_Smard.html"),
("Gas share of total realized generation 2025 (2024: 13.0%)",13.8,"%","2025-12-31","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260105_Smard.html"),
("Gas-fired generation peak year 2020",95,"TWh","2020-12-31","https://www.umweltbundesamt.de/daten/umweltzustand-trends/energie/kraftwerke-konventionelle-erneuerbare"),
("Total German gas consumption 2025 (2024: 845 TWh)",864,"TWh","2025-12-31","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260109_JahresRueckblickGAS.html"),
("Gas consumption split 2025: households+commerce 40%, industry 60% (power sector not reported separately)","40/60","%","2025-12-31","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260109_JahresRueckblickGAS.html"),
("Gas fuel input for power+CHP-electricity [ESTIMATE: 60.6 TWh_el / ~0.5 efficiency ~ 120 TWh, i.e. ~14% of consumption; includes CHP heat share]",120,"TWh_gas","2025-12-31","derived from the two BNetzA sources above"),
("German LNG terminal imports 2025 (10.3% of gas imports)",106,"TWh","2025-12-31","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2026/20260109_JahresRueckblickGAS.html"),
("Gas storage fill Germany 2026-12-03 (AGSI+ prelim.; 2025-12-03: 65.6%)",49.2,"%","2026-12-03","https://ms-aktuell.de/?p=192500"),
("Gas storage fill Germany 2026-12-02",50.92,"%","2026-12-02","https://www.cleanthinking.de/strompreise-in-der-dunkelflaute/"),
("Gas storage fill Germany 2026-11-12 (142 TWh; EU 71.0%)",57.6,"%","2026-11-12","https://www.echo24.de/welt/gasspeicher-im-winter-reiche-prueft-einsatz-von-kohlekraft-zr-94590218.html"),
("INES: very cold winter like 2010 could empty storage by early Feb 2027","scenario","text","2026-09-08","https://www.zdfheute.de/wirtschaft/gasspeicher-fuellstand-winter-2026-100.html"),
("SEFE ordered to procure and store additional gas by 2026-12-15",8,"TWh","2026-09-30","https://www.echo24.de/welt/gasspeicher-im-winter-reiche-prueft-einsatz-von-kohlekraft-zr-94590218.html"),
("Strategic gas reserve draft law (cabinet 2026-11-11): from 2027, build-up from winter 2027/28",24,"TWh","2026-11-11","https://www.echo24.de/welt/gasspeicher-im-winter-reiche-prueft-einsatz-von-kohlekraft-zr-94590218.html"),
("Gas emergency plan level: Fruehwarnstufe (no source found confirming Alarm/Notfallstufe)","Fruehwarnstufe","text","2026-12-08","https://www.stuttgarter-zeitung.de/inhalt.gaspreis-schock-durch-iran-krieg-wird-gas-jetzt-deutlich-teurer.1405f824-ca7c-4bf6-90b6-08a59e28e60b.html"),
("Hormuz LNG transits Oct 2026 (vs ~100/month pre-war)",27,"tankers","2026-10-31","https://www.topagrar.com/markt/news/gaspreis-knackt-die-100-euro-marke-winterbeginn-mit-knappen-vorraten-20030702.html"),
("THE gas price peak 2026-10-29 (start of 2026 <30)",102,"EUR/MWh","2026-10-29","https://www.topagrar.com/markt/news/gaspreis-knackt-die-100-euro-marke-winterbeginn-mit-knappen-vorraten-20030702.html"),
("TTF 2026-12-02 (~3x year earlier)",84,"EUR/MWh","2026-12-02","https://www.cleanthinking.de/strompreise-in-der-dunkelflaute/"),
("Day-ahead DE-LU daily average 2026-12-03 (highest of 2026; prior high ~351 on 2026-11-10)",558,"EUR/MWh","2026-12-03","https://www.zfk.de/unternehmen/beschaffung/spotpreis-kratzt-an-der-1000-euro-marke"),
("Day-ahead DE-LU peak quarter-hour 2026-12-03 16:45-17:00",994.19,"EUR/MWh","2026-12-03","https://www.cleanthinking.de/strompreise-in-der-dunkelflaute/"),
("Day-ahead DE-LU daily average 2026-12-02",237.84,"EUR/MWh","2026-12-02","https://www.zfk.de/unternehmen/beschaffung/spotpreis-kratzt-an-der-1000-euro-marke"),
("Day-ahead DE-LU daily average 2026-12-04",490.98,"EUR/MWh","2026-12-04","https://www.zfk.de/unternehmen/beschaffung/spotpreis-kratzt-an-der-1000-euro-marke"),
("Generation 2026-12-03: gas 19.2 GW (27%), lignite 12.2 GW (17%); gas+coal 73-75% of mix; wind fell ~20 GW -> ~2 GW; solar peak ~7.1 GW",19.2,"GW gas","2026-12-03","https://www.zfk.de/unternehmen/beschaffung/spotpreis-kratzt-an-der-1000-euro-marke"),
("Annual average day-ahead price 2024",79,"EUR/MWh","2024-12-31","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2025/20251021_Preisspitzen.html"),
("Dunkelflaute 2024: peak price above",900,"EUR/MWh","2024-12-12","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2025/20251021_Preisspitzen.html"),
("Dunkelflaute 6 Nov 2024 17-18h: market capacity still available (BNetzA)",4.5,"GW","2024-11-06","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2025/20251021_Preisspitzen.html"),
("Dunkelflaute 12 Dec 2024 17-18h: market capacity still available (BNetzA)",3.4,"GW","2024-12-12","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2025/20251021_Preisspitzen.html"),
("Hours >300 EUR/MWh in Nov+Dec 2024 (of 1,464 h)",35,"hours","2024-12-31","https://www.cleanthinking.de/dunkelflaute/"),
("Reserves and balancing energy additionally available in Dec 2024 events",12.5,"GW (range 12-13)","2024-12-12","https://www.bundesnetzagentur.de/SharedDocs/Pressemitteilungen/DE/2025/20251021_Preisspitzen.html"),
("Redispatch/grid congestion management total cost 2025 (2024: 2.95 bn)",3.08,"bn EUR","2025-12-31","https://www.bundestag.de/presse/hib/kurzmeldungen-1210750"),
("Redispatch: conventional redispatch cost 2025",1.18,"bn EUR","2025-12-31","https://www.cleanthinking.de/faktencheck-redispatch-drei-milliarden/"),
("Redispatch: reserve plant standby cost 2025",955,"mn EUR","2025-12-31","https://www.cleanthinking.de/faktencheck-redispatch-drei-milliarden/"),
("Redispatch: reserve plant call-up cost 2025",412,"mn EUR","2025-12-31","https://www.cleanthinking.de/faktencheck-redispatch-drei-milliarden/"),
("Redispatch: compensation for curtailed renewables 2025 (2024: 554 mn)",435,"mn EUR","2025-12-31","https://www.bundestag.de/presse/hib/kurzmeldungen-1210750"),
("Grid congestion management volume 2025",30.3,"TWh","2025-12-31","https://www.zfk.de/energie/strom/redispatch-2025-pv-abregelung-verteilnetz"),
("Conventional redispatch volume 2025 (+21%)",6.2,"TWh","2025-12-31","https://www.zfk.de/energie/strom/redispatch-2025-pv-abregelung-verteilnetz"),
("BNetzA Versorgungssicherheitsmonitoring 2025: additional controllable capacity need by 2035",'22-36',"GW","2025-09-03","https://www.bundeswirtschaftsministerium.de/Redaktion/DE/Pressemitteilungen/2025/09/20250903-bundesnetzagentur-legt-bericht-zur-versorgungssicherheit-strom-vor.html"),
("ENTSO-E Winter Outlook 2026-27: Europe-wide RES capacity vs last winter (Germany not named among risk areas in press release; full report not read)",134,"GW","2026-11-13","https://www.entsoe.eu/news/2026/11/13/entso-e-winter-outlook-2026-2027-europe-is-prepared-some-risks-remain-in-specific-areas/"),
("ENTSO-E: Europe battery storage (more than doubled)",38,"GW","2026-11-13","https://www.entsoe.eu/news/2026/11/13/entso-e-winter-outlook-2026-2027-europe-is-prepared-some-risks-remain-in-specific-areas/"),
("ENTSO-E: Europe hard coal+lignite capacity decline vs last winter",6,"GW","2026-11-13","https://www.entsoe.eu/news/2026/11/13/entso-e-winter-outlook-2026-2027-europe-is-prepared-some-risks-remain-in-specific-areas/"),
("§13f EnWG: TSOs may designate gas plants >=50 MW as system-relevant; BNetzA approval; normally <=24 months; fuel supply protected (list 'Stand 2026-03-11' PDF not read)",50,"MW threshold","2026-03-11","https://www.gesetze-im-internet.de/enwg_2005/__13f.html"),
]
rows += FACTS
with open(OUT,"w",newline="",encoding="utf-8") as f:
    w=csv.writer(f); w.writerow(["fact","value","unit","date","source_url"]); w.writerows(rows)
print(len(rows),"rows ->",OUT, "retrieved", dt.datetime.now().astimezone().isoformat(timespec="seconds"))
