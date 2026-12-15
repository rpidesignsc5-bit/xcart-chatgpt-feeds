#!/usr/bin/env python3
"""Build an OpenAI/ChatGPT product feed (JSONL) from a BigCommerce Stencil storefront.
Reads the product sitemap, then each product page's meta/microdata tags.
usage: build_bigcommerce_feed.py <site_url> <out.jsonl> <seller_name> [brand] [link_site]
link_site: host to use in feed links, e.g. https://www.example.com when the ChatGPT profile is on www"""
import sys, re, html, json, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

site, out, seller = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
brand = sys.argv[4] if len(sys.argv) > 4 and sys.argv[4] else seller
link_site = (sys.argv[5] if len(sys.argv) > 5 else site).rstrip("/")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"

def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            if i == tries - 1: raise
            time.sleep(5 * (i + 1))

def clean(t):
    t = html.unescape(t or "")
    t = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", " ", t)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip()

def meta(h, attr, key):
    m = re.search(r'<meta[^>]*%s="%s"[^>]*content=["\']([^"\']*)["\']' % (attr, re.escape(key)), h)
    return html.unescape(m.group(1)).strip() if m else ""

urls = []
for page in range(1, 50):
    sm = get(f"{site}/xmlsitemap.php?type=products&page={page}")
    locs = [html.unescape(u) for u in re.findall(r"<loc>([^<]+)</loc>", sm)]
    if not locs: break
    urls += locs
    if len(locs) < 1000: break

def build(url):
    try: h = get(url)
    except Exception: return None
    title = meta(h, "property", "og:title")
    sku = meta(h, "itemprop", "sku")
    try: price = float(meta(h, "itemprop", "price") or meta(h, "property", "product:price:amount"))
    except ValueError: return None
    try: std = float(meta(h, "property", "og:price:standard_amount") or 0)
    except ValueError: std = 0
    imgs = []
    for u in re.findall(r'(https://cdn11\.bigcommerce\.com/[^"\'\s]*/images/stencil/1280x1280/products/[^"\'\s?]+)', h):
        if u not in imgs: imgs.append(u)
    img = meta(h, "itemprop", "image").split("?")[0] or (imgs[0] if imgs else "")
    imgs = [u for u in imgs if u != img]
    m = re.search(r'(?is)id="tab-description"[^>]*>(.*?)(?:<div[^>]*id="tab-[a-z-]+"|</article>)', h)
    desc = clean(m.group(1)) if m else ""
    desc = re.sub(r"^\W*\d*\W*Reviews?\W+", "", desc, flags=re.I)
    desc = re.sub(r"^\W*Description\W+", "", desc, flags=re.I)
    desc = re.sub(r"(\W*\d*\W*Reviews?)?\W*View All\W+Close.*$", "", desc, flags=re.I|re.S).strip()
    t2 = re.sub(r"\s+", " ", title)
    if desc.lower().startswith(t2.lower() + " "):
        desc = desc[len(t2):].strip()
    if not desc or len(desc) < 20:
        desc = meta(h, "name", "description")
    if not (title and img and price > 0): return None
    avail = meta(h, "property", "og:availability").lower()
    row = {"item_id": sku or url.rstrip("/").rsplit("/", 1)[-1], "title": title[:150],
           "description": (desc or title)[:4990], "url": link_site + url[len(site):] if url.startswith(site) else url, "brand": brand,
           "seller_name": seller, "seller_url": link_site, "image_url": img,
           "additional_image_urls": imgs[:5],
           "availability": "out_of_stock" if avail in ("oos", "outofstock", "out of stock") else "in_stock",
           "condition": "new", "target_countries": ["US"], "store_country": "US", "is_eligible_search": True}
    if std > price:
        row["price"] = f"{std:.2f} USD"; row["sale_price"] = f"{price:.2f} USD"
    else:
        row["price"] = f"{price:.2f} USD"
    crumbs = [clean(c) for c in re.findall(r'itemprop="name">(.*?)</span>', h)]
    crumbs = [c for c in crumbs if c and c.lower() != "home" and c != title]
    if crumbs: row["product_category"] = " > ".join(crumbs[:4])
    return row

with ThreadPoolExecutor(4) as ex:
    rows = list(ex.map(build, urls))
n = 0; seen = set()
with open(out, "w") as f:
    for r in rows:
        if not r or r["item_id"] in seen: continue
        seen.add(r["item_id"]); f.write(json.dumps(r, ensure_ascii=False) + "\n"); n += 1
print(f"rows={n} skipped={len(urls) - n} urls={len(urls)} out={out}")
