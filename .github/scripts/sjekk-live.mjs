// Sjekker at den publiserte nettsiden og datakildene den bruker svarer.
// Kjøres av GitHub Actions (live-sjekk.yml). Avslutter med feilkode hvis noe er galt.
import { chromium } from 'playwright';

const SIDE = 'https://hermankvernflaten.github.io/byggbevraing/';
const WKT = 'POLYGON((10.70 59.90,10.80 59.90,10.80 59.95,10.70 59.95,10.70 59.90))';
const ENV = encodeURIComponent('10.70,59.90,10.80,59.95');
const esri = (svc, lag) =>
  `https://kart.miljodirektoratet.no/arcgis/rest/services/${svc}/MapServer/${lag}/query?f=geojson&outFields=*&returnGeometry=false&inSR=4326&geometryType=esriGeometryEnvelope&spatialRel=esriSpatialRelIntersects&geometry=${ENV}`;

const kilder = [
  ['Artskart (rødlistearter)',
    `https://artskart.artsdatabanken.no/publicapi/api/observations/list?crs=EPSG:4326&pageSize=5&filter.wktPolygon=${encodeURIComponent(WKT)}&filter.status=VU&filter.status=NT`,
    j => Array.isArray(j.Observations ?? j.observations ?? j)],
  ['GBIF (artsrikdom)',
    `https://api.gbif.org/v1/occurrence/search?country=NO&hasCoordinate=true&limit=0&facet=speciesKey&facetLimit=5&geometry=${encodeURIComponent(WKT)}`,
    j => typeof j.count === 'number'],
  ['Miljødirektoratet naturtyper', esri('naturtyper_nin', 2), j => Array.isArray(j.features)],
  ['Miljødirektoratet verneområder', esri('vern', 0), j => Array.isArray(j.features)],
  // Reguleringsplaner (nasjonal kopi hos DiBK): et punkt i Sandvika, Bærum, skal gi minst én plan.
  ['DiBK reguleringsplaner',
    'https://nap.ft.dibk.no/services/wms/reguleringsplaner?SERVICE=WMS&VERSION=1.3.0&REQUEST=GetFeatureInfo&LAYERS=rpomrade_vn2&QUERY_LAYERS=rpomrade_vn2&STYLES=&CRS=CRS:84&BBOX=10.516,59.888,10.524,59.892&WIDTH=101&HEIGHT=101&I=50&J=50&INFO_FORMAT=application/json&FEATURE_COUNT=10&BUFFER=50',
    j => Array.isArray(j.features) && j.features.length > 0 && 'plannavn' in j.features[0].properties],
  ['Kartverket stedsnavn',
    'https://ws.geonorge.no/stedsnavn/v1/navn?sok=Oslo&treffPerSide=1&utkoordsys=4326',
    j => Array.isArray(j.navn)],
  ['Kartverket kartfliser', 'https://cache.kartverket.no/v1/wmts/1.0.0/topo/default/webmercator/5/16/8.png', null],
];

const feil = [];
const ok = [];

for (const [navn, url, sjekk] of kilder) {
  try {
    const r = await fetch(url, { signal: AbortSignal.timeout(30000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    if (sjekk) {
      const j = await r.json();
      if (j.error) throw new Error(`feilmelding: ${JSON.stringify(j.error).slice(0, 200)}`);
      if (!sjekk(j)) throw new Error('uventet svarformat');
    }
    ok.push(navn);
  } catch (e) {
    feil.push(`${navn}: ${e.message}`);
  }
}

// Miljødirektoratet flytter naturtypekartet til kart3 (varslet hos Geonorge, gjelder fra 04.01.2027).
// Skriv ut hvordan de nye tjenestene ser ut. Dette gir ikke feilkode, siden de gamle fortsatt kan være i bruk.
const info = [];
for (const svc of ['naturtyper_land', 'vern']) {
  const base = `https://kart3.miljodirektoratet.no/arcgis/rest/services/${svc}/MapServer`;
  try {
    const hent = async u => {
      const r = await fetch(u, { signal: AbortSignal.timeout(30000), headers: { Origin: 'https://hermankvernflaten.github.io' } });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j = await r.json();
      if (j.error) throw new Error(JSON.stringify(j.error).slice(0, 200));
      return [j, r.headers.get('access-control-allow-origin')];
    };
    const [meta, cors] = await hent(`${base}?f=json`);
    info.push(`kart3 ${svc}: CORS ${cors}; formater ${meta.supportedQueryFormats}; lag ${meta.layers.map(l => `${l.id}=${l.name}(${l.type})`).join(', ')}`);
    for (const l of meta.layers.filter(l => !/Group/.test(l.type || '')).slice(0, 1)) {
      const [j] = await hent(`${base}/${l.id}/query?f=geojson&outFields=*&returnGeometry=false&inSR=4326&geometryType=esriGeometryEnvelope&spatialRel=esriSpatialRelIntersects&resultRecordCount=2&geometry=${ENV}`);
      info.push(`kart3 ${svc}/${l.id}: ${j.features?.length} treff; ${JSON.stringify(j.features?.[0]?.properties ?? null).slice(0, 1500)}`);
    }
  } catch (e) {
    info.push(`kart3 ${svc}: ${e.message}`);
  }
}

// Åpne selve siden i en nettleser
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const konsollfeil = [];
  page.on('pageerror', e => konsollfeil.push(e.message));
  // Enkeltfliser som ikke laster gir «Failed to load resource»; det teller ikke som feil i siden.
  page.on('console', m => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) konsollfeil.push(m.text()); });
  const r = await page.goto(SIDE, { waitUntil: 'load', timeout: 60000 });
  if (!r || !r.ok()) throw new Error(`HTTP ${r && r.status()}`);
  await page.waitForSelector('.leaflet-container', { timeout: 30000 });
  const biblioteker = await page.evaluate(() => ({ L: typeof L, draw: typeof L?.Draw, turf: typeof turf }));
  for (const [k, v] of Object.entries(biblioteker)) if (v === 'undefined') feil.push(`Nettsiden: biblioteket ${k} lastet ikke`);
  if (konsollfeil.length) feil.push(`Nettsiden: feil i nettleserkonsollen: ${konsollfeil.slice(0, 5).join(' | ')}`);
  else ok.push('Nettsiden laster med kart');
} catch (e) {
  feil.push(`Nettsiden: ${e.message}`);
} finally {
  await browser.close();
}

const rapport = [
  '## Live-sjekk av nettsiden',
  '',
  ...ok.map(n => `- ✅ ${n}`),
  ...feil.map(n => `- ❌ ${n}`),
  ...info.map(n => `- ℹ️ ${n}`),
].join('\n');
console.log(rapport);
if (process.env.GITHUB_STEP_SUMMARY) {
  const fs = await import('node:fs');
  fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, rapport + '\n');
}
process.exit(feil.length ? 1 : 0);
