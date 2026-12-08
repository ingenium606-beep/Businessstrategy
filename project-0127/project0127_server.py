#!/usr/bin/env python3
"""
Project-0127 · Agent 1 + Agent 2 · Active app (V1)

Run on your PC:
    python project0127_server.py
Then open:  http://127.0.0.1:8127

Agent 1 : you type a search term -> it gathers live data from the category's sources
Agent 2 : receives Agent 1's data package + your requirement -> runs the analysis

Python 3.9+ standard library only. Optional: `pip install pytrends` for Google Trends.
Every source is reported as OK or FAILED (cannot be accessed) - nothing is invented.
"""
import json, re, os, sys, csv, io, statistics, threading, webbrowser
import urllib.request, urllib.parse, urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from concurrent.futures import ThreadPoolExecutor

PORT = 8127
HERE = os.path.dirname(os.path.abspath(__file__))
HTML_FILE = os.path.join(HERE, "Agent1_Agent2_Active_V1.html")
HIST_DIR = "/tmp/p0127_history" if os.environ.get("VERCEL") else os.path.join(HERE, "p0127_history")
AED_PER_USD = 3.6725
G_PER_OZ = 31.1035
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# ---------------------------------------------------------------- categories
# type: exchange | stock | crypto | marketplace | property
CATS = {
 1:  dict(name="Precious metals", type="exchange", hs="HS 71",
          kw=["gold", "silver", "platinum", "palladium", "bullion", "xau"],
          fred=[("DFII10", "US real yield (cost of holding)")],
          drivers=[("DX-Y.NYB", "US dollar index")]),
 2:  dict(name="Jewellery & watches", type="marketplace", hs="HS 71, 91",
          kw=["jewel", "ring", "necklace", "bracelet", "earring", "watch", "rolex", "patek", "omega", "diamond"],
          drivers=[("GC=F", "Gold price (raw material)"), ("CHF=X", "Swiss franc")],
          listings=["dubizzle:jewelry-watches"]),
 5:  dict(name="Food & agriculture", type="exchange", hs="HS 01-24",
          kw=["coffee", "sugar", "wheat", "cocoa", "rice", "corn", "soybean", "food", "dates"],
          drivers=[("CL=F", "Oil (transport/fuel)")]),
 6:  dict(name="Clothing & textiles", type="marketplace", hs="HS 50-64",
          kw=["shirt", "t-shirt", "tshirt", "clothes", "clothing", "dress", "jeans", "shoe", "sneaker",
              "jacket", "abaya", "hoodie", "apparel", "textile"],
          fred=[("CPIAPPSL", "US apparel price index")],
          drivers=[("CL=F", "Oil (polyester cost)")],
          listings=["dubizzle:clothing-accessories"]),
 7:  dict(name="Cars & vehicles", type="marketplace", hs="HS 87",
          kw=["car", "cars", "suv", "nissan", "toyota", "patrol", "land cruiser", "lexus", "bmw",
              "mercedes", "porsche", "kia", "hyundai", "ford", "chevrolet", "honda", "mitsubishi", "spare part"],
          fred=[("CUSR0000SETA02", "US used car price index")],
          drivers=[("CL=F", "Oil (fuel cost)")],
          listings=["yallamotor", "dubizzle:motors"]),
 8:  dict(name="Electronics", type="marketplace", hs="HS 84-85",
          kw=["phone", "iphone", "samsung", "galaxy", "laptop", "macbook", "computer", "tablet", "ipad",
              "playstation", "ps5", "xbox", "camera", "tv"],
          drivers=[("^SOX", "Semiconductor index")],
          listings=["dubizzle:mobile-phones-pdas"]),
 9:  dict(name="Home & furniture", type="marketplace", hs="HS 94",
          kw=["sofa", "furniture", "table", "chair", "bed", "mattress", "wardrobe", "carpet", "rug", "lamp"],
          fred=[("CUSR0000SAH3", "US household furnishings index")],
          drivers=[("LBR=F", "Lumber")],
          listings=["dubizzle:furniture-home-garden"]),
 10: dict(name="Beauty & personal care", type="marketplace", hs="HS 33",
          kw=["perfume", "fragrance", "oud", "makeup", "cosmetic", "skincare", "lipstick", "beauty"],
          fred=[("CUSR0000SEGB", "US personal care index")],
          listings=["dubizzle:clothing-accessories"]),
 11: dict(name="Health products", type="marketplace", hs="HS 30",
          kw=["supplement", "vitamin", "protein", "omega 3", "collagen", "magnesium", "creatine"],
          listings=["iherb"]),
 12: dict(name="Toys, games & sports", type="marketplace", hs="HS 95",
          kw=["toy", "lego", "pokemon", "trading card", "funko", "video game", "bike", "bicycle",
              "treadmill", "gym", "sport"],
          listings=["dubizzle:sports-equipment", "pricecharting"]),
 13: dict(name="Building materials", type="marketplace", hs="HS 25, 68-70",
          kw=["cement", "tile", "tiles", "brick", "marble", "concrete", "rebar"],
          fred=[("WPUSI012011", "US construction materials index")],
          drivers=[("HRC=F", "Steel")]),
 14: dict(name="Chemicals & plastics", type="marketplace", hs="HS 28-40",
          kw=["plastic", "chemical", "resin", "fertilizer", "fertiliser", "polymer"],
          fred=[("PCU325211325211", "US plastic resin index")],
          drivers=[("CL=F", "Oil")]),
 15: dict(name="Books & print", type="marketplace", hs="HS 49",
          kw=["book", "books", "novel", "textbook", "magazine", "comic"],
          fred=[("WPU0913", "US paper price index")]),
 16: dict(name="Art & collectibles", type="marketplace", hs="HS 97",
          kw=["painting", "antique", "collectible", "sculpture", "artwork", "stamp"],
          listings=["pricecharting"]),
 17: dict(name="Music & entertainment", type="marketplace", hs="HS 92",
          kw=["vinyl", "record", "guitar", "piano", "instrument", "album"]),
 18: dict(name="Company stocks", type="stock", hs="Sector code",
          kw=["stock", "shares", "share price"]),
 19: dict(name="Real estate", type="property", hs="Property data",
          kw=["apartment", "villa", "property", "real estate", "flat", "studio", "townhouse"],
          listings=["bayut"]),
 20: dict(name="Crypto", type="crypto", hs="Market data",
          kw=["bitcoin", "btc", "crypto", "ethereum", "eth", "solana", "xrp", "dogecoin"]),
}
# direct ticker map for exchange-traded items
TICKERS = {"gold": "GC=F", "xau": "GC=F", "bullion": "GC=F", "silver": "SI=F", "platinum": "PL=F",
           "palladium": "PA=F", "coffee": "KC=F", "sugar": "SB=F", "wheat": "ZW=F", "cocoa": "CC=F",
           "corn": "ZC=F", "soybean": "ZS=F", "rice": "ZR=F", "cotton": "CT=F", "oil": "CL=F",
           "bitcoin": "BTC-USD", "btc": "BTC-USD", "ethereum": "ETH-USD", "eth": "ETH-USD",
           "solana": "SOL-USD", "xrp": "XRP-USD", "dogecoin": "DOGE-USD"}
