# Alpha Insight — Vanna × Charm (ES/SPX)

**Alpha Insight** — edukacyjny dashboard ilustrujący jak market makerzy mechanicznie hedgują
pozycje opcyjne przy zmianie ceny i zmienności (Vanna), wraz z upływem czasu (Charm)
oraz w zależności od ekspozycji gamma (GEX).

To w pełni samodzielny plik — żadnego buildu, frameworka ani backendu. Wszystko jest Twoje.

## Co zawiera

- **4 scenariusze rynkowe** (Normalny / Rally / Dump / Blisko wygaśnięcia) — przełączane jednym kliknięciem.
  Każdy aktualizuje KPI, sekwencję wydarzeń i wszystkie wykresy.
- **🔴 Tryb „Na żywo (SPX)"** — realne ekspozycje dealerów (GEX / Vanna / Charm po strike)
  z darmowych, ~15-min opóźnionych danych opcji CBOE (patrz niżej).
- **4 interaktywne wykresy**:
  1. Cena ES × Strefy Vanny (wsparcie / opór)
  2. Charm = Zanik Gammy w Czasie (ATM vs OTM)
  3. Presja Hedgingu MM (buy / sell)
  4. Cena vs Poziomy GEX (gamma magnes)
- **Reguły tradingowe** Vanny i Charmu oraz **matryca decyzyjna GEX × Vanna × Charm**.

> ⚠️ Materiał wyłącznie edukacyjny. Dane są symulowane. Nie stanowi porady inwestycyjnej.

## Uruchomienie lokalne

Najprościej — otwórz `index.html` podwójnym kliknięciem w przeglądarce.

Albo uruchom lokalny serwer:

```bash
cd vanna-charm-dashboard
python3 -m http.server 8090
# otwórz http://localhost:8090
```

## Tryb na żywo (realne dane SPX)

Zakładka **🔴 Na żywo** pokazuje realne ekspozycje dealerów dla SPX (GEX / Vanna / Charm
po strike), liczone z **darmowego, ~15-min opóźnionego** łańcucha opcji CBOE — bez kluczy API
(to samo źródło i metoda co open-source G|Flows).

Odśwież dane (wygeneruj `data/exposures.json`):

```bash
python3 data/fetch_exposures.py
```

Auto-odświeżanie co 15 min w godzinach sesji (cron):

```bash
*/15 9-16 * * 1-5  cd /ścieżka/do/vanna-charm-dashboard && python3 data/fetch_exposures.py
```

- **Źródło:** publiczny endpoint CBOE `_SPX.json` — gamma bierzemy wprost z CBOE, a vannę
  i charm liczymy w modelu Blacka-Scholesa (tylko biblioteka standardowa Pythona).
- **Założenia** (stopa, dywidenda, okno DTE, pasmo strike) zmienisz na górze `fetch_exposures.py`.
- Jeśli zakładka pokazuje „brak danych" — uruchom skrypt i otwórz dashboard przez serwer (nie `file://`).
- Ekspozycje to **przybliżenie** (uproszczona konwencja dealera) — materiał edukacyjny, nie porada inwestycyjna.
- Brak certyfikatów SSL (typowe na macOS)? `pip3 install certifi` albo skrypt sam pobierze bez weryfikacji.

## Publikacja na GitHub Pages + auto-odświeżanie (zalecane)

Repo jest już zainicjowane (gałąź `main`), a auto-odświeżanie danych skonfigurowane w
`.github/workflows/refresh-data.yml` (cron co ~15 min w godzinach sesji US + uruchomienie
ręczne). Zostaje wypchnąć repo i włączyć Pages.

**1. Utwórz repo na GitHub i wypchnij** (z katalogu `vanna-charm-dashboard`):

```bash
# Opcja A — GitHub CLI (jeśli masz „gh"):
gh repo create vanna-charm-dashboard --public --source . --remote origin --push

# Opcja B — bez gh: załóż puste repo na github.com, potem:
git remote add origin https://github.com/<TWOJ-LOGIN>/vanna-charm-dashboard.git
git push -u origin main
```

**2. Włącz Pages:** repo → Settings → Pages → Source: „Deploy from a branch" → gałąź
`main`, katalog `/(root)` → Save. Strona pojawi się pod
`https://<TWOJ-LOGIN>.github.io/vanna-charm-dashboard/`.

**3. Gotowe.** Workflow sam pobiera świeże dane i commituje `data/exposures.json`, a Pages
odświeża stronę. Pierwsze uruchomienie możesz wywołać ręcznie: repo → Actions →
„Odśwież dane SPX" → Run workflow.

> Repo **publiczne** = darmowe Pages i nielimitowane minuty Actions. Repo prywatne wymaga
> planu GitHub Pro dla Pages i ma limit minut Actions. Harmonogramy GitHuba bywają
> opóźnione przy obciążeniu — to normalne (best-effort), więc ~15 min jest orientacyjne.

### Alternatywy (bez auto-odświeżania)
- **Vercel / Netlify** — przeciągnij folder (Framework „Other"). Dane odświeżasz wtedy
  ręcznie skryptem albo własnym cronem / funkcją serverless.

## Jak to dostosować

Wszystko jest w jednym pliku `index.html`:

- **Scenariusze i dane** — obiekt `SCENARIOS` oraz generatory `esPath`, `pressure`, `CHARM_ATM/OTM`.
  Zmień poziomy (`sup`/`res`/`gex`), KPI i kroki sekwencji pod własne założenia.
- **Wygląd** — zmienne CSS w `:root` (kolory, promienie, cienie).
- **Branding** — wordmark „Alpha Insight" (`.brandmark`), tytuł w `<h1>`, podtytuł i badge w nagłówku.

Jedyna zależność zewnętrzna to **Chart.js** ładowany z CDN. Chcesz pełnej niezależności
offline? Pobierz `chart.umd.min.js` lokalnie i podmień adres w `<script>`.
