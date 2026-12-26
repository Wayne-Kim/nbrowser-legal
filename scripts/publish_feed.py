"""Publish separate Discover editions and per-article images."""

import argparse
import json
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from http.client import HTTPException
from itertools import zip_longest
from pathlib import Path
from urllib.parse import urlsplit

from bs4 import BeautifulSoup, ParserRejectedMarkup

if __package__:
    from . import article_previews as previews
    from .sources import (CATALOGS, KOREA, PUBLISHERS, SUPPLEMENTS, clean_url, declared_language,
                          matches_language, read_source, timestamp)
else:
    import article_previews as previews
    from sources import (CATALOGS, KOREA, PUBLISHERS, SUPPLEMENTS, clean_url, declared_language,
                         matches_language, read_source, timestamp)

FEED_PATH = Path(__file__).resolve().parents[1] / 'feeds/v1/latest.json'
FEED_LIMIT = 120
TOPIC_LIMIT = 12
TOPICS = {source[0] for source in CATALOGS['ko']}


def feed_path(language):
    # Keep the original public path Korean even on phones predating language support.
    return FEED_PATH if language == 'ko' else FEED_PATH.with_name(f'latest.{language}.json')


def select_recent(items, limit=TOPIC_LIMIT):
    # Give slow, specialist publications room alongside faster news wires.
    by_topic = defaultdict(lambda: defaultdict(list))
    unique = {}
    for item in sorted(items, key=lambda i: i['publishedAt'], reverse=True):
        if item['url'] in unique:
            continue
        unique[item['url']] = item
        by_topic[item['topic']][item['source']].append(item)
    selected = set()
    for publications in by_topic.values():
        count = 0
        titles = set()
        for row in zip_longest(*publications.values()):
            for item in row:
                if not item or count == limit:
                    continue
                key = re.sub(r'\W+', '', item['title']).casefold()
                if key in titles:
                    continue
                titles.add(key)
                selected.add(item['url'])
                count += 1
            if count == limit:
                break
    return [item for url, item in unique.items() if url in selected][:FEED_LIMIT]


def belongs_to(item, language):
    parts = urlsplit(item['url'])
    edition = {
        'news.samsung.com': '/kr/', 'www.greenpeace.org': '/korea/',
        'www.kasi.re.kr': '/kor/', 'news.xbox.com': '/en-us/',
        'www.france24.com': f'/{language}/',
    }.get(parts.hostname)
    if edition and not parts.path.startswith(edition):
        return False
    return matches_language(item['title'], language) and any(
        item['topic'] == topic and item['source'] == name and clean_url(item['url'], hosts) == item['url']
        for topic, name, _, hosts in PUBLISHERS[language]
    )


def confirmed_page(item, language):
    """Require a matching original edition before listing a new story."""
    try:
        html = previews.download(item['url'], previews.MAX_HTML, 'text/html')
        page = BeautifulSoup(html, 'html.parser')
        declared = declared_language((page.html or {}).get('lang', ''))
        if declared != language:
            return None
        title = page.select_one('meta[property="og:title"][content]')
        title = title['content'] if title else page.title.get_text() if page.title else ''
        if matches_language(title, language) and not re.search(
                r'페이지를 찾을 수 없|삭제된 게시|page not found|^404\b', title, flags=re.I):
            return html
    except (OSError, HTTPException, ValueError, ParserRejectedMarkup, RecursionError):
        pass
    return None


def verified_selection(fresh, previous, language, limit=TOPIC_LIMIT):
    # Only fetch selected new pages. Reuse them for the image pass and avoid
    # dropping confirmed stories during a temporary outage at a publisher.
    known = {item['url'] for item in previous}
    pages = {}
    pool = fresh + previous
    with ThreadPoolExecutor(max_workers=5) as workers:
        for _ in range(3):
            selected = select_recent(pool, limit)
            pending = [item for item in selected if item['url'] not in known and item['url'] not in pages]
            if not pending:
                break
            results = workers.map(lambda item: confirmed_page(item, language), pending)
            for item, html in zip(pending, results):
                pages[item['url']] = html
            pool = [item for item in pool if pages.get(item['url'], True)]
    return select_recent([item for item in pool if item['url'] in known or pages.get(item['url'])], limit), pages


def main(previews_only=False, illustration=None, language='ko'):
    path = feed_path(language)
    previous = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
    now = datetime.now(timezone.utc)
    # Mixed v1 snapshots are never a source of stories in a localized edition.
    if previous and previous.get('language') != language:
        previous = None
    old_items = previous['items'] if previous else []
    # The regional feeds combine news with deliberately undated, attributed
    # reading selections. Never re-scrape or overwrite those thumbnails.
    regional = language in SUPPLEMENTS
    readings = [i for i in old_items if i.get('publishedAt') is None] if regional else []
    if regional and {i['topic'] for i in readings} != TOPICS:
        raise SystemExit(f'Missing reading selections for {language}.')
    news = [i for i in old_items if i.get('publishedAt')] if regional else old_items
    folder = path.parent / 'previews'
    if illustration:
        previews.register_illustration(news, folder, *illustration)
        previews_only = True
    pages = {}
    if previews_only:
        if not previous:
            raise SystemExit('No published feed to enrich.')
        items = [dict(item) for item in news]
    else:
        with ThreadPoolExecutor(max_workers=6) as pool:
            batches = list(pool.map(lambda source: read_source(source, now), PUBLISHERS[language]))
        fresh = [item for batch in batches for item in batch if belongs_to(item, language)]
        if not fresh and regional:
            print(f'No current {language} reporting. Kept the previous edition.')
            return
        if not fresh:
            raise SystemExit(f'All {language} sources failed. Kept the last edition.')
        previous_items = [dict(i) for i in news if belongs_to(i, language)]
        items, pages = verified_selection(fresh, previous_items, language, 3 if regional else TOPIC_LIMIT)
    if not previews_only and {item['topic'] for item in items + readings} != TOPICS:
        raise SystemExit(f'The {language} edition must contain each topic.')
    hosts = set.union(*(source[3] for source in PUBLISHERS[language]))
    previews.add_previews(items, news, folder, hosts, pages)
    items.extend(readings)
    checked_at = timestamp(now)
    content_changed = not previous or items != previous['items']
    if not content_changed:
        last_check = previous.get('checkedAt')
        today = now.astimezone(KOREA).date()
        if previews_only or last_check and datetime.fromisoformat(last_check).astimezone(KOREA).date() == today:
            print(f'The {language} edition is up to date.')
            return
    feed = {
        'version': 1,
        'language': language,
        'updatedAt': checked_at if content_changed else previous['updatedAt'],
        'checkedAt': previous.get('checkedAt', checked_at) if previews_only else checked_at,
        'items': items,
    }
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)
    # A file can also be used by a different language edition.
    shared = [item for other in path.parent.glob('latest*.json') if other != path
              for item in json.loads(other.read_text(encoding='utf-8'))['items']]
    previews.retire_photos(old_items, items + shared, folder)
    print(f'Published {len(items)} {language} links.' if content_changed else 'Recorded the daily source check.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', choices=sorted(PUBLISHERS), help='Refresh one edition')
    parser.add_argument('--previews-only', action='store_true', help='Keep the current articles and RSS check time')
    parser.add_argument('--illustration', nargs=2, metavar=('ARTICLE_URL', 'IMAGE'),
                        help='Register reviewed art for one current article and refresh previews only')
    args = parser.parse_args()
    if args.illustration and not args.language:
        parser.error('Choose --language when registering an illustration.')
    for lang in [args.language] if args.language else PUBLISHERS:
        main(args.previews_only, args.illustration, lang)