# CFTC (legacy futures-only) market name fragments
CFTC_NAMES = {"GC=F": "GOLD - COMMODITY EXCHANGE", "SI=F": "SILVER - COMMODITY EXCHANGE",
              "PL=F": "PLATINUM - NEW YORK MERCANTILE", "KC=F": "COFFEE C - ICE",
              "SB=F": "SUGAR NO. 11 - ICE", "CC=F": "COCOA - ICE", "ZW=F": "WHEAT-SRW - CHICAGO",
              "ZC=F": "CORN - CHICAGO", "CT=F": "COTTON NO. 2 - ICE", "CL=F": "WTI-PHYSICAL"}
NEWS_FEEDS = [("Federal Reserve", "https://www.federalreserve.gov/feeds/press_monetary.xml"),
              ("BLS jobs report", "https://www.bls.gov/feed/empsit.rss"),
              ("MarketWatch Bulletins", "https://feeds.content.dowjones.io/public/rss/mw_bulletins")]

def now():
    return datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")

def fetch(url, timeout=12, accept="*/*"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept,
                                               "Accept-Language": "en-US,en;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")

def src(name, url, layer):
    return {"name": name, "url": url, "layer": layer, "ok": False, "error": None,
            "fetched_at": None, "data": None}

def run_src(s, fn):
    try:
        s["data"] = fn()
        s["ok"] = s["data"] is not None
        if not s["ok"]:
            s["error"] = "No data returned"
    except urllib.error.HTTPError as e:
        s["error"] = f"Cannot be accessed - HTTP {e.code}"
    except Exception as e:  # network, parse, block
        s["error"] = f"Cannot be accessed - {type(e).__name__}: {str(e)[:120]}"
    s["fetched_at"] = now()
    return s

# ---------------------------------------------------------------- gatherers
def g_yahoo_chart(ticker, rng="3mo"):
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(ticker)}"
           f"?range={rng}&interval=1d")
    j = json.loads(fetch(url, accept="application/json"))
    res = j["chart"]["result"][0]
    q = res["indicators"]["quote"][0]
    rows = []
    for i, ts in enumerate(res.get("timestamp") or []):
        c = q["close"][i]
        if c is None:
            continue
        rows.append({"date": datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d"),
                     "open": q["open"][i], "high": q["high"][i], "low": q["low"][i],
                     "close": c, "volume": q["volume"][i]})
    if not rows:
        return None
    m = res.get("meta", {})
    return {"ticker": ticker, "name": m.get("longName") or m.get("shortName") or ticker,
            "currency": m.get("currency"), "exchange": m.get("exchangeName"),
            "type": m.get("instrumentType"), "rows": rows}

