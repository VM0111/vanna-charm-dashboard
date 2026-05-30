#!/usr/bin/env python3
"""
Alpha Insight — pobieranie i liczenie ekspozycji dealerów (GEX / Vanna / Charm) dla SPX.

Metoda (jak w open-source G|Flows): pobiera DARMOWY, ~15-min opóźniony łańcuch opcji
SPX z publicznego endpointu CBOE, używa dostarczonej przez CBOE gammy do GEX, a vannę
i charm liczy z modelu Blacka-Scholesa. Wynik zapisuje do data/exposures.json, który
ładuje dashboard (tryb „Na żywo (SPX)").

Bez kluczy API, bez zależności zewnętrznych (tylko biblioteka standardowa).
Uruchom ręcznie albo z crona co ~15 min:  python3 data/fetch_exposures.py
"""
import json, math, re, ssl, sys, urllib.request, urllib.error
from datetime import datetime, timezone, date
from pathlib import Path

# --- Założenia (jawne, do edycji) ---------------------------------
CBOE_URL   = "https://cdn.cboe.com/api/global/delayed_quotes/options/_SPX.json"
RISK_FREE  = 0.045    # przybliżona stopa wolna od ryzyka
DIV_YIELD  = 0.013    # przybliżona stopa dywidendy SPX
DTE_MAX    = 35       # bierzemy ekspiracje do 35 dni (front-end hedgingu)
STRIKE_BAND = 0.10    # strike'i w zakresie spot ± 10%
MULT       = 100      # mnożnik kontraktu SPX
OUT        = Path(__file__).resolve().parent / "exposures.json"

SYM_RE = re.compile(r"^([A-Z]+)(\d{6})([CP])(\d{8})$")

# --- Standardowy rozkład normalny ---------------------------------
def npdf(x): return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)
def ncdf(x): return 0.5 * (1.0 + math.erf(x / math.sqrt(2)))

def bs_d1_d2(S, K, T, r, q, sig):
    srt = sig * math.sqrt(T)
    d1 = (math.log(S / K) + (r - q + 0.5 * sig * sig) * T) / srt
    return d1, d1 - srt

def vanna(S, K, T, r, q, sig):
    """∂Δ/∂σ — identyczna dla call i put."""
    d1, d2 = bs_d1_d2(S, K, T, r, q, sig)
    return -math.exp(-q * T) * npdf(d1) * d2 / sig

def charm(S, K, T, r, q, sig, is_call):
    """∂Δ/∂t (rocznie); dodatni = delta rośnie z czasem."""
    d1, d2 = bs_d1_d2(S, K, T, r, q, sig)
    srt = sig * math.sqrt(T)
    common = math.exp(-q * T) * npdf(d1) * (2 * (r - q) * T - d2 * srt) / (2 * T * srt)
    if is_call:
        return q * math.exp(-q * T) * ncdf(d1) - common
    return -q * math.exp(-q * T) * ncdf(-d1) - common


def fetch():
    req = urllib.request.Request(CBOE_URL, headers={"User-Agent": "Mozilla/5.0 (AlphaInsight)"})
    ctx = ssl.create_default_context()
    try:                                  # preferuj certyfikaty z certifi, jeśli jest
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:
        pass
    try:
        with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.URLError as e:    # macOS bez certów systemowych — fallback
        if isinstance(getattr(e, "reason", None), ssl.SSLError):
            unv = ssl.create_default_context()
            unv.check_hostname = False
            unv.verify_mode = ssl.CERT_NONE
            print("UWAGA: brak certyfikatów CA — pobieram bez weryfikacji SSL "
                  "(publiczne dane CBOE). Zainstaluj 'certifi', by to usunąć.", file=sys.stderr)
            with urllib.request.urlopen(req, timeout=30, context=unv) as r:
                return json.loads(r.read().decode("utf-8"))
        raise


