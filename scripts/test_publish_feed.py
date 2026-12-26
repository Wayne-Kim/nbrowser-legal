import json
import unittest
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

if __package__:
    from . import publish_feed as feed, sources
else:
    import publish_feed as feed
    import sources


def article(topic, day, language='ko'):
    _, name, _, hosts = next(s for s in feed.CATALOGS[language] if s[0] == topic)
    host = sorted(hosts)[0]
    prefix = {'news.samsung.com': '/kr', 'www.kasi.re.kr': '/kor'}.get(host, '')
    return {
        'topic': topic, 'title': ('새 소식 ' if language == 'ko' else 'Story ') + str(day),
        'source': name, 'url': f'https://{host}{prefix}/{topic}/{day}',
        'publishedAt': f'2026-01-{day:02d}T00:00:00Z',
    }


class PublishFeedTests(unittest.TestCase):
    def test_editions_cover_all_topics_and_only_allow_exact_host(self):
        self.assertEqual(feed.TOPICS, {'technology', 'science', 'games', 'travel', 'food',
                                       'culture', 'books', 'sports', 'nature'})
        for language, catalog in feed.CATALOGS.items():
            self.assertEqual({s[0] for s in catalog}, feed.TOPICS)
            for topic, name, rss, hosts in catalog:
                with self.subTest(language=language, name=name):
                    self.assertTrue(rss.startswith('https://'))
                    for host in hosts:
                        self.assertEqual(feed.clean_url(f'https://{host}/?utm_source=test#x', hosts),
                                         f'https://{host}/')
                        for invalid in (f'http://{host}', f'https://sub.{host}',
                                        f'https://{host}.example.org', f'https://user@{host}',
                                        f'https://{host}:8443'):
                            self.assertIsNone(feed.clean_url(invalid, hosts))
            for topic in feed.TOPICS:
                self.assertTrue(feed.belongs_to(article(topic, 1, language), language))

    def test_wrong_title_publisher_or_regional_path_is_rejected(self):
        ko = article('technology', 1)
        en = article('technology', 1, 'en')
        self.assertFalse(feed.belongs_to(dict(ko, title='The news in English'), 'ko'))
        self.assertFalse(feed.belongs_to(dict(en, title='오늘의 뉴스'), 'en'))
        self.assertFalse(feed.belongs_to(dict(en, title='번역된 제목'), 'ko'))
        self.assertFalse(feed.belongs_to(dict(ko, url='https://news.samsung.com/us/new'), 'ko'))
        self.assertEqual(sources.headline('과학&lt;/br&gt; 소식(종합)', 'science', 'ko'), '과학 소식')
        self.assertIsNone(sources.headline('요리 (삭제요청)', 'food', 'ko'))
        self.assertIsNone(sources.headline('[농구 중간순위] 26일', 'sports', 'ko'))

    def test_link_must_lead_to_a_page_in_the_selected_language(self):
        story = article('food', 1)
        with patch.object(feed.previews, 'download') as fetch:
            for html in ['<html lang="en"><title>요리</title></html>',
                         '<html lang="ko"><title>Recipe</title></html>',
                         '<html lang="ko"><title>페이지를 찾을 수 없습니다</title></html>']:
                fetch.return_value = html
                self.assertIsNone(feed.confirmed_page(story, 'ko'))
            fetch.side_effect = TimeoutError()
            self.assertIsNone(feed.confirmed_page(story, 'ko'))
            fetch.side_effect = None
            fetch.return_value = '<html lang="ko-KR"><title>간단한 요리</title></html>'
            self.assertEqual(feed.confirmed_page(story, 'ko'), fetch.return_value)

    def test_script_and_region_checks_do_not_cross_editions(self):
        for tag, expected in [('zh-TW', 'zh-Hant'), ('zh-hant-TW', 'zh-Hant'),
                              ('zh_CN', 'zh-Hans'), ('ja-JP', 'ja'), ('fr-CA', 'fr')]:
            self.assertEqual(sources.declared_language(tag), expected)
        self.assertTrue(sources.matches_language('新しい旅', 'ja'))
        self.assertFalse(sources.matches_language('New journeys', 'ja'))
        self.assertFalse(sources.matches_language('Visit Japan', 'zh-Hans'))
        self.assertFalse(sources.matches_language('Latest news', 'hi'))
        self.assertTrue(sources.matches_language('समाचार', 'hi'))
        for lang, title in [('he', 'מדע'), ('ru', 'Наука'), ('ar', 'علوم'), ('th', 'วิทยาศาสตร์'),
                            ('fa', 'دانش'), ('ur', 'کھیل'), ('uk', 'Наука'), ('el', 'Επιστήμη'),
                            ('mr', 'विज्ञान'), ('or', 'ବିଜ୍ଞାନ'),
                            ('kn', 'ವಿಜ್ಞಾನ'), ('pa', 'ਵਿਗਿਆਨ'), ('bn', 'বিজ্ঞান'), ('ml', 'ശാസ്ത്രം'),
                            ('gu', 'વિજ્ઞાન'), ('ta', 'அறிவியல்'), ('te', 'విజ్ఞానం')]:
            with self.subTest(language=lang):
                self.assertTrue(sources.matches_language(title, lang))
                self.assertFalse(sources.matches_language('Science news', lang))
                self.assertFalse(sources.matches_language('과학 소식', lang))
        local = sources.publication_date('12/26/2026 3:52:00\u202fPM', 'vi')
        self.assertEqual(sources.timestamp(local), '2026-12-26T08:52:00Z')
        story = dict(article('culture', 1), source='France 24', title='Culture',
                     url='https://www.france24.com/es/cultura/example')
        self.assertTrue(feed.belongs_to(story, 'es'))
        self.assertFalse(feed.belongs_to(story, 'fr'))
        for language, month in [('id', 'Des'), ('es', 'Dic'), ('fr', 'Déc'), ('hi', 'दिसम्बर')]:
            date = sources.publication_date(f'20 {month} 2026 13:20:02 +0000', language)
            self.assertEqual(sources.timestamp(date), '2026-12-20T13:20:02Z')

    def test_supplement_never_overwrites_readings_or_their_photo_credits(self):
        with (TemporaryDirectory() as directory, patch.object(feed, 'read_source') as read,
              patch.object(feed, 'confirmed_page', return_value=b'html'),
              patch.object(feed.previews, 'add_previews') as render):
            path = Path(directory) / 'latest.ja.json'
            reading = [dict(article(topic, 1), publishedAt=None, preview={'file': topic + '.jpg'})
                       for topic in sorted(feed.TOPICS)]
            path.write_text(json.dumps({'version': 1, 'language': 'ja', 'items': reading}))
            stories = [dict(article('sports', n), title=f'新しい試合 {n}', source='NHK',
                            url=f'https://news.web.nhk/sports/{n}') for n in range(1, 6)]
            read.return_value = stories
            with patch.object(feed, 'feed_path', return_value=path):
                render.side_effect = lambda items, *_: self.assertEqual(items, stories[:-4:-1])
                feed.main(language='ja')
                saved = path.read_bytes()
                self.assertEqual(json.loads(saved)['items'], stories[:-4:-1] + reading)
                read.return_value = []
                feed.main(language='ja')
                self.assertEqual(path.read_bytes(), saved)

    def test_newest_unique_links_across_topics(self):
        items = [article(topic, day) for day in range(1, 15) for topic in sorted(feed.TOPICS)]
        duplicate = dict(article('sports', 14), title='새 경기 소식', url=article('culture', 13)['url'])
        selected = feed.select_recent([*items, duplicate])
        self.assertEqual(Counter(i['topic'] for i in selected), dict.fromkeys(feed.TOPICS, 12))
        self.assertEqual(len({i['url'] for i in selected}), 108)
        self.assertIn(duplicate, selected)
        self.assertNotIn(article('culture', 13), selected)
        dates = [i['publishedAt'] for i in selected]
        self.assertEqual(dates, sorted(dates, reverse=True))

    def test_failed_articles_are_replaced_with_verified_ones(self):
        items = [article('food', n) for n in range(1, 14)]
        with patch.object(feed, 'confirmed_page', side_effect=lambda i, lang: None if i == items[-1] else b'html'):
            selected, _ = feed.verified_selection(items, [], 'ko')
        self.assertEqual(selected, list(reversed(items[:-1])))

    def test_mobile_limit_even_if_more_topics_are_added(self):
        topics = sorted(feed.TOPICS | {'extra1', 'extra2'})
        items = [dict(article('food', day), topic=topic, url=f'https://example.org/{topic}/{day}')
                 for day in range(1, 13) for topic in topics]
        self.assertEqual(len(feed.select_recent(items)), 120)

    def test_partial_and_total_failures_keep_previous_articles(self):
        with (TemporaryDirectory() as directory, patch.object(feed, 'read_source') as read,
              patch.object(feed, 'confirmed_page', return_value=b'html'),
              patch.object(feed.previews, 'add_previews')):
            path = Path(directory) / 'latest.json'
            previous = [article(topic, 1) for topic in sorted(feed.TOPICS)]
            path.write_text(json.dumps({'version': 1, 'language': 'ko', 'items': previous}))
            fresh = article('food', 2)
            read.side_effect = lambda source, now: [fresh] if source[0] == 'food' else []
            with patch.object(feed, 'FEED_PATH', path):
                feed.main()
                saved = path.read_bytes()
                result = json.loads(saved)
                self.assertEqual(result['version'], 1)
                self.assertEqual(result['language'], 'ko')
                self.assertEqual(result['items'], [fresh, *previous])
                read.side_effect = None
                read.return_value = []
                with self.assertRaises(SystemExit):
                    feed.main()
                self.assertEqual(path.read_bytes(), saved)
                for wrong in ['en', None]:
                    path.write_text(json.dumps({'version': 1, 'language': wrong, 'items': previous}))
                    read.return_value = [fresh]
                    with self.assertRaises(SystemExit):
                        feed.main()
                    self.assertEqual(json.loads(path.read_bytes())['language'], wrong)


if __name__ == '__main__':
    unittest.main()