def g_yahoo_search(term):
    url = ("https://query2.finance.yahoo.com/v1/finance/search?q="
           + urllib.parse.quote(term) + "&quotesCount=5&newsCount=0")
    j = json.loads(fetch(url, accept="application/json"))
    out = [{"symbol": x.get("symbol"), "name": x.get("shortname") or x.get("longname"),
            "type": x.get("quoteType"), "exchange": x.get("exchDisp")}
           for x in j.get("quotes", []) if x.get("symbol")]
    return out or None

def g_fred(series):
    txt = fetch(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}")
    rows = []
    for r in csv.reader(io.StringIO(txt)):
        if len(r) < 2 or r[1] in ("", ".") or not re.match(r"\d{4}-", r[0]):
            continue
        try:
            rows.append({"date": r[0], "value": float(r[1])})
        except ValueError:
            pass
    return {"series": series, "rows": rows[-30:]} if rows else None

def g_news(term):
    words = [w for w in re.findall(r"[a-z0-9]+", term.lower()) if len(w) >= 3]
    items = []
    for name, url in NEWS_FEEDS:
        try:
            root = ET.fromstring(fetch(url).encode("utf-8"))
        except Exception:
            continue
        for it in root.iter():
            tag = it.tag.split("}")[-1]
            if tag not in ("item", "entry"):
                continue
            t = l = d = ""
            for ch in it:
                ct = ch.tag.split("}")[-1]
                if ct == "title":
                    t = (ch.text or "").strip()
                elif ct == "link":
                    l = (ch.text or ch.get("href") or "").strip()
                elif ct in ("pubDate", "updated", "published", "date"):
                    d = (ch.text or "").strip()
            if t:
                items.append({"feed": name, "title": t, "link": l, "date": d,
                              "match": any(w in t.lower() for w in words)})
    if not items:
        raise RuntimeError("all news feeds failed to load")
    matched = [x for x in items if x["match"]]
    return {"matched": matched[:10], "latest": items[:8], "total": len(items)}

def parse_prices(html, cur="AED"):
    if cur == "AED":
        pats = [r"AED\s*([\d,]{2,}(?:\.\d+)?)", r"([\d,]{2,}(?:\.\d+)?)\s*AED"]
    else:
        pats = [r"\$\s?([\d,]+(?:\.\d{2})?)"]
    vals = []
    for p in pats:
        for m in re.findall(p, html):
            try:
                v = float(m.replace(",", ""))
                if 1 <= v <= 1e9:
                    vals.append(v)
            except ValueError:
                pass
    return vals

def summarise(vals, cur):
    if not vals:
        return None
    vals = sorted(vals)
    return {"currency": cur, "count": len(vals), "min": vals[0], "median": statistics.median(vals),
            "max": vals[-1], "sample": vals[:40]}

def listing_url(kind, term):
    q = urllib.parse.quote_plus(term)
    if kind.startswith("dubizzle:"):
        sec = kind.split(":", 1)[1]
        if sec == "motors":
            return f"https://dubai.dubizzle.com/motors/used-cars/?keyword={q}"
        return f"https://dubai.dubizzle.com/classified/{sec}/?keyword={q}"
    if kind == "yallamotor":
        parts = [p for p in re.findall(r"[a-z0-9]+", term.lower())]
        slug = "/".join(parts[:2]) if len(parts) >= 2 else (parts[0] if parts else "")
        return f"https://uae.yallamotor.com/used-cars/{slug}"
    if kind == "iherb":
        return f"https://ae.iherb.com/search?kw={q}"
    if kind == "pricecharting":
        return f"https://www.pricecharting.com/search-products?q={q}&type=prices"
    if kind == "bayut":
        return "https://www.bayut.com/for-sale/apartments/dubai/"
    return f"https://dubai.dubizzle.com/search/?keyword={q}"

LISTING_NAMES = {"yallamotor": "YallaMotor UAE", "iherb": "iHerb UAE", "pricecharting": "PriceCharting",
                 "bayut": "Bayut (Dubai apartments)"}

def g_listings(kind, term):
    html = fetch(listing_url(kind, term))
    cur = "USD" if kind == "pricecharting" else "AED"
    vals = parse_prices(html, cur)
    if not vals:
        raise RuntimeError("page opened but no prices found (site may block automated access)")
    return summarise(vals, cur)

