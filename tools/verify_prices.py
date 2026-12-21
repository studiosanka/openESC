"""Recompute the handover BOM prices from live LCSC data (stdlib only).

Reads hardware/bom/OpenESC_B_draft_BOM_LCSC.csv, fetches price ladder / stock / MOQ for every LCSC part from
https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=Cxxxx and recomputes the order cost for 1, 5 and 20 boards,
30 A and 50 A builds. Prints a comparison against the figures written in the CSV.
"""
import csv, json, math, re, sys, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "hardware" / "bom" / "OpenESC_B_draft_BOM_LCSC.csv"


def detail(c):
    r = urllib.request.urlopen(urllib.request.Request("https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=" + c,
                                                      headers={"User-Agent": "Mozilla/5.0"}), timeout=30)
    return json.loads(r.read())["result"]


def unit(ladder, qty):
    p = None
    for l in sorted(ladder, key=lambda x: x["ladder"]):
        if qty >= l["ladder"]:
            p = float(l["usdPrice"])
    return p if p is not None else float(sorted(ladder, key=lambda x: x["ladder"])[0]["usdPrice"])


def main():
    rows = list(csv.reader(open(CSV, newline="", encoding="utf-8-sig")))
    hdr = rows[0]
    ix = {h: i for i, h in enumerate(hdr)}
    parts = {}
    for r in rows[1:]:
        c = r[0].strip() if r else ""
        if not re.fullmatch(r"C\d+", c):
            continue
        p = parts.setdefault(c, {"n30": 0, "n50": 0, "moq": 1, "claim_unit": None, "claim_stock": None, "claim_q30": 0, "claim_q50": 0, "name": r[ix["Comment"]][:40]})
        f30, f50 = r[ix["Fit at 30 A (per board)"]], r[ix["Fit at 50 A (per board)"]]
        p["n30"] += int(f30) if f30.isdigit() else 0
        p["n50"] += int(f50) if f50.isdigit() else 0
        p["moq"] = int(r[ix["MOQ multiple"]] or 1)
        if r[ix["Quantity (5 boards, 30 A)"]]:
            p["claim_q30"] = int(r[ix["Quantity (5 boards, 30 A)"]])
            p["claim_q50"] = int(r[ix["Quantity (5 boards, 50 A)"]])
            p["claim_unit"] = float(r[ix["Unit price USD (at order qty, 5 boards, 50 A)"]])
            p["claim_stock"] = int(r[ix["LCSC stock (2026-12-21)"]] or 0)
    tot = {(b, n): 0.0 for b in (30, 50) for n in (1, 5, 20)}
    print("%-10s %-30s %6s %6s | %8s %8s | %7s %7s | %s" % ("LCSC", "part", "q30/5", "q50/5", "claimU", "liveU50", "claimSt", "liveSt", "flags"))
    for c, p in parts.items():
        d = detail(c)
        lad = d["productPriceList"]
        live_moq = d.get("minBuyNumber") or 1
        flags = []
        for b in (30, 50):
            per = p["n%d" % b]
            for n in (1, 5, 20):
                q = per * n
                m = max(p["moq"], 1)
                q = math.ceil(q / m) * m
                q = max(q, live_moq)
                tot[(b, n)] += q * unit(lad, q)
        q50 = max(math.ceil(p["n50"] * 5 / p["moq"]) * p["moq"], live_moq)
        q30 = max(math.ceil(p["n30"] * 5 / p["moq"]) * p["moq"], live_moq)
        lu50 = unit(lad, q50)
        if p["claim_q30"] and p["claim_q30"] != q30:
            flags.append("qty30 %d!=%d" % (p["claim_q30"], q30))
        if p["claim_q50"] and p["claim_q50"] != q50:
            flags.append("qty50 %d!=%d" % (p["claim_q50"], q50))
        if p["claim_unit"] is not None and abs(p["claim_unit"] - lu50) > 0.00006:
            flags.append("unit price differs")
        if p["claim_stock"] is not None and p["claim_stock"] != d.get("stockNumber"):
            flags.append("stock differs")
        if live_moq != 1 and live_moq != p["moq"]:
            flags.append("live min buy %s" % live_moq)
        print("%-10s %-30s %6d %6d | %8s %8.4f | %7s %7s | %s" % (c, p["name"][:30], q30, q50, p["claim_unit"], lu50, p["claim_stock"], d.get("stockNumber"), "; ".join(flags)))
    print()
    for b in (30, 50):
        print("%d A:" % b, "  ".join("%d board%s: US$%.2f (US$%.2f each)" % (n, "s" if n > 1 else "", tot[(b, n)], tot[(b, n)] / n) for n in (1, 5, 20)))


if __name__ == "__main__":
    main()
