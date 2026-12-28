#!/usr/bin/env python3
"""Check the JSON-LD of every URL in the public sitemap: one valid block each, all naming one owner."""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'https://dohyeon.kr').rstrip('/')
SITE = 'https://dohyeon.kr'
OWNER = SITE + '/about/#person'
BLOCK = re.compile(r'<script type="application/ld\+json">(.*?)</script>', re.S)


def read(url):
    request = Request(url.replace(SITE, BASE, 1), headers={
        'User-Agent': 'DLOG-deploy-verification', 'X-Forwarded-Proto': 'https'})
    with urlopen(request, timeout=20) as response:
        return response.read().decode('utf-8')


def expected_type(url, kind):
    if url == SITE + '/':
        return 'WebSite'
    if url == SITE + '/about/':
        return 'ProfilePage'
    if kind == 'posts':
        return 'Article'
    return 'WebPage' if kind == 'pages' and not url.endswith('/posts/') else 'CollectionPage'


def check(item):
    url, kind = item
    try:
        blocks = BLOCK.findall(read(url))
        if len(blocks) != 1:
            return f'{url}: {len(blocks)} JSON-LD blocks'
        data = json.loads(blocks[0])
        node = data['@graph'][0] if '@graph' in data else data
        if node['@type'] != expected_type(url, kind):
            return f'{url}: unexpected type {node["@type"]}'
        if '"Organization"' in blocks[0] or OWNER not in blocks[0]:
            return f'{url}: does not name the owner as the only publisher'
        if kind == 'posts' and not all(node.get(k) for k in ('headline', 'image', 'datePublished', 'dateModified', 'author')):
            return f'{url}: Article fields are missing'
        if '&amp;' in str(node.get('image')):
            return f'{url}: the image address is HTML-escaped'
    except Exception as error:
        return f'{url}: {error}'
    return None


if __name__ == '__main__':
    items = [(url, kind) for kind in ('pages', 'posts', 'tags', 'authors')
             for url in re.findall(r'<loc>(https://dohyeon\.kr/[^<]*)</loc>', read(f'{SITE}/sitemap-{kind}.xml'))
             if '/content/' not in url]
    with ThreadPoolExecutor(6) as pool:
        problems = [p for p in pool.map(check, items) if p]
    print('\n'.join(problems) or f'{len(items)} pages have valid JSON-LD')
    sys.exit(bool(problems) or not items)
