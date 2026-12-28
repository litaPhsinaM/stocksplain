"""Insider trades (SEC Form 4) at the ~300 largest US companies: who bought or sold their own company's stock.

Official, public, no AI. Each item links to the filing, so every number has a receipt. Open-market buys (code P) and
sales (code S) only; option exercises, gifts and tax withholding are skipped. Sales flag whether they were made under
a pre-set 10b5-1 trading plan (most big insider sales are, which is itself a teaching point).

  .venv/bin/python -m digest.insiders [days]     → data/insiders/<today>.json + a short list on screen

SEC fair-access rules: identify the app with a contact address, stay under 10 requests a second.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "insiders"
REF = ROOT / "data" / "ref"
UA = "Stocksplain stocksplain.app@gmail.com"
TOP_N = 300
MIN_SALE, MIN_BUY = 1_000_000, 100_000
_last = [0.0]


def _get(url: str) -> bytes:
    wait = 0.13 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def companies(n: int = TOP_N) -> list[dict]:
    """SEC's ticker list (roughly largest first), cached for a week. Skips share-class duplicates."""
    REF.mkdir(parents=True, exist_ok=True)
    p = REF / "sec_company_tickers.json"
    if not p.exists() or time.time() - p.stat().st_mtime > 7 * 86400:
        p.write_bytes(_get("https://www.sec.gov/files/company_tickers.json"))
    seen, out = set(), []
    for c in json.loads(p.read_text()).values():
        if c["cik_str"] in seen:
            continue
        seen.add(c["cik_str"])
        out.append({"cik": c["cik_str"], "ticker": c["ticker"], "name": c["title"]})
        if len(out) >= n:
            break
    return out


def _t(el, path: str) -> str:
    x = el.find(path)
    return (x.text or "").strip() if x is not None and x.text else ""


def parse_form4(xml: bytes) -> dict | None:
    root = ET.fromstring(xml)
    owner = root.find("reportingOwner")
    rel = owner.find("reportingOwnerRelationship") if owner is not None else None
    title = _t(rel, "officerTitle") if rel is not None else ""
    if not title and rel is not None:
        title = "Director" if _t(rel, "isDirector") in ("1", "true") else (
            "10% owner" if _t(rel, "isTenPercentOwner") in ("1", "true") else "Insider")
    plan = _t(root, "aff10b5One") in ("1", "true")
    tx = {"P": [0, 0.0], "S": [0, 0.0]}
    dates, after = [], None
    for t in root.iter("nonDerivativeTransaction"):
        code = _t(t, "transactionCoding/transactionCode")
        if code not in tx:
            continue
        try:
            sh = float(_t(t, "transactionAmounts/transactionShares/value") or 0)
            px = float(_t(t, "transactionAmounts/transactionPricePerShare/value") or 0)
        except ValueError:
            continue
        tx[code][0] += sh
        tx[code][1] += sh * px
        dates.append(_t(t, "transactionDate/value"))
        try:
            after = float(_t(t, "postTransactionAmounts/sharesOwnedFollowingTransaction/value") or 0)
        except ValueError:
            pass
        if re.search(r"10b5-1", ET.tostring(t, encoding="unicode"), re.I):
            plan = True
    if not dates:
        return None
    return {"insider": _t(root, "reportingOwner/reportingOwnerId/rptOwnerName"), "title": title,
            "issuer": _t(root, "issuer/issuerName"), "ticker": _t(root, "issuer/issuerTradingSymbol"),
            "bought_shares": tx["P"][0], "bought_value": round(tx["P"][1]),
            "sold_shares": tx["S"][0], "sold_value": round(tx["S"][1]),
            "first_date": min(dates), "last_date": max(dates), "shares_after": after,
            "planned_10b5_1": plan}


def collect(days: int = 3, n: int = TOP_N) -> list[dict]:
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    out = []
    for c in companies(n):
        try:
            sub = json.loads(_get(f"https://data.sec.gov/submissions/CIK{c['cik']:010d}.json"))
        except Exception as e:
            print(f"  ! {c['ticker']}: {e}")
            continue
        r = sub.get("filings", {}).get("recent", {})
        for form, fdate, acc, doc in zip(r.get("form", []), r.get("filingDate", []), r.get("accessionNumber", []),
                                         r.get("primaryDocument", [])):
            if fdate < since:
                break
            if form != "4":
                continue
            raw = doc.split("/", 1)[1] if doc.startswith("xsl") else doc
            base = f"https://www.sec.gov/Archives/edgar/data/{c['cik']}/{acc.replace('-', '')}"
            try:
                f = parse_form4(_get(f"{base}/{raw}"))
            except Exception as e:
                print(f"  ! {c['ticker']} {acc}: {e}")
                continue
            if not f or (f["sold_value"] < MIN_SALE and f["bought_value"] < MIN_BUY):
                continue
            f.update({"filed": fdate, "url": f"{base}/{acc}-index.htm"})
            out.append(f)
    return merge(out)


def merge(items: list[dict]) -> list[dict]:
    """One row per (ticker, insider): several filings in a week become one total. Rows without a ticker are dropped."""
    rows = {}
    for f in items:
        if f["ticker"].upper() in ("", "N/A", "NONE"):
            continue
        k = (f["ticker"].upper(), f["insider"])
        if k not in rows:
            rows[k] = {**f, "urls": [f["url"]]}
            continue
        r = rows[k]
        for x in ("bought_shares", "bought_value", "sold_shares", "sold_value"):
            r[x] += f[x]
        r["first_date"], r["last_date"] = min(r["first_date"], f["first_date"]), max(r["last_date"], f["last_date"])
        r["planned_10b5_1"] = r["planned_10b5_1"] and f["planned_10b5_1"]
        r["urls"].append(f["url"])
    out = list(rows.values())
    out.sort(key=lambda x: -(x["bought_value"] * 10 + x["sold_value"]))   # buys are rarer: rank them up
    return out


def main():
    days = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    t0 = time.time()
    items = collect(days)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{dt.date.today().isoformat()}.json").write_text(json.dumps(items, indent=1))
    print(f"{len(items)} notable insider trades in the last {days} days ({time.time() - t0:.0f}s)")
    for x in items[:15]:
        what = (f"BOUGHT ${x['bought_value']:,.0f}" if x["bought_value"] >= MIN_BUY else f"sold ${x['sold_value']:,.0f}")
        print(f"  {x['ticker']:6} {x['insider'][:28]:28} {x['title'][:22]:22} {what}"
              f"{' (10b5-1 plan)' if x['planned_10b5_1'] else ''}  {x['last_date']}")


if __name__ == "__main__":
    main()
