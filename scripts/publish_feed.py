"""Build the public NBrowser link feed from publisher RSS feeds."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from http.client import HTTPException
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

FEED_PATH = Path(__file__).resolve().parents[1] / 'feeds/v1/latest.json'
FEED_LIMIT = 120
TOPIC_LIMIT = 12
MAX_RSS_BYTES = 2 * 1024 * 1024
KOREA = timezone(timedelta(hours=9))
SOURCES = (
    ('technology', '삼성전자 뉴스룸', 'https://news.samsung.com/kr/feed',
     {'news.samsung.com'}),
    ('technology', 'GitHub Changelog', 'https://github.blog/changelog/feed/',
     {'github.blog', 'blog.github.com'}),
    ('science', 'NASA', 'https://www.nasa.gov/news-release/feed/',
     {'www.nasa.gov', 'science.nasa.gov'}),
    ('science', 'ESA', 'https://www.esa.int/rssfeed/Our_Activities/Space_Science',
     {'www.esa.int'}),
    ('science', 'Ars Technica', 'https://arstechnica.com/science/feed/',
     {'arstechnica.com'}),
    ('games', 'PlayStation.Blog 한국어', 'https://blog.ko.playstation.com/feed/',
     {'blog.ko.playstation.com'}),
    ('games', 'PlayStation.Blog', 'https://blog.playstation.com/feed/',
     {'blog.playstation.com'}),
    ('games', 'Xbox Wire', 'https://news.xbox.com/en-us/feed/',
     {'news.xbox.com'}),
    ('travel', 'The Guardian (영문)', 'https://www.theguardian.com/travel/rss',
     {'www.theguardian.com'}),
    ('food', 'Smitten Kitchen (영문)', 'https://smittenkitchen.com/feed/',
     {'smittenkitchen.com'}),
    ('culture', '연합뉴스', 'https://www.yna.co.kr/rss/culture.xml',
     {'www.yna.co.kr'}),
    ('books', 'Literary Hub (영문)', 'https://lithub.com/feed/',
     {'lithub.com'}),
    ('sports', '연합뉴스', 'https://www.yna.co.kr/rss/sports.xml',
     {'www.yna.co.kr'}),
    ('nature', 'Mongabay (영문)', 'https://news.mongabay.com/feed/',
     {'news.mongabay.com'}),
)
TOPICS = set(source[0] for source in SOURCES)


def timestamp(date):
    return date.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def clean_url(value, hosts):
    try:
        url = urlsplit(value.strip())
        if (url.scheme != 'https' or url.hostname not in hosts or url.username
                or url.password or url.port not in (None, 443)):
            return None
        query = urlencode([
            (key, value) for key, value in parse_qsl(url.query, keep_blank_values=True)
            if not key.lower().startswith('utm_') and key.lower() not in {'fbclid', 'gclid'}
        ])
        result = urlunsplit(('https', url.hostname, url.path or '/', query, ''))
        return result if len(result) <= 2048 and not any(char.isspace() for char in result) else None
    except ValueError:
        return None


def read_source(source, now):
    topic, name, rss_url, hosts = source
    request = Request(rss_url, headers={'User-Agent': 'NBrowser-Discover/1.0'})
    try:
        with urlopen(request, timeout=15) as response:
            data = response.read(MAX_RSS_BYTES + 1)
        if len(data) > MAX_RSS_BYTES:
            raise ValueError('feed exceeds size limit')
        root = ElementTree.fromstring(data)
        items = []
        for entry in root.findall('./channel/item'):
            title = ' '.join(unescape(entry.findtext('title', '')).split())[:150]
            url = clean_url(entry.findtext('link', ''), hosts)
            if not title or not url:
                continue
            try:
                date = parsedate_to_datetime(entry.findtext('pubDate', ''))
            except (ValueError, OverflowError):
                continue
            if date.tzinfo is None or date > now + timedelta(minutes=5):
                continue
            items.append({
                'topic': topic, 'title': title, 'source': name, 'url': url,
                'publishedAt': timestamp(date),
            })
        if not items:
            raise ValueError('no valid entries')
    except (OSError, HTTPException, ValueError, ElementTree.ParseError) as error:
        print(f'{name}: {error}', file=sys.stderr)
        return []
    print(f'{name}: {len(items)} entries')
    return items


def select_recent(items):
    seen = set()
    counts = dict.fromkeys(TOPICS, 0)
    selected = []
    for item in sorted(items, key=lambda item: item['publishedAt'], reverse=True):
        topic, url = item['topic'], item['url']
        if url not in seen and counts[topic] < TOPIC_LIMIT:
            seen.add(url)
            counts[topic] += 1
            selected.append(item)
            if len(selected) == FEED_LIMIT:
                break
    return selected


def main():
    previous = json.loads(FEED_PATH.read_text(encoding='utf-8')) if FEED_PATH.exists() else None
    now = datetime.now(timezone.utc)
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        batches = list(pool.map(lambda source: read_source(source, now), SOURCES))
    if not any(batches):
        raise SystemExit('Every source failed. The last published feed is still available.')

    items = [item for batch in batches for item in batch]
    if previous:
        items.extend(previous['items'])
    items = select_recent(items)
    if not previous and {item['topic'] for item in items} != TOPICS:
        raise SystemExit('The first publication must contain each topic.')
    checked_at = timestamp(now)
    content_changed = not previous or items != previous['items']
    if not content_changed:
        last_check = previous.get('checkedAt')
        today = now.astimezone(KOREA).date()
        if last_check and datetime.fromisoformat(last_check).astimezone(KOREA).date() == today:
            print('The public feed is up to date.')
            return
    feed = {
        'version': 1,
        'updatedAt': checked_at if content_changed else previous['updatedAt'],
        'checkedAt': checked_at,
        'items': items,
    }
    FEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = FEED_PATH.with_suffix('.tmp')
    temporary.write_text(json.dumps(feed, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(FEED_PATH)
    print(f'Ready to publish {len(items)} links.' if content_changed else 'Recorded the daily source check.')


if __name__ == '__main__':
    main()