def g_cftc(ticker):
    frag = CFTC_NAMES.get(ticker)
    if not frag:
        return None
    where = urllib.parse.quote(f"market_and_exchange_names like '%{frag}%'")
    url = ("https://publicreporting.cftc.gov/resource/6dca-aqww.json?$where=" + where
           + "&$order=report_date_as_yyyy_mm_dd%20DESC&$limit=8")
    j = json.loads(fetch(url, accept="application/json"))
    rows = []
    for r in j:
        try:
            L = float(r["noncomm_positions_long_all"]); S = float(r["noncomm_positions_short_all"])
            rows.append({"date": r["report_date_as_yyyy_mm_dd"][:10], "up_bets": L, "down_bets": S,
                         "net": L - S})
        except (KeyError, ValueError):
            pass
    return {"market": j[0].get("market_and_exchange_names") if j else frag, "rows": rows} if rows else None

def g_fng():
    j = json.loads(fetch("https://api.alternative.me/fng/?limit=30", accept="application/json"))
    rows = [{"date": datetime.fromtimestamp(int(x["timestamp"]), timezone.utc).strftime("%Y-%m-%d"),
             "value": int(x["value"]), "label": x["value_classification"]} for x in j.get("data", [])]
    return {"rows": rows} if rows else None

def g_trends(term):
    try:
        from pytrends.request import TrendReq
    except ImportError:
        raise RuntimeError("pytrends not installed - run: pip install pytrends")
    py = TrendReq(hl="en-US", tz=-240)
    py.build_payload([term[:100]], timeframe="today 3-m", geo="AE")
    df = py.interest_over_time()
    if df is None or df.empty:
        return None
    col = df.columns[0]
    return {"geo": "AE", "rows": [{"date": str(i.date()), "value": int(v)} for i, v in df[col].items()]}

# ---------------------------------------------------------------- history (marketplace trend)
def hist_key(term):
    return re.sub(r"[^a-z0-9]+", "_", term.lower()).strip("_")[:60] or "term"

def save_history(term, pkg):
    os.makedirs(HIST_DIR, exist_ok=True)
    path = os.path.join(HIST_DIR, hist_key(term) + ".json")
    try:
        h = json.load(open(path, encoding="utf-8"))
    except Exception:
        h = []
    snap = {"at": pkg["gathered_at"], "listings": {}}
    for s in pkg["sources"]:
        if s["layer"] == "Selling price" and s["ok"] and isinstance(s["data"], dict) and "median" in s["data"]:
            snap["listings"][s["name"]] = {"count": s["data"]["count"], "median": s["data"]["median"]}
    h.append(snap)
    h = h[-120:]
    json.dump(h, open(path, "w", encoding="utf-8"), indent=1)
    return h

def load_history(term):
    try:
        return json.load(open(os.path.join(HIST_DIR, hist_key(term) + ".json"), encoding="utf-8"))
    except Exception:
        return []

# ---------------------------------------------------------------- Agent 1
def classify(term):
    t = " " + term.lower() + " "
    best, bl = None, 0
    for n, c in CATS.items():
        for k in c["kw"]:
            if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", t) and len(k) > bl:
                best, bl = n, len(k)
    return best

