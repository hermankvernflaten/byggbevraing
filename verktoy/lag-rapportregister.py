#!/usr/bin/env python3
"""Lager data/rapporter.json: register over norske naturrapporter med stedsnavnene de nevner.

Kilde: Nasjonalt vitenarkiv (NVA, api.nva.unit.no). API-et kan ikke leses direkte fra nettsiden
(CORS er bare åpent for nva.sikt.no), derfor ligger registeret som en fil i repoet.
Kjør på nytt for å få med nye rapporter:  python3 verktoy/lag-rapportregister.py
"""
import collections, datetime, json, pathlib, re, subprocess, sys, time
import urllib.parse as up
from concurrent.futures import ThreadPoolExecutor

API = 'https://api.nva.unit.no/search/resources?'
UT = pathlib.Path(__file__).resolve().parent.parent / 'data' / 'rapporter.json'
ORD = ['naturtyper', 'naturtypekartlegging', 'naturverdier', 'biologisk mangfold', 'naturmangfold', 'rødliste', 'rødlistearter',
       'flora', 'vegetasjon', 'vegetasjonskartlegging', 'fauna', 'fugl', 'fuglefauna', 'hekkefugl', 'hubro', 'bunndyr',
       'fiskebiologiske undersøkelser', 'ørret', 'laks', 'elvemusling', 'amfibier', 'insekter', 'sopp lav', 'moser', 'flaggermus',
       'villrein', 'fjellrev', 'kulturlandskap', 'slåttemark', 'myr', 'miljø-DNA', 'ferskvannsbiologi', 'botaniske undersøkelser',
       'ornitologiske', 'zoologiske', 'fremmede arter', 'verneverdier', 'konsekvensutredning naturmiljø', 'marint naturmangfold',
       'ålegras', 'artsmangfold']
SERIER = ['NINA Rapport', 'NINA Oppdragsmelding', 'NINA Forskningsrapport', 'Naturhistorisk rapport',
          'Vitenskapsmuseet Rapport Zoologisk', 'Vitenskapsmuseet Rapport Botanisk', 'LFI', 'Biofokus', 'Miljøfaglig Utredning']
# Rapporten må handle om arter eller natur, ikke bare nevne et av søkeordene i forbifarten.
NATUR = re.compile(r'naturtype|naturverdi|mangfold|rødlist|raudlist|flora|vegetasjon|fauna|fugl|hekk|hubro|bunndyr|botanisk|zoologisk|ornitolog|'
                   r'ørret|aure|laks|røye|elvemusling|amfibi|salamander|insekt|sommerfugl|humle|bille|lavart|moseart|sopp|flaggermus|villrein|rein\b|'
                   r'fjellrev|gaupe|jerv|ulv\b|bjørn|slåttemark|slåttemyr|våtmark|ålegras|artsmangfold|fremmede art|fremmedart|verneverdi|naturreservat|'
                   r'biodiversity|vegetation|species|birds?\b|habitat|salmon|trout|wildlife', re.I)
VANLIGE = set('nina nibio niva ntnu nmbu uio lfi rapport norge noreg norway norwegian norsk norske miljødirektoratet fylkesmannen statsforvalteren '
              'nøkkelord key words dna dna-analyser the and sverige finland'.split())
TYPER = {'ReportResearch', 'ReportBasic', 'ReportPolicy', 'ReportWorkingPaper'}


def hent(url):
    for forsok in range(4):
        r = subprocess.run(['curl', '-sf', '-m', '60', url], capture_output=True, text=True)
        try:
            return json.loads(r.stdout)
        except ValueError:
            time.sleep(1 + 2 * forsok)
    raise SystemExit('Fikk ikke svar fra ' + url)


