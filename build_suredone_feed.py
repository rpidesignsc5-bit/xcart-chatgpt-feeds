#!/usr/bin/env python3
"""Build an OpenAI (ChatGPT) product feed from a SureDone account.

Reads credentials from the SUREDONE_USER and SUREDONE_TOKEN environment
variables, pages through GET /v1/editor/items and writes one JSON line per
item. Also writes fields.txt (field names and how often each is filled, no
values) so the mapping can be checked.

Usage: build_suredone_feed.py out.jsonl "Seller Name" https://www.site.com
"""
import json, os, re, sys, time, html, collections, urllib.request, urllib.error, urllib.parse

QUERY = os.environ.get("SUREDONE_QUERY", "stock:>0 googleskip:-=alwaysSkip status:=publish")
API = "https://api.suredone.com/v1/search/items/" + urllib.parse.quote(QUERY, safe=":=<>")
out_path, seller, site = sys.argv[1], sys.argv[2], sys.argv[3].rstrip("/")
headers = {
    "X-Auth-User": os.environ["SUREDONE_USER"],
    "X-Auth-Token": os.environ["SUREDONE_TOKEN"],
    "Accept": "application/json",
    "User-Agent": "chatgpt-feed-builder",
}


def get(page):
    for attempt in range(6):
        req = urllib.request.Request(f"{API}?page={page}", headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(int(e.headers.get("Retry-After") or 20))
                continue
            raise
        except Exception:
            time.sleep(15)
    raise SystemExit(f"page {page} failed")


def clean(t, n=None):
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    t = re.sub(r"\s+", " ", t).strip()
    return t[:n] if n else t


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")


def first(item, *keys):
    for k in keys:
        v = item.get(k)
        if v not in (None, "", "0", 0):
            return str(v)
    return ""


fill = collections.Counter()
rows = skipped = 0
seen = set()
page, total = 1, None
count = 0
why = collections.Counter()
with open(out_path, "w") as out:
    while True:
        data = get(page)
        total = data.get("all", total)
        items = [v for k, v in data.items() if k.isdigit() and isinstance(v, dict)]
        if not items or page > 1100:
            break
        count += len(items)
        if page == 1:
            print(f"query={QUERY} total={total} per_page={len(items)}", flush=True)
            keys = collections.Counter(k for it in items for k, v in it.items() if v not in (None, "", "0", 0, [], {}))
            print("fields: " + ", ".join(k for k in sorted(keys) if not re.match(r"(ebay|shopify|amzn|walmart|bigcommerce)", k)), flush=True)
            flag = re.compile(r"status|state|store|site|web|google|channel|enabled|active|visib|bigcommerce|shopify|walmart|ebay(id|skip)|amzn|skip", re.I)
            for k in sorted(keys):
                if flag.search(k):
                    vals = list(dict.fromkeys(str(it.get(k))[:40] for it in items if it.get(k) not in (None, "")))[:4]
                    print(f"  {k} ({keys[k]}/{len(items)}): {vals}", flush=True)
        for it in items:
            for k, v in it.items():
                if v not in (None, "", "0", 0, [], {}):
                    fill[k] += 1
            sku = first(it, "sku", "guid")
            title = clean(it.get("title"), 150)
            try:
                price = float(first(it, "price") or 0)
            except ValueError:
                price = 0
            if not sku or not title or price <= 0 or sku in seen:
                why["nosku" if not sku else "notitle" if not title else "noprice" if price <= 0 else "dup"] += 1
                skipped += 1
                continue
            seen.add(sku)
            path = first(it, "uri", "url", "link", "slug")
            if path.startswith("http"):
                url = path
            else:
                url = f"{site}/{(path or slug(it.get('guid') or sku)).lstrip('/')}"
            imgs = [it[k] for k in sorted(it, key=lambda x: (len(x), x))
                    if re.fullmatch(r"media\d+", k) and str(it[k]).startswith("http")]
            try:
                stock = int(float(first(it, "stock") or 0))
            except ValueError:
                stock = 0
            row = {
                "item_id": sku,
                "title": title,
                "description": clean(it.get("longdescription") or it.get("description"), 5000) or title,
                "url": url,
                "brand": clean(first(it, "brand", "manufacturer")) or seller,
                "seller_name": seller,
                "seller_url": site,
                "image_url": imgs[0] if imgs else "",
                "additional_image_urls": imgs[1:10],
                "availability": "in_stock" if stock > 0 else "out_of_stock",
                "price": f"{price:.2f} USD",
                "condition": "new",
                "target_countries": ["US"],
                "store_country": "US",
                "is_eligible_search": True,
            }
            mpn = first(it, "mpn", "partnumber", "manufacturerpartnumber")
            if mpn:
                row["mpn"] = mpn
            gtin = first(it, "upc", "gtin", "ean")
            if gtin:
                row["gtin"] = gtin
            if not row["image_url"]:
                why["noimage"] += 1
                skipped += 1
                continue
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows += 1
        if page % 50 == 0:
            print(f"page {page} items {count}/{total} rows {rows} skips {dict(why)}", flush=True)
        if total and count >= int(total):
            break
        page += 1

with open("fields.txt", "w") as f:
    f.write(f"total={total} pages={page - 1}\n")
    for k, n in fill.most_common():
        f.write(f"{k}\t{n}\n")
print(f"rows={rows} skipped={skipped} total={total} out={out_path}")
