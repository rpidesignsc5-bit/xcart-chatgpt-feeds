#!/usr/bin/env python3
"""Convert an X-Cart Google feed (Atom, g: namespace) into an OpenAI/ChatGPT product feed (JSONL).
usage: build_xcart_feed.py <google_feed_url_or_file> <out.jsonl> <seller_name> <site_url>"""
import sys, re, html, json, urllib.request
import xml.etree.ElementTree as ET
src, out, seller, site = sys.argv[1:5]
G = "{http://base.google.com/ns/1.0}"
if src.startswith("http"):
    tmp = out + ".src.xml"
    urllib.request.urlretrieve(src, tmp); src = tmp
def clean(t):
    t = html.unescape(html.unescape(t or ""))
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip()
AV = {"in stock": "in_stock", "in_stock": "in_stock", "out of stock": "out_of_stock", "out_of_stock": "out_of_stock",
      "preorder": "pre_order", "pre_order": "pre_order", "backorder": "backorder"}
BRAND_MAP = {"CA": "Corvette America"}
n = skipped = 0; seen = set()
with open(out, "w") as f:
    for ev, el in ET.iterparse(src, events=("end",)):
        if not el.tag.endswith("entry"): continue
        g = lambda k: (el.findtext(G + k) or "").strip()
        iid, link, title, price, img = g("id"), g("link"), clean(g("title")), g("price"), g("image_link")
        try: pval = float(price.split()[0])
        except: pval = 0
        if not (iid and link and title and img) or pval <= 0 or iid in seen:
            skipped += 1; el.clear(); continue
        seen.add(iid)
        row = {"item_id": iid, "title": title[:150], "description": (clean(g("description")) or title)[:4990],
               "url": link, "brand": BRAND_MAP.get(clean(g("brand")), clean(g("brand"))) or seller, "seller_name": seller, "seller_url": site,
               "image_url": img, "additional_image_urls": [e.text.strip() for e in el.findall(G + "additional_image_link") if e.text][:5],
               "availability": AV.get(g("availability").lower(), "in_stock"),
               "price": f"{pval:.2f} USD", "condition": g("condition") or "new",
               "target_countries": ["US"], "store_country": "US", "is_eligible_search": True}
        sp = g("sale_price")
        if sp:
            try:
                s = float(sp.split()[0])
                if 0 < s < pval: row["sale_price"] = f"{s:.2f} USD"
            except: pass
        for k, dst in (("mpn", "mpn"), ("gtin", "gtin"), ("product_type", "product_category"), ("color", "color"), ("size", "size")):
            v = clean(g(k))
            if v: row[dst] = v
        if g("item_group_id"): row.update(group_id="G" + g("item_group_id"), listing_has_variations=True)
        f.write(json.dumps(row, ensure_ascii=False) + "\n"); n += 1
        el.clear()
print(f"rows={n} skipped={skipped} out={out}")