def sok(felt, verdi):
    # Rekkefølgen kan endre seg litt mellom sidene, så hent på nytt til alle treffene er med
    alle = {}
    for _ in range(4):
        fra = 0
        while True:
            j = hent(API + up.urlencode({'contextType': 'Report', felt: verdi, 'size': 100, 'from': fra}))
            hits = j.get('hits') or []
            alle.update((h['identifier'], h) for h in hits)
            fra += len(hits)
            if not hits or fra >= j['totalHits']:
                break
        if len(alle) >= j['totalHits']:
            break
    return list(alle.values())


def main():
    oppg = [('query', o) for o in ORD] + [('series', s) for s in SERIER]
    poster = {}
    with ThreadPoolExecutor(5) as p:
        for treff in p.map(lambda x: sok(*x), oppg):
            for h in treff:
                poster[h['identifier']] = h
    print('hentet', len(poster), file=sys.stderr)

    rader, sma, store = [], collections.Counter(), collections.Counter()
    for h in poster.values():
        e = h['entityDescription']
        ref = e.get('reference') or {}
        typ = (ref.get('publicationInstance') or {}).get('type')
        tittel = ' '.join((e.get('mainTitle') or '').split())
        tekst = ' . '.join([tittel] + (e.get('tags') or []) + [e.get('abstract') or ''])
        if typ not in TYPER or not tittel or not NATUR.search(tekst):
            continue
        ctx = ref.get('publicationContext') or {}
        utgiver = (ctx.get('series') or {}).get('name') or (ctx.get('series') or {}).get('title') or (ctx.get('publisher') or {}).get('name') or ''
        # Forfatternavn (Eide, Berg, Hansen …) er ofte også stedsnavn og skal ikke telle som sted
        folk = {o for c in (e.get('contributors') or []) + (e.get('contributorsPreview') or [])
                for o in re.findall(r'[\w-]+', ((c.get('identity') or {}).get('name') or '').lower())}
        rader.append((h['identifier'], folk, tittel, int((e.get('publicationDate') or {}).get('year') or 0), utgiver, tekst))
        for o in re.findall(r'[A-Za-zÆØÅæøåÁáČčĐđŊŋŠšŦŧŽžéèöäüÖÄ-]{3,}', tekst):
            (store if o[0].isupper() else sma)[o.lower()] += 1

    ut = []
    for id_, folk, tittel, aar, utgiver, tekst in rader:
        # Stedsnavn-kandidater: ord med stor forbokstav som sjelden skrives med liten i hele samlingen
        steder = []
        for o in re.findall(r'[A-ZÆØÅÁČĐŊŠŦŽÖÄ][A-Za-zÆØÅæøåÁáČčĐđŊŋŠšŦŧŽžéèöäüÖÄ-]{2,}', tekst):
            l = o.lower()
            if sma[l] * 4 <= store[l] and l not in steder and l not in folk and l not in VANLIGE:
                steder.append(l)
        i_tittel = tittel.lower()
        ut.append([id_, tittel, aar, utgiver, ' '.join(s for s in steder if s not in i_tittel)[:400]])
    ut.sort(key=lambda r: (-r[2], r[1]))
    UT.parent.mkdir(exist_ok=True)
    kommuner = sorted(k['kommunenavnNorsk'].lower() for k in hent('https://ws.geonorge.no/kommuneinfo/v1/kommuner'))
    hode = {'laget': datetime.date.today().isoformat(), 'kilde': 'Nasjonalt vitenarkiv (NVA)', 'felt': ['id (nva.sikt.no/registration/<id>)', 'tittel', 'år', 'utgiver', 'steder'], 'kommuner': kommuner}
    linjer = ',\n'.join(json.dumps(r, ensure_ascii=False, separators=(',', ':')) for r in ut)
    UT.write_text(json.dumps(hode, ensure_ascii=False)[:-1] + ', "rapporter": [\n' + linjer + '\n]}\n', encoding='utf-8')
    print('skrev', len(ut), 'rapporter,', UT.stat().st_size // 1024, 'kB', file=sys.stderr)


main()