def agent1(term):
    term = term.strip()
    pkg = {"agent": "Agent 1 - Data core", "term": term, "gathered_at": now(), "category": None,
           "item_type": None, "ticker": None, "sources": [], "notes": []}
    n = classify(term)
    words = re.findall(r"[a-z0-9]+", term.lower())
    ticker = next((TICKERS[w] for w in words if w in TICKERS), None)
    search_src = None
    if ticker is None and (n is None or CATS[n]["type"] in ("stock", "crypto")):
        search_src = run_src(src("Yahoo Finance search", "https://finance.yahoo.com/lookup?s="
                                 + urllib.parse.quote(term), "Identification"),
                             lambda: g_yahoo_search(term))
        pkg["sources"].append(search_src)
        if search_src["ok"]:
            top = search_src["data"][0]
            ticker = top["symbol"]
            if n is None:
                n = 20 if top["type"] == "CRYPTOCURRENCY" else 18 if top["type"] in ("EQUITY", "ETF") else 1 if top["type"] == "FUTURE" else None
    if n is None:
        pkg["category"] = {"n": 0, "name": "Unmatched - Monz to add a category", "hs": "-"}
        pkg["item_type"] = "marketplace"
        pkg["notes"].append("No category matched; general sources used.")
        cat = dict(listings=["dubizzle:search"])
    else:
        cat = CATS[n]
        pkg["category"] = {"n": n, "name": cat["name"], "hs": cat["hs"]}
        pkg["item_type"] = cat["type"]
    if ticker and pkg["item_type"] == "marketplace":
        pkg["item_type"] = "exchange"
    pkg["ticker"] = ticker

    jobs = []
    if ticker:
        s = src(f"Yahoo Finance {ticker}", f"https://finance.yahoo.com/quote/{urllib.parse.quote(ticker)}/history/",
                "Selling price")
        jobs.append((s, lambda t=ticker: g_yahoo_chart(t)))
        if ticker in CFTC_NAMES:
            s = src("CFTC fund positioning", "https://publicreporting.cftc.gov/", "Demand signals")
            jobs.append((s, lambda t=ticker: g_cftc(t)))
    elif pkg["item_type"] == "exchange":
        pkg["notes"].append("Exchange-type category but no ticker found for this term.")
    for kind in cat.get("listings", []):
        nm = LISTING_NAMES.get(kind, "Dubizzle Dubai - " + kind.split(":", 1)[-1])
        s = src(nm, listing_url(kind, term), "Selling price")
        jobs.append((s, lambda k=kind: g_listings(k, term)))
    for sid, label in cat.get("fred", []):
        s = src(f"FRED {sid} - {label}", f"https://fred.stlouisfed.org/series/{sid}", "Industry data")
        jobs.append((s, lambda x=sid: g_fred(x)))
    for tk, label in cat.get("drivers", []):
        if tk == ticker:
            continue
        s = src(f"Yahoo {tk} - {label}", f"https://finance.yahoo.com/quote/{urllib.parse.quote(tk)}/history/",
                "Price drivers")
        jobs.append((s, lambda t=tk: g_yahoo_chart(t)))
    if pkg["item_type"] == "crypto":
        s = src("Crypto Fear & Greed Index", "https://api.alternative.me/fng/", "Demand signals")
        jobs.append((s, g_fng))
    s = src("News: Fed · BLS · MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_bulletins",
            "Demand signals")
    jobs.append((s, lambda: g_news(term)))
    s = src("Google Trends (UAE)", "https://trends.google.com/trends/explore?geo=AE&q="
            + urllib.parse.quote(term), "Demand signals")
    jobs.append((s, lambda: g_trends(term)))

    with ThreadPoolExecutor(max_workers=8) as ex:
        done = list(ex.map(lambda j: run_src(*j), jobs))
    pkg["sources"].extend(done)
    try:
        pkg["history"] = save_history(term, pkg) if pkg["item_type"] in ("marketplace", "property") else []
    except Exception as e:
        pkg["history"] = []
        pkg["notes"].append(f"History not saved ({type(e).__name__}) - listing trend unavailable on this run.")
    ok = sum(1 for x in pkg["sources"] if x["ok"])
    pkg["summary"] = {"sources_total": len(pkg["sources"]), "sources_ok": ok,
                      "sources_failed": len(pkg["sources"]) - ok}
    return pkg

# ---------------------------------------------------------------- Agent 2
def pct(a, b):
    return None if (a is None or b in (None, 0)) else (a - b) / b * 100

def fmt(v, d=2):
    return "-" if v is None else f"{v:,.{d}f}"

def series_analysis(rows, currency):
    closes = [r["close"] for r in rows]
    vols = [r["volume"] or 0 for r in rows]
    last = rows[-1]
    out = {"last_date": last["date"], "last_close": last["close"], "currency": currency}
    out["day_change_pct"] = pct(closes[-1], closes[-2]) if len(closes) > 1 else None
    out["week_change_pct"] = pct(closes[-1], closes[-6]) if len(closes) > 5 else None
    out["month_change_pct"] = pct(closes[-1], closes[-22]) if len(closes) > 21 else None
    win = rows[-30:]
    hi = max(r["high"] or r["close"] for r in win); lo = min(r["low"] or r["close"] for r in win)
    out["range30"] = {"low": lo, "high": hi,
                      "position_pct": None if hi == lo else (last["close"] - lo) / (hi - lo) * 100}
    moves = [abs(pct(closes[i], closes[i - 1])) for i in range(max(1, len(closes) - 30), len(closes))]
    out["normal_daily_move_pct"] = statistics.mean(moves) if moves else None
    v30 = [v for v in vols[-31:-1] if v]
    out["volume_last"] = vols[-1]
    out["volume_avg30"] = statistics.mean(v30) if v30 else None
    out["volume_vs_avg_pct"] = pct(vols[-1], out["volume_avg30"]) if out["volume_avg30"] else None
    out["volume_broken"] = (not v30) or (len(set(vols[-5:])) <= 2 and len(vols) >= 5) or max(vols[-5:]) < 100
    up = 0
    for i in range(len(closes) - 1, 0, -1):
        if closes[i] > closes[i - 1]:
            up += 1
        else:
            break
    out["up_days_in_row"] = up
    out["climax"] = bool(out["volume_avg30"] and vols[-1] >= 2 * out["volume_avg30"] and up >= 3
                         and last["close"] >= 0.98 * hi)
    if currency == "USD":
        out["last_close_aed"] = last["close"] * AED_PER_USD
    out["chart"] = [{"d": r["date"], "c": r["close"]} for r in rows[-60:]]
    return out

