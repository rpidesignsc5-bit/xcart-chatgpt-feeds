"""Turn an X-Cart Google feed (XML) into the CSV that X Shopping Manager / Grok Bot reads.
Usage: python3 build_x_feed.py feed.xml out.csv"""
import csv, html, re, sys
import xml.etree.ElementTree as ET

G = '{http://base.google.com/ns/1.0}'
COLS = ['id', 'title', 'description', 'availability', 'condition', 'price', 'link', 'image_link',
        'brand', 'gtin', 'mpn', 'sale_price', 'product_type', 'additional_image_link']
MAX_BYTES = 95_000_000  # GitHub refuses files of 100 MB and up


def clean(s, n):
    s = re.sub(r'<[^>]+>', ' ', html.unescape(s or ''))
    s = re.sub(r'\s+', ' ', s).strip()
    return s if len(s) <= n else s[:n].rsplit(' ', 1)[0]


def rows(src):
    seen = set()
    for _, e in ET.iterparse(src):
        if not e.tag.endswith('}entry'):
            continue
        d, extra = {}, []
        for c in e:
            k, v = c.tag.replace(G, ''), (c.text or '').strip()
            if k == 'additional_image_link':
                extra.append(v)
            else:
                d.setdefault(k, v)
        e.clear()
        pid = d.get('id', '')
        if not (pid and len(pid) <= 100 and d.get('title') and d.get('link') and d.get('image_link')):
            continue
        try:
            price = float(d.get('price', '0').split()[0])
        except (ValueError, IndexError):
            continue
        if price <= 0 or pid in seen:
            continue
        seen.add(pid)
        sale = d.get('sale_price', '')
        if sale and float(sale.split()[0]) >= price:
            sale = ''
        title = clean(d['title'], 150)
        yield {'id': pid, 'title': title, 'description': clean(d.get('description'), 2000) or title,
               'availability': d.get('availability', 'in stock'), 'condition': d.get('condition', 'new'),
               'price': d['price'], 'link': d['link'], 'image_link': d['image_link'],
               'brand': clean(d.get('brand'), 100), 'gtin': d.get('gtin', ''),
               'mpn': (d.get('mpn') or pid)[:100], 'sale_price': sale,
               'product_type': d.get('product_type', ''), 'additional_image_link': ','.join(extra[:5])}


def main(src, out):
    n = 0
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        for r in rows(src):
            w.writerow(r)
            n += 1
        size = f.tell()
    print(f'x_rows={n} bytes={size}')
    if size > MAX_BYTES:
        sys.exit('X feed is too big for GitHub')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
