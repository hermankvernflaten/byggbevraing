# Notater for Claude-agenter

- Eieren (Herman) er ikke vant med GitHub. Skriv til ham på enkel norsk.
- **Live-sjekk:** GitHub Actions-jobben «Live-sjekk av nettsiden» (`.github/workflows/live-sjekk.yml`) kjører hver mandag kl. 06:05 UTC og sjekker den publiserte siden og de ekte datakildene (Artskart, GBIF, Miljødirektoratet, Kartverket) fra GitHubs maskiner. Cloud-containeren når ikke disse vertene selv. Les resultatet med
  `gh api "repos/hermankvernflaten/byggbevraing/actions/workflows/live-sjekk.yml/runs?per_page=1"` og, ved feil, jobbloggen (`.../actions/runs/{id}/jobs`, så `.../actions/jobs/{job_id}/logs`). En ❌ der betyr at noe er galt på den ekte siden: finn årsaken og rett den, eller si tydelig fra til Herman.
- Lokal test i cloud: Playwright med `page.route()` som mocker API-ene og leverer Leaflet, Leaflet.draw og Turf fra npm (CDN er sperret).
- **Rapportregister:** `data/rapporter.json` driver fanen «Forskning og rapporter». Oppdater det omtrent én gang i måneden med `python3 verktoy/lag-rapportregister.py` (krever nettilgang til api.nva.unit.no og ws.geonorge.no). NVA-API-et kan ikke leses fra nettleseren (CORS), derfor ligger registeret som fil.