def vote(x, up_th, down_th):
    if x is None:
        return 0
    return 1 if x >= up_th else -1 if x <= down_th else 0

def agent2(pkg, requirement):
    t = pkg.get("item_type")
    srcs = pkg.get("sources", [])
    get = lambda layer: [s for s in srcs if s["layer"] == layer and s["ok"]]
    failed = [s for s in srcs if not s["ok"]]
    res = {"agent": "Agent 2 - Market analysis", "term": pkg.get("term"), "requirement": requirement,
           "item_type": t, "analysed_at": now(), "cards": [], "signals": [], "flags": []}

    def card(title, status, lines, src_names, chart=None):
        res["cards"].append({"title": title, "status": status, "lines": lines, "sources": src_names,
                             "chart": chart})

    def sig(name, v, why):
        res["signals"].append({"name": name, "vote": v, "why": why})

    main = next((s for s in get("Selling price") if s["data"] and "rows" in s["data"]), None)
    # ---------------- exchange / stock / crypto
    if t in ("exchange", "stock", "crypto") and main:
        d = main["data"]; a = series_analysis(d["rows"], d.get("currency"))
        cur = a["currency"] or ""
        L = [f"Last close {a['last_date']}: {fmt(a['last_close'])} {cur}"]
        if a.get("last_close_aed"):
            L.append(f"= AED {fmt(a['last_close_aed'])}"
                     + (f"  ·  AED {fmt(a['last_close_aed'] / G_PER_OZ)} per gram" if d['ticker'] in ('GC=F', 'SI=F', 'PL=F', 'PA=F') else ""))
        L.append(f"Day {fmt(a['day_change_pct'])}%  ·  Week {fmt(a['week_change_pct'])}%  ·  Month {fmt(a['month_change_pct'])}%")
        r = a["range30"]
        L.append(f"30-day range {fmt(r['low'])} – {fmt(r['high'])}  ·  now at {fmt(r['position_pct'], 0)}% of range")
        L.append(f"Normal daily move: ±{fmt(a['normal_daily_move_pct'])}%")
        card("Price & trading status", "ok", L, [main["name"]], a["chart"])
        sig("5-day trend", vote(a["week_change_pct"], 1, -1), f"Week change {fmt(a['week_change_pct'])}%")
        # interest + liquidity
        if a["volume_broken"]:
            card("Investor interest (volume)", "warn",
                 ["⚠ Volume data from this source is unreliable (missing/duplicated/near zero) — not used."],
                 [main["name"]])
            res["flags"].append(f"{main['name']}: volume unreliable — interest signal skipped")
        else:
            L = [f"Last volume {fmt(a['volume_last'], 0)} vs 30-day avg {fmt(a['volume_avg30'], 0)} "
                 f"({fmt(a['volume_vs_avg_pct'], 0)}%)",
                 f"{a['up_days_in_row']} up day(s) in a row"]
            if a["climax"]:
                L.append("🚩 Buying climax: volume ≥2× average after 3+ up days near the 30-day high — Red flag. Sell or take profit.")
                res["flags"].append("🚩 Buying climax detected")
            card("Investor interest (volume)", "ok", L, [main["name"]])
            vv = a["volume_vs_avg_pct"]; dd = a["day_change_pct"] or 0
            sig("Investor interest", (1 if dd > 0 else -1) if vv is not None and vv > 10 else 0,
                f"Volume {fmt(vv, 0)}% vs average on a {'rising' if dd > 0 else 'falling'} day")
            liq = "Normal"
            if vv is not None and vv < -50:
                liq = "Thin — avoid trading today"
            if vv is not None and vv > 100 and abs(dd) > 2 * (a["normal_daily_move_pct"] or 99):
                liq = "Stressed — avoid trading today"
            card("Liquidity", "ok", [f"Market condition: {liq}", "Bid/ask spread: not in this source (chart data only)"],
                 [main["name"]])
    elif t in ("exchange", "stock", "crypto"):
        card("Price & trading status", "fail", ["❌ No price data — the price source cannot be accessed."], [])
    # ---------------- marketplace / property
    if t in ("marketplace", "property"):
        lst = [s for s in get("Selling price") if s["data"] and "median" in s["data"]]
        if lst:
            L = []
            for s in lst:
                d = s["data"]
                L.append(f"{s['name']}: {d['count']} prices found · lowest {d['currency']} {fmt(d['min'], 0)} · "
                         f"median {d['currency']} {fmt(d['median'], 0)} · highest {d['currency']} {fmt(d['max'], 0)}")
            L.append("Note: prices are read from the listing pages for your search term; ads may include accessories or unrelated items.")
            card("Price & trading status (listings)", "ok", L, [s["name"] for s in lst])
            hist = pkg.get("history") or []
            prev = [h for h in hist[:-1] if h.get("listings")]
            if prev:
                p = prev[-1]["listings"]; c = hist[-1]["listings"]; L = []
                for k, v in c.items():
                    if k in p:
                        dc = pct(v["count"], p[k]["count"]); dm = pct(v["median"], p[k]["median"])
                        L.append(f"{k}: listings {p[k]['count']} → {v['count']} ({fmt(dc, 0)}%) · "
                                 f"median price {fmt(dm, 1)}% since {prev[-1]['at'][:10]}")
                        sig("Listing price trend", vote(dm, 2, -2), f"{k} median {fmt(dm, 1)}%")
                        sig("Supply (listings)", vote(-dc if dc is not None else None, 10, -10),
                            f"{k} listings {fmt(dc, 0)}% (more listings = more supply)")
                card("Investor interest / supply (vs previous run)", "ok", L or ["No comparable earlier run."],
                     list(c.keys()))
            else:
                card("Investor interest / supply (vs previous run)", "warn",
                     ["First run for this term — trend appears from the next run (history saved on your PC)."], [])
            tot = sum(s["data"]["count"] for s in lst)
            card("Liquidity", "ok", [f"{tot} prices found across sources → "
                                     + ("easy to buy/sell (many listings)" if tot >= 40 else "moderate" if tot >= 10 else "thin — few listings")],
                 [s["name"] for s in lst])
        else:
            card("Price & trading status (listings)", "fail",
                 ["❌ No listing prices — every marketplace source for this item cannot be accessed or returned no prices."],
                 [])
    # ---------------- demand / industry
    ind = get("Industry data")
    if ind:
        L = []
        for s in ind:
            rows = s["data"]["rows"]
            if len(rows) >= 13:
                ch = pct(rows[-1]["value"], rows[-13]["value"])
                L.append(f"{s['name']}: {rows[-1]['value']:,.2f} ({rows[-1]['date']}) · {fmt(ch, 1)}% vs 12 obs. ago")
                sig("Industry price index", vote(ch, 2, -2), f"{s['name'].split(' - ')[0]} {fmt(ch, 1)}% y/y")
            else:
                L.append(f"{s['name']}: {rows[-1]['value']:,.2f} ({rows[-1]['date']})")
        card("Demand / industry data", "ok", L, [s["name"] for s in ind])
    # ---------------- drivers
    drv = get("Price drivers")
    if drv:
        L = []
        for s in drv:
            a = series_analysis(s["data"]["rows"], s["data"].get("currency"))
            L.append(f"{s['name']}: {fmt(a['last_close'])} · week {fmt(a['week_change_pct'])}% · month {fmt(a['month_change_pct'])}%")
        card("Price drivers", "ok", L, [s["name"] for s in drv])
    # ---------------- fund bets
    cf = next((s for s in get("Demand signals") if s["name"].startswith("CFTC")), None)
    if cf:
        r = cf["data"]["rows"]; L = []
        a, b = r[0], (r[1] if len(r) > 1 else None)
        hi = "up" if a["up_bets"] >= a["down_bets"] else "down"
        L.append(f"Contracts held by funds betting the price goes UP: {fmt(a['up_bets'], 0)}" + ("  ◀ higher" if hi == "up" else ""))
        L.append(f"Contracts held by funds betting the price goes DOWN: {fmt(a['down_bets'], 0)}" + ("  ◀ higher" if hi == "down" else ""))
        if b:
            wc = a["net"] - b["net"]
            L.append(f"More up-bets than down-bets: {fmt(a['net'], 0)} · change this week: {fmt(wc, 0)} (as of {a['date']})")
            sig("Fund bets", 1 if wc > 0 else -1 if wc < 0 else 0, f"Net up-bets changed {fmt(wc, 0)} this week")
        L.append("Who: big investment funds (CFTC does not name them). Why: to profit from price moves.")
        card("Fund bets", "ok", L, [cf["name"]])
    elif t == "exchange":
        card("Fund bets", "warn", ["Not available for this item (no CFTC market or source cannot be accessed)."], [])
    # ---------------- crypto mood
    fg = next((s for s in get("Demand signals") if s["name"].startswith("Crypto Fear")), None)
    if fg:
        r = fg["data"]["rows"]
        card("Crypto mood", "ok", [f"Fear & Greed: {r[0]['value']} = {r[0]['label']} ({r[0]['date']})",
                                   f"7 days ago: {r[min(7, len(r) - 1)]['value']}"], [fg["name"]])
    # ---------------- search + news
    tr = next((s for s in get("Demand signals") if s["name"].startswith("Google Trends")), None)
    if tr:
        r = tr["data"]["rows"]
        last4 = statistics.mean(x["value"] for x in r[-4:]); prev = statistics.mean(x["value"] for x in r[:-4] or r)
        ch = pct(last4, prev)
        card("Search interest (UAE)", "ok", [f"Last 4 weeks avg {fmt(last4, 0)} vs earlier {fmt(prev, 0)} ({fmt(ch, 0)}%)"],
             [tr["name"]])
        sig("Search interest", vote(ch, 15, -15), f"Searches {fmt(ch, 0)}%")
    nw = next((s for s in get("Demand signals") if s["name"].startswith("News")), None)
    if nw:
        m = nw["data"]["matched"]
        L = [f"{len(m)} headline(s) mention '{pkg.get('term')}'"]
        for x in (m or nw["data"]["latest"])[:5]:
            L.append(f"{'' if m else '[context] '}{x['feed']}: {x['title']}" + (f" — {x['date'][:16]}" if x['date'] else ""))
        card("News headlines", "ok", L, [nw["name"]])
    # ---------------- failed sources
    for s in failed:
        res["flags"].append(f"❌ {s['name']}: {s['error']}")
    # ---------------- answer to requirement (signal summary, no forecast)
    tot = sum(x["vote"] for x in res["signals"]); n = len(res["signals"])
    if n == 0:
        lean = "Not enough data to analyse"
    else:
        lean = "Leaning UP" if tot >= 2 else "Leaning DOWN" if tot <= -2 else "Mixed / no clear direction"
    rq = (requirement or "").lower()
    if n == 0:
        ans = "Cannot answer yet — no source returned usable data. See the flags below."
    elif any(w in rq for w in ("buy", "purchase", "invest")):
        ans = {"Leaning UP": "Signals favour buying sooner rather than later.",
               "Leaning DOWN": "Signals favour waiting — prices may soften.",
               }.get(lean, "No clear edge — buying now or later carries similar risk on current data.")
    elif any(w in rq for w in ("sell", "exit", "profit")):
        ans = {"Leaning UP": "Signals favour holding — the trend still points up.",
               "Leaning DOWN": "Signals favour selling sooner rather than later.",
               }.get(lean, "No clear edge for selling now vs later.")
    else:
        ans = "Direction summary of the signals below."
    res["answer"] = {"lean": lean, "net_vote": tot, "signals_counted": n, "text": ans,
                     "note": "Signal summary from Agent 2 only. The AED forecast is Agent 6's job after Agent 4 verifies."}
    return res

