import json
import unittest
from io import BytesIO
from pathlib import Path
from ssl import SSLCertVerificationError
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from PIL import Image

if __package__:
    from . import article_previews as previews, publish_feed
else:
    import article_previews as previews
    import publish_feed


HOST = 'www.nasa.gov'
SITE = 'https://' + HOST


def picture(color='green', size=(960, 540)):
    data = BytesIO()
    with Image.new('RGB', size, color=color) as image:
        image.paste('white', (0, 0, size[0] // 2, size[1]))
        image.save(data, 'PNG')
    return data.getvalue()


class DownloadTests(unittest.TestCase):
    def test_transient_disconnect_retries_once_without_ignoring_server_limits(self):
        with patch.object(previews, 'sleep') as pause, patch.object(previews, '_download_once') as fetch:
            fetch.side_effect = [URLError(ConnectionResetError()), b'photo']
            self.assertEqual(previews.download(SITE, 100, 'image/'), b'photo')
            self.assertEqual(fetch.call_count, 2)
            pause.assert_called_once()
            for failure in (URLError(SSLCertVerificationError()), ValueError('oversized'),
                            HTTPError(SITE, 429, 'limited', {}, None),
                            HTTPError(SITE, 503, 'busy', {'Retry-After': '90'}, None)):
                fetch.reset_mock()
                fetch.side_effect = failure
                with self.assertRaises(type(failure)):
                    previews.download(SITE, 100, 'image/')
                fetch.assert_called_once()
            fetch.reset_mock()
            fetch.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                previews.download(SITE, 100, 'image/')
            self.assertEqual(fetch.call_count, 2)


class PublishedPreviewTests(unittest.TestCase):
    def test_each_preview_can_be_displayed_from_the_checked_in_feed(self):
        for lang in publish_feed.CATALOGS:
            with self.subTest(language=lang):
                self.check_edition(lang)

    def check_edition(self, language):
        folder = publish_feed.FEED_PATH.parent / 'previews'
        feed = json.loads(publish_feed.feed_path(language).read_text(encoding='utf-8'))
        self.assertEqual(feed['language'], language)
        self.assertEqual({i['topic'] for i in feed['items']}, publish_feed.TOPICS)
        self.assertTrue(all(publish_feed.belongs_to(i, language) for i in feed['items']))
        self.assertEqual(len({i['url'] for i in feed['items']}), len(feed['items']))
        illustrations = json.loads(previews.ILLUSTRATIONS.read_text(encoding='utf-8'))
        samples = []
        for item in feed['items']:
            if 'preview' not in item:
                continue
            with self.subTest(url=item['url']):
                preview = item['preview']
                name = preview['file']
                self.assertIn(preview['source'], {'og', 'article', 'generated'})
                if preview['source'] == 'generated':
                    self.assertEqual(illustrations.get(item['url']), name)
                self.assertTrue(previews.valid_file(folder, name))
                self.assertTrue(previews.remember_if_distinct(samples, (folder / name).read_bytes()))
                with Image.open(folder / name) as image:
                    self.assertEqual(image.format, 'JPEG')
                    self.assertLessEqual(max(image.size), 720)
                    image.load()


class PreviewTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / 'previews'
        self.folder.mkdir()
        self.illustrations = self.folder.parent / 'illustrations.json'
        self.illustrations.write_text('{}')
        self.enterContext(patch.object(previews, 'ILLUSTRATIONS', self.illustrations))
        self.responses = {}
        self.requests = []

        def request(url, limit, mime):
            self.requests.append(url)
            response = self.responses[url]
            if isinstance(response, Exception):
                raise response
            return response
        self.enterContext(patch.object(previews, 'download', request))

    def resolve(self, pages, previous=()):
        items = [{'url': SITE + '/' + path} for path in pages]
        self.responses.update({SITE + '/' + key: value for key, value in pages.items()})
        previews.add_previews(items, previous, self.folder, {HOST})
        return items

    def test_og_first_even_after_body_with_relative_and_escaped_attributes(self):
        url = SITE + '/pic.png?w=720&view=2'
        self.responses[url] = picture()
        item, = self.resolve({'page': '''
            <article><img src="/body.jpg"></article>
            <meta content="/pic.png?w=720&amp;view=2" PROPERTY="OG:IMAGE:SECURE_URL">
        '''})
        self.assertEqual(self.requests, [SITE + '/page', url])
        preview = item['preview']
        self.assertEqual(preview['source'], 'og')
        self.assertTrue(previews.valid_file(self.folder, preview['file']))
        with Image.open(self.folder / preview['file']) as image:
            self.assertEqual(image.size, (720, 405))
            self.assertEqual(image.format, 'JPEG')
            image.verify()

    def test_unusable_og_retries_then_uses_story_photo_only(self):
        self.responses.update({
            SITE + '/bad': b'<html>error</html>',
            SITE + '/tiny': picture(size=(128, 128)),
            SITE + '/down': TimeoutError(),
            SITE + '/photo': picture(),
        })
        item, = self.resolve({'page': '''
            <meta name="og:image" content="/bad">
            <meta property="og:image:url" content="/tiny">
            <meta property="og:image" content="/down">
            <header><img src="/nav.jpg"></header>
            <article>
              <img src="/img/news_logo_1200.jpg">
              <div class="author-avatar"><img src="/person"></div>
              <aside><img src="/sponsored"></aside>
              <img width="1" src="/tiny-tracker">
              <img src="data:image/gif;base64,a" data-src="//www.nasa.gov/photo">
            </article>
        '''})
        self.assertEqual(item['preview']['source'], 'article')
        self.assertEqual(self.requests, [SITE + p for p in ['/page', '/bad', '/tiny', '/down', '/photo']])

    def test_content_srcset_and_unsafe_origins(self):
        html = '''
          <meta property="og:image" content="http://www.nasa.gov/photo">
          <meta property="og:image" content="https://untrusted.example.org/pic.jpg">
          <main><picture>
            <source srcset="/small 320w, /large 720w">
            <img src="https://user@www.nasa.gov/pic.jpg">
          </picture></main>'''
        choices = list(previews.candidates(html, SITE + '/page', {HOST}))
        self.assertEqual(choices, [('article', SITE + '/large'), ('article', SITE + '/small')])
        for url in ('https://127.0.0.1/', SITE + ':8888/', SITE + '.bad.org/', 'file:///tmp/img'):
            self.assertFalse(previews.allowed(url, {HOST}))
        self.assertIsNone(previews.NoRedirect().redirect_request(None, None, 302, '', {}, SITE))

    def test_og_gets_its_full_sized_copy_only_when_it_is_inside_the_article(self):
        page = 'https://www.travie.com/news/story'
        small = 'https://cdn.travie.com/news/thumbnail/day/123_v150.jpg'
        full = 'https://cdn.travie.com/news/photo/day/123.jpg'
        share = f'<meta property="og:image" content="{small}">'
        image = f'<img src="{full}">'
        hosts = {'cdn.travie.com'}
        inside = list(previews.candidates(share + f'<article>{image}</article>', page, hosts))
        outside = list(previews.candidates(share + f'<article></article><footer>{image}</footer>', page, hosts))
        self.assertEqual(inside, [('og', full), ('og', small)])
        self.assertEqual(outside, [('og', small)])

    def test_wordpress_fallback_is_the_same_og_photo_on_the_same_publisher(self):
        host = 'bigganblog.org'
        page = 'https://' + host + '/science'
        path = '/wp-content/uploads/2026/12/photo.jpg'
        image = 'https://i0.wp.com/' + host + path + '?resize=1200%2C600'
        def choices(src):
            html = f'<meta property="og:image" content="{src}"><article><img src="/body.png"></article>'
            return list(previews.candidates(html, page, {host, 'i0.wp.com'}))

        self.assertEqual(choices(image), [('og', image), ('og', 'https://' + host + path),
                                         ('article', 'https://' + host + '/body.png')])
        other = image.replace(host, 'other.example')
        self.assertEqual(choices(other), [('og', other), ('article', 'https://' + host + '/body.png')])

    def test_publication_name_in_thumbnails_does_not_enable_reporter_avatars(self):
        base = 'https://img-cdn.publive.online/fit-in/1200x675/odisha-reporter/media/'
        hero, author = base + 'media_files/2026/sports.jpg', base + 'media_files/reporter/avatar.png'
        html = f'<meta property="og:image" content="{hero}"><article><img src="{author}"></article>'
        self.assertEqual(list(previews.candidates(html, 'https://odishareporter.in/sport',
                                                  previews.CDNS)), [('og', hero)])

    def test_shared_og_and_byte_identical_photos_fall_through(self):
        self.responses.update({SITE + '/one': picture(), SITE + '/two': picture(),
                               SITE + '/other': picture('navy')})
        og = '<meta property="og:image" content="/common.jpg">'
        first, second = self.resolve({
            'first': og + '<article><img src="/one"></article>',
            'second': og + '<article><img src="/two"><img src="/other"></article>',
        })
        self.assertNotIn(SITE + '/common.jpg', self.requests)
        self.assertEqual(first['preview']['source'], 'article')
        self.assertEqual(second['preview']['source'], 'article')
        self.assertNotEqual(first['preview']['file'], second['preview']['file'])

    def test_resized_wire_photo_tries_another_body_image_even_when_cached(self):
        self.responses.update({
            SITE + '/small': picture('green', (500, 295)),
            SITE + '/large': picture((2, 129, 1), (1200, 708)),
            SITE + '/other': picture('gold'),
        })
        first, = self.resolve({'a': '<meta property="og:image" content="/small">'})
        second, = self.resolve({'b': '<meta property="og:image" content="/large">'})
        self.assertNotEqual(first['preview']['file'], second['preview']['file'])
        self.requests.clear()
        kept, replaced = self.resolve({
            'a': TimeoutError(),
            'b': '<meta property="og:image" content="/large"><article><img src="/other"></article>',
        }, [first, second])
        self.assertEqual(kept, first)
        self.assertEqual(replaced['preview']['source'], 'article')
        self.assertEqual(self.requests, [SITE + '/b', SITE + '/large', SITE + '/other'])

    def test_only_exact_illustration_or_no_preview_and_photos_win_later(self):
        data = previews.thumbnail(picture('red'))
        name = previews.filename(data)
        (self.folder / name).write_bytes(data)
        self.illustrations.write_text(json.dumps({SITE + '/a': name}))
        first, second = self.resolve({'a': '<main></main>', 'b': OSError()})
        self.assertEqual(first['preview'], {'file': name, 'source': 'generated'})
        self.assertNotIn('preview', second)
        self.responses[SITE + '/story.jpg'] = picture()
        article, = self.resolve({'a': '<article><img src="story.jpg"></article>'}, [first])
        self.assertEqual(article['preview']['source'], 'article')
        saved, = self.resolve({'a': TimeoutError()}, [article])
        self.assertEqual(saved, article)

    def test_register_art_for_exact_unillustrated_story_preserves_the_feed(self):
        path = self.folder.parent / 'latest.json'
        time = '2025-01-01T00:00:00Z'
        items = [{'url': SITE + '/first'}, {'url': SITE + '/second'}]
        path.write_text(json.dumps({'version': 1, 'language': 'en', 'items': items, 'checkedAt': time, 'updatedAt': time}))
        image = self.folder.parent / 'drawing.png'
        image.write_bytes(picture('blue'))
        self.responses.update({i['url']: '<article></article>' for i in items})
        with patch.object(publish_feed, 'feed_path', return_value=path), patch.object(publish_feed, 'read_source') as rss:
            publish_feed.main(language='en', illustration=(items[0]['url'], image))
            rss.assert_not_called()
        result = json.loads(path.read_text())
        self.assertEqual(result['checkedAt'], time)
        first, second = result['items']
        self.assertEqual(first['preview']['source'], 'generated')
        self.assertEqual(second, items[1])
        name = first['preview']['file']
        self.assertTrue(previews.valid_file(self.folder, name))
        for url in (items[1]['url'], SITE + '/missing'):
            with self.assertRaises(ValueError):
                previews.register_illustration(items, self.folder, url, image)
        first['preview']['source'] = 'og'
        with self.assertRaises(ValueError):
            previews.register_illustration([first], self.folder, first['url'], image)
        self.assertEqual(json.loads(self.illustrations.read_text()), {items[0]['url']: name})

    def test_feed_rollover_only_retires_unused_verified_publisher_photos(self):
        def store(color):
            data = previews.thumbnail(picture(color))
            name = previews.filename(data)
            (self.folder / name).write_bytes(data)
            return name

        old, active, art, unrelated, modified = map(store, ['red', 'blue', 'orange', 'green', 'purple'])
        self.illustrations.write_text(json.dumps({SITE + '/a': art}))
        (self.folder / modified).write_bytes(b'local edits')
        previous = [{'preview': {'source': 'article', 'file': name}}
                    for name in [old, active, art, modified, '../outside.jpg']]
        previews.retire_photos(previous, [{'preview': {'source': 'og', 'file': active}}], self.folder)
        self.assertEqual({file.name for file in self.folder.iterdir()}, {active, art, unrelated, modified})

    def test_backfill_preserves_articles_and_next_run_reuses_files(self):
        path = self.folder.parent / 'latest.json'
        time = '2025-01-01T00:00:00Z'
        item = {'url': SITE + '/test', 'topic': 'science', 'title': 'Space', 'publishedAt': time}
        path.write_text(json.dumps({'version': 1, 'language': 'en', 'items': [item], 'checkedAt': time, 'updatedAt': time}))
        self.responses[SITE + '/test'] = '<meta property="og:image" content="/sun">'
        self.responses[SITE + '/sun'] = picture()
        with patch.object(publish_feed, 'feed_path', return_value=path), patch.object(publish_feed, 'read_source') as rss:
            publish_feed.main(language='en', previews_only=True)
            first = json.loads(path.read_text())
            self.assertEqual(first['checkedAt'], time)
            self.assertNotEqual(first['updatedAt'], time)
            self.assertEqual(first['items'][0]['preview']['source'], 'og')
            self.requests.clear()
            publish_feed.main(language='en', previews_only=True)
            self.assertEqual(self.requests, [])
            self.assertEqual(json.loads(path.read_text()), first)
            rss.assert_not_called()


if __name__ == '__main__':
    unittest.main()