def main():
    try:
        raw = fetch()
    except Exception as e:
        print(f"BŁĄD pobierania danych CBOE: {e}", file=sys.stderr)
        sys.exit(1)

    data = raw["data"]
    spot = float(data["current_price"])
    today = datetime.now(timezone.utc).date()

    # agregacja po strike: [call_gex, put_gex, call_vanna, put_vanna, call_charm, put_charm, c_oi, p_oi]
    by_strike = {}
    expiries = set()
    kept = 0
    for o in data["options"]:
        m = SYM_RE.match(o["option"])
        if not m:
            continue
        _, ymd, cp, k8 = m.groups()
        K = int(k8) / 1000.0
        exp = date(2000 + int(ymd[:2]), int(ymd[2:4]), int(ymd[4:6]))
        dte = (exp - today).days
        oi = float(o.get("open_interest") or 0)
        iv = float(o.get("iv") or 0)
        g = float(o.get("gamma") or 0)

        # filtry: sensowne OI, okno czasowe, pasmo strike, sensowne IV
        if oi <= 0 or dte < 0 or dte > DTE_MAX:
            continue
        if abs(math.log(K / spot)) > math.log(1 + STRIKE_BAND):
            continue
        if not (0.005 < iv < 3.0):
            continue

        T = max(dte, 0.5) / 365.0          # podłoga ~pół dnia, by uniknąć dzielenia przez 0
        is_call = cp == "C"
        try:
            va = vanna(spot, K, T, RISK_FREE, DIV_YIELD, iv)
            ch = charm(spot, K, T, RISK_FREE, DIV_YIELD, iv, is_call)
        except (ValueError, ZeroDivisionError):
            continue

        rec = by_strike.setdefault(K, [0, 0, 0, 0, 0, 0, 0, 0])
        if is_call:
            rec[0] += g * oi;  rec[2] += va * oi;  rec[4] += ch * oi;  rec[6] += oi
        else:
            rec[1] += g * oi;  rec[3] += va * oi;  rec[5] += ch * oi;  rec[7] += oi
        expiries.add(exp.isoformat())
        kept += 1

    if not by_strike:
        print("BŁĄD: brak danych po filtrach.", file=sys.stderr)
        sys.exit(1)

    strikes = sorted(by_strike)
    s2 = spot * spot
    gex_scale   = s2 * 0.01 * MULT / 1e6   # mln $ na 1% ruchu
    flow_scale  = spot * 0.01 * MULT / 1e6 # mln $ (vanna/charm) — skala porównywalna

    gex, van, chm = [], [], []
    for K in strikes:
        cg, pg, cv, pv, cc, pc, c_oi, p_oi = by_strike[K]
        # konwencja dealera (SqueezeMetrics/G|Flows): call +, put −
        gex.append(round((cg - pg) * gex_scale, 2))
        van.append(round((cv - pv) * flow_scale, 2))
        chm.append(round((cc - pc) * flow_scale, 2))

    total_gex = round(sum(gex) / 1000.0, 3)  # mld $ / 1%

    # ściany gamma (magnesy) i proxy poziomu zerowej gammy
    call_wall = strikes[max(range(len(strikes)), key=lambda i: gex[i])]
    put_wall  = strikes[min(range(len(strikes)), key=lambda i: gex[i])]
    cum, flip = 0.0, strikes[0]
    prev_cum = 0.0
    for i, K in enumerate(strikes):
        cum += gex[i]
        if i > 0 and prev_cum < 0 <= cum or prev_cum > 0 >= cum:
            flip = K
        prev_cum = cum
    # vanna flip = strike gdzie net vanna zmienia znak najbliżej spotu
    van_flip = min(strikes, key=lambda K: abs(K - spot))
    for i in range(1, len(strikes)):
        if (van[i-1] < 0 <= van[i]) or (van[i-1] > 0 >= van[i]):
            if abs(strikes[i] - spot) < abs(van_flip - spot):
                van_flip = strikes[i]

    out = {
        "as_of": raw.get("timestamp") or datetime.now(timezone.utc).isoformat(),
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "source": "CBOE delayed (~15 min) _SPX.json",
        "symbol": "SPX",
        "spot": round(spot, 2),
        "dte_max": DTE_MAX,
        "expiries_used": sorted(expiries),
        "contracts_used": kept,
        "units": {"gex": "mln $ / 1% (po strike)", "total_gex": "mld $ / 1%",
                  "vanna": "skala wzgl. (mln $)", "charm": "skala wzgl. (mln $)"},
        "regime": "positive" if total_gex >= 0 else "negative",
        "total_gex": total_gex,
        "gamma_flip": flip,
        "call_wall": call_wall,
        "put_wall": put_wall,
        "vanna_flip": van_flip,
        "strikes": strikes,
        "gex": gex,
        "vanna": van,
        "charm": chm,
        "assumptions": {"risk_free": RISK_FREE, "div_yield": DIV_YIELD,
                        "strike_band": STRIKE_BAND, "mult": MULT},
        "disclaimer": "Dane opóźnione ~15 min. Ekspozycje to przybliżenie (uproszczona "
                      "konwencja dealera). Materiał edukacyjny, nie porada inwestycyjna.",
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1))

    print(f"OK  spot={spot:.2f}  kontraktów={kept}  strike'ów={len(strikes)}")
    print(f"    total GEX={total_gex} mld$/1%  reżim={out['regime']}")
    print(f"    call wall={call_wall}  put wall={put_wall}  gamma flip≈{flip}  vanna flip≈{van_flip}")
    print(f"    expiry: {len(expiries)} ekspiracji do {DTE_MAX} DTE")
    print(f"    -> {OUT}")


if __name__ == "__main__":
    main()
