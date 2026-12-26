"""Check language, attribution and original article links in all Discover editions."""

import json
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

if __package__:
    from . import article_previews, publish_feed
else:
    import article_previews
    import publish_feed


ROOT = Path(__file__).resolve().parents[1]
FEEDS = ROOT / 'feeds/v1'


def read(path):
    return json.loads(path.read_bytes())


class PublishedPreviewTests(unittest.TestCase):
    def test_every_reading_links_to_the_selected_edition_and_script(self):
        credits = read(FEEDS / 'credits.json')
        illustrations = read(article_previews.ILLUSTRATIONS)
        self.assertEqual(len(set(illustrations.values())), len(illustrations))
        used = set()
        languages = set()
        for file in FEEDS.glob('latest*.json'):
            feed = read(file)
            language = feed['language']
            self.assertNotIn(language, languages)
            languages.add(language)
            self.assertEqual(file, publish_feed.feed_path(language))
            if language in publish_feed.CATALOGS:
                continue
            code = {'nb': 'no', 'fil': 'tl'}.get(language, language.split('-')[0])
            section = {'zh-Hans': 'zh-hans', 'zh-Hant': 'zh-hant', 'sr': 'sr-ec',
                       'sr-Latn': 'sr-el'}.get(language, 'wiki')
            with self.subTest(edition=language):
                self.assertEqual(feed['version'], 1)
                items = feed['items']
                self.assertLessEqual(len(items), publish_feed.FEED_LIMIT)
                self.assertEqual({i['topic'] for i in items}, publish_feed.TOPICS)
                self.assertEqual(len({i['url'] for i in items}), len(items))
                photos = set()
                reading_topics = set()
                samples = []
                for i in items:
                    if 'preview' in i:
                        name = i['preview']['file']
                        self.assertTrue(article_previews.valid_file(FEEDS / 'previews', name))
                        self.assertTrue(article_previews.remember_if_distinct(
                            samples, (FEEDS / 'previews' / name).read_bytes()))

                for item in items:
                    self.assertTrue(item['title'].strip() and item['source'].strip())
                    if item['publishedAt'] is not None:
                        self.assertIn(language, publish_feed.SUPPLEMENTS)
                        self.assertTrue(publish_feed.belongs_to(item, language))
                        if 'preview' in item:
                            self.assertIn(item['preview']['source'], {'og', 'article', 'generated'})
                            if item['preview']['source'] == 'generated':
                                self.assertEqual(illustrations.get(item['url']), item['preview']['file'])
                        continue
                    reading_topics.add(item['topic'])
                    url = urlsplit(item['url'])
                    self.assertEqual(url.scheme, 'https')
                    self.assertEqual(url.netloc, code + '.wikipedia.org')
                    self.assertTrue(url.path.startswith('/' + section + '/'))
                    if 'preview' not in item:
                        continue
                    preview = item['preview']
                    self.assertEqual(preview['source'], 'article')
                    self.assertNotIn(preview['file'], photos)
                    photos.add(preview['file'])
                self.assertEqual(reading_topics, publish_feed.TOPICS)
                used.update(photos)
        if 'sr-Latn' in languages:
            left = read(FEEDS / 'latest.sr.json')['items']
            right = read(FEEDS / 'latest.sr-Latn.json')['items']
            def links(items):
                return {(urlsplit(i['url']).path.split('/', 2)[-1], i.get('preview', {}).get('file'))
                        for i in items if i['publishedAt'] is None}
            self.assertEqual(links(left), links(right))
            for entry in right:
                self.assertNotRegex(entry['title'], '[А-Яа-яЂђЉљЊњЋћЈј]')
        self.assertTrue(used)
        self.assertEqual(used, credits.keys())
        labels = read(ROOT / 'discover/languages.json')
        self.assertTrue(labels.keys() <= languages)
        for language, words in labels.items():
            self.assertEqual(len({words[k].strip() for k in publish_feed.TOPICS}),
                             len(publish_feed.TOPICS), language)
            for key in publish_feed.TOPICS | {'name', 'language', 'all', 'support', 'privacy', 'aiArt'}:
                self.assertTrue(words[key].strip(), (language, key))
        for file, entry in credits.items():
            self.assertTrue(entry['source'].startswith('https://commons.wikimedia.org/wiki/File:'))
            if entry['licence'].startswith('CC BY'):
                self.assertTrue(entry['terms'].startswith('https://creativecommons.org/'))
                self.assertTrue(entry['author'])
            self.assertTrue(article_previews.valid_file(FEEDS / 'previews', file))
            with Image.open(FEEDS / 'previews' / file) as image:
                self.assertEqual(image.format, 'JPEG')
                self.assertLessEqual(max(image.size), 720)
                image.load()