# ---------------------------------------------------------------- web server
class H(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, fmt_, *a):
        sys.stdout.write("[%s] %s\n" % (now(), fmt_ % a))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ("/", "/index.html", "/api", "/api/") and not os.path.exists(HTML_FILE):
            self._send(200, json.dumps({"ok": True, "service": "Project-0127 Agents 1+2",
                                        "endpoints": ["/api/ping", "/api/agent1?q=TERM", "POST /api/agent2"]}))
        elif u.path in ("/", "/index.html"):
            try:
                self._send(200, open(HTML_FILE, encoding="utf-8").read(), "text/html")
            except FileNotFoundError:
                self._send(404, "Agent1_Agent2_Active_V1.html not found next to the server file", "text/plain")
        elif u.path == "/api/agent1":
            q = urllib.parse.parse_qs(u.query).get("q", [""])[0].strip()
            if not q:
                return self._send(400, json.dumps({"error": "Enter a search term"}))
            try:
                self._send(200, json.dumps(agent1(q)))
            except Exception as e:
                self._send(500, json.dumps({"error": f"Agent 1 error: {type(e).__name__}: {e}"}))
        elif u.path == "/api/ping":
            self._send(200, json.dumps({"ok": True, "at": now()}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path != "/api/agent2":
            return self._send(404, json.dumps({"error": "not found"}))
        n = int(self.headers.get("Content-Length", 0))
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            pkg, req = body["package"], body.get("requirement", "")
        except Exception:
            return self._send(400, json.dumps({"error": "Send Agent 1's package first"}))
        try:
            self._send(200, json.dumps(agent2(pkg, req)))
        except Exception as e:
            self._send(500, json.dumps({"error": f"Agent 2 error: {type(e).__name__}: {e}"}))

def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    url = f"http://127.0.0.1:{PORT}"
    print(f"Project-0127 Agents 1+2 running at {url}  (Ctrl+C to stop)")
    if "--no-browser" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")

if __name__ == "__main__":
    main()
