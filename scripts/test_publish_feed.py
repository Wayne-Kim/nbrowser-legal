import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit

if __package__:
    from . import publish_feed as feed
else:
    import publish_feed as feed


NEW_RSS = {
    'travel': 'https://www.theguardian.com/travel/rss',
    'food': 'https://smittenkitchen.com/feed/',
    'culture': 'https://www.yna.co.kr/rss/culture.xml',
    'books': 'https://lithub.com/feed/',
    'sports': 'https://www.yna.co.kr/rss/sports.xml',
    'nature': 'https://news.mongabay.com/feed/',
}


def article(topic, day):
    return {
        'topic': topic, 'title': 'Article', 'source': 'Publisher',
        'url': f'https://example.org/{topic}/{day}',
        'publishedAt': f'2026-01-{day:02d}T00:00:00Z',
    }


class PublishFeedTests(unittest.TestCase):
    def test_new_sources_only_allow_exact_host(self):
        self.assertEqual(feed.TOPICS, {'technology', 'science', 'games', *NEW_RSS})
        for topic, expected in NEW_RSS.items():
            with self.subTest(topic=topic):
                source, = [s for s in feed.SOURCES if s[0] == topic]
                _, _, rss, hosts = source
                self.assertEqual(rss, expected)
                host = urlsplit(expected).hostname
                self.assertEqual(hosts, {host})
                self.assertEqual(feed.clean_url(rss + '?utm_source=test#x', hosts), rss)
                for invalid in (f'http://{host}', f'https://sub.{host}',
                                f'https://{host}.example.org', f'https://user@{host}',
                                f'https://{host}:8443'):
                    self.assertIsNone(feed.clean_url(invalid, hosts))

    def test_newest_unique_links_across_topics(self):
        items = [article(topic, day) for day in range(1, 15) for topic in sorted(feed.TOPICS)]
        duplicate = dict(article('sports', 14), url=article('culture', 13)['url'])
        selected = feed.select_recent([*items, duplicate])
        self.assertEqual(Counter(i['topic'] for i in selected), dict.fromkeys(feed.TOPICS, 12))
        self.assertEqual(len({i['url'] for i in selected}), 108)
        self.assertIn(duplicate, selected)
        self.assertNotIn(article('culture', 13), selected)
        dates = [i['publishedAt'] for i in selected]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_mobile_limit_even_if_more_topics_are_added(self):
        topics = sorted(feed.TOPICS | {'extra1', 'extra2'})
        items = [article(topic, day) for day in range(1, 13) for topic in topics]
        with patch.object(feed, 'TOPICS', topics):
            self.assertEqual(len(feed.select_recent(items)), 120)

    def test_partial_and_total_failures_keep_previous_articles(self):
        with TemporaryDirectory() as directory, patch.object(feed, 'read_source') as read:
            path = Path(directory) / 'latest.json'
            previous = [article(topic, 1) for topic in sorted(feed.TOPICS)]
            path.write_text(json.dumps({'version': 1, 'items': previous}))
            fresh = article('food', 2)
            read.side_effect = lambda source, now: [fresh] if source[0] == 'food' else []
            with patch.object(feed, 'FEED_PATH', path):
                feed.main()
                saved = path.read_bytes()
                result = json.loads(saved)
                self.assertEqual(result['version'], 1)
                self.assertEqual(result['items'], [fresh, *previous])
                read.side_effect = None
                read.return_value = []
                with self.assertRaises(SystemExit):
                    feed.main()
                self.assertEqual(path.read_bytes(), saved)


if __name__ == '__main__':
    unittest.main()
