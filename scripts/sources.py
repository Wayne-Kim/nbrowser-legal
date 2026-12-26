"""Language-specific sources. All story links lead to the original publication."""

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from http.client import HTTPException
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from bs4 import BeautifulSoup

KOREA = timezone(timedelta(hours=9))
MAX_RSS_BYTES = 2 * 1024 * 1024
KASI = 'https://www.kasi.re.kr/kor/publication/post/newsMaterial'
RECIPES = 'https://www.10000recipe.com/recipe/list.html?order=date'


def source(topic, name, url, *story_hosts):
    return topic, name, url, set(story_hosts or [urlsplit(url).hostname])


# The host allowlist is scoped to each source. A translated headline is not a
# translation of the linked page. Use the publisher's corresponding edition.
CATALOGS = {
    'ko': (
        source('technology', '삼성전자 뉴스룸', 'https://news.samsung.com/kr/feed'),
        source('technology', '토스 기술 블로그', 'https://toss.tech/rss.xml'),
        source('technology', 'AI타임스', 'https://www.aitimes.com/rss/allArticle.xml'),
        source('science', '한국천문연구원', KASI),
        source('science', '대덕넷', 'https://www.hellodd.com/rss/allArticle.xml'),
        source('games', '게임메카', 'https://www.gamemeca.com/rss.php'),
        source('games', '플레이스테이션 블로그', 'https://blog.ko.playstation.com/feed/'),
        source('travel', '트래비 국내여행', 'https://www.travie.com/rss/S1N6.xml'),
        source('travel', '트래비 해외여행', 'https://www.travie.com/rss/ABROAD.xml'),
        source('food', '만개의레시피', RECIPES),
        source('culture', '연합뉴스', 'https://www.yna.co.kr/rss/culture.xml'),
        source('books', '독서신문', 'https://www.readersnews.com/rss/S1N28.xml'),
        source('sports', '연합뉴스', 'https://www.yna.co.kr/rss/sports.xml'),
        source('nature', '녹색연합', 'https://www.greenkorea.org/feed/'),
        source('nature', '그린피스', 'https://www.greenpeace.org/korea/feed/'),
    ),
    'en': (
        source('technology', 'GitHub Changelog', 'https://github.blog/changelog/feed/',
               'github.blog', 'blog.github.com'),
        source('technology', 'Ars Technica', 'https://feeds.arstechnica.com/arstechnica/technology-lab',
               'arstechnica.com'),
        source('science', 'NASA', 'https://www.nasa.gov/news-release/feed/',
               'www.nasa.gov', 'science.nasa.gov'),
        source('science', 'ESA', 'https://www.esa.int/rssfeed/Our_Activities/Space_Science'),
        source('science', 'Ars Technica', 'https://arstechnica.com/science/feed/'),
        source('games', 'PlayStation.Blog', 'https://blog.playstation.com/feed/'),
        source('games', 'Xbox Wire', 'https://news.xbox.com/en-us/feed/'),
        source('travel', 'The Guardian', 'https://www.theguardian.com/travel/rss'),
        source('food', 'Smitten Kitchen', 'https://smittenkitchen.com/feed/'),
        source('food', 'Budget Bytes', 'https://www.budgetbytes.com/feed/'),
        source('culture', 'The Guardian', 'https://www.theguardian.com/culture/rss'),
        source('culture', 'Smithsonian Magazine', 'https://www.smithsonianmag.com/rss/arts-culture/'),
        source('books', 'Literary Hub', 'https://lithub.com/feed/'),
        source('books', 'The Guardian', 'https://www.theguardian.com/books/rss'),
        source('sports', 'The Guardian', 'https://www.theguardian.com/sport/rss'),
        source('sports', 'BBC Sport', 'https://feeds.bbci.co.uk/sport/rss.xml', 'www.bbc.co.uk', 'www.bbc.com'),
        source('nature', 'Mongabay', 'https://news.mongabay.com/feed/'),
    ),
}


# Add current reporting where a publication provides a topic-specific edition.
# Timeless, verified readings remain available for every topic in these feeds.
SUPPLEMENTS = {
    'ja': (
        source('technology', 'ギズモード・ジャパン', 'https://www.gizmodo.jp/index.xml'),
        source('science', 'MITテクノロジーレビュー', 'https://www.technologyreview.jp/feed/'),
        source('games', 'PlayStation.Blog 日本', 'https://blog.ja.playstation.com/feed/'),
        source('books', '本の話', 'https://books.bunshun.jp/list/feed/rss'),
        source('culture', 'CINRA', 'https://www.cinra.net/feed'),
        source('travel', 'TRiP EDiTOR', 'https://tripeditor.com/feed'),
        source('food', 'オレンジページ', 'https://www.orangepage.net/feed/'),
        source('sports', 'NHK', 'https://www.nhk.or.jp/rss/news/cat7.xml', 'news.web.nhk'),
    ),
    'zh-Hans': (
        source('technology', 'IT之家', 'https://www.ithome.com/rss/'),
        source('games', 'IGN 中国', 'https://www.ign.com.cn/feed.xml'),
    ),
    'zh-Hant': (
        source('technology', '科技新報', 'https://technews.tw/feed/'),
        source('games', '4Gamers', 'https://www.4gamers.com.tw/rss/latest-news'),
        source('games', 'PlayStation.Blog 繁體中文', 'https://blog.zh-hant.playstation.com/feed/'),
        source('food', '食力', 'https://www.foodnext.net/rss'),
    ),
    'fr': (
        source('culture', 'France 24', 'https://www.france24.com/fr/culture/rss'),
        source('nature', 'Mongabay', 'https://fr.mongabay.com/feed/'),
        source('science', 'Futura', 'https://www.futura-sciences.com/rss/actualites.xml'),
        source('games', 'PlayStation.Blog France', 'https://blog.fr.playstation.com/feed/'),
    ),
    'de': (
        source('technology', 'DER SPIEGEL', 'https://www.spiegel.de/netzwelt/index.rss'),
        source('culture', 'DER SPIEGEL', 'https://www.spiegel.de/kultur/index.rss'),
        source('travel', 'DER SPIEGEL', 'https://www.spiegel.de/reise/index.rss'),
        source('sports', 'DER SPIEGEL', 'https://www.spiegel.de/sport/index.rss'),
        source('science', 'DER SPIEGEL', 'https://www.spiegel.de/wissenschaft/index.rss'),
        source('games', 'PlayStation.Blog Deutschland', 'https://blog.de.playstation.com/feed/'),
    ),
    'es': (
        source('technology', 'Xataka', 'https://www.xataka.com/feedburner.xml'),
        source('nature', 'Mongabay', 'https://es.mongabay.com/feed/'),
        source('food', 'Directo al Paladar', 'https://www.directoalpaladar.com/feedburner.xml'),
        source('games', 'PlayStation.Blog España', 'https://blog.es.playstation.com/feed/'),
        source('games', '3DJuegos', 'https://www.3djuegos.com/feedburner.xml'),
        source('culture', 'France 24', 'https://www.france24.com/es/cultura/rss'),
        source('sports', 'France 24', 'https://www.france24.com/es/deportes/rss'),
    ),
    'it': (
        source('technology', 'ANSA', 'https://www.ansa.it/canale_tecnologia/notizie/tecnologia_rss.xml'),
        source('games', 'PlayStation.Blog Italia', 'https://blog.it.playstation.com/feed/'),
        source('sports', 'ANSA', 'https://www.ansa.it/sito/notizie/sport/sport_rss.xml'),
        source('science', 'ANSA', 'https://www.ansa.it/canale_scienza_tecnica/notizie/scienzaetecnica_rss.xml'),
        source('culture', 'ANSA', 'https://www.ansa.it/sito/notizie/cultura/cultura_rss.xml'),
    ),
    'pt': (
        source('games', 'PlayStation.Blog Brasil', 'https://blog.br.playstation.com/feed/'),
        source('nature', 'Mongabay', 'https://brasil.mongabay.com/feed/'),
    ),
    'ar': (
        source('technology', 'عالم التقنية', 'https://www.tech-wd.com/wd/feed/'),
        source('sports', 'فرانس 24', 'https://www.france24.com/ar/%D8%B1%D9%8A%D8%A7%D8%B6%D8%A9/rss'),
        source('culture', 'فرانس 24', 'https://www.france24.com/ar/%D8%AB%D9%82%D8%A7%D9%81%D8%A9/rss'),
    ),
    'he': (
        source('technology', 'ynet דיגיטל', 'https://www.ynet.co.il/Integration/StoryRss544.xml'),
        source('culture', 'ynet תרבות', 'https://www.ynet.co.il/Integration/StoryRss538.xml'),
        source('sports', 'ynet ספורט', 'https://www.ynet.co.il/Integration/StoryRss3.xml'),
    ),
    'ru': (
        source('technology', 'iXBT', 'https://www.ixbt.com/export/news.rss'),
        source('games', 'StopGame', 'https://stopgame.ru/rss/rss_news.xml'),
        source('games', 'Игромания', 'https://www.igromania.ru/rss/rss_news.xml'),
    ),
    'tr': (
        source('technology', 'Teknoblog', 'https://www.teknoblog.com/feed/'),
        source('food', 'Nefis Yemek Tarifleri', 'https://www.nefisyemektarifleri.com/feed/'),
        source('sports', 'TRT Haber', 'https://www.trthaber.com/spor_articles.rss'),
        source('culture', 'TRT Haber', 'https://www.trthaber.com/kultur_sanat_articles.rss'),
        source('science', 'TRT Haber', 'https://www.trthaber.com/bilim_teknoloji_articles.rss'),
    ),
    'th': (
        source('technology', 'THE STANDARD', 'https://thestandard.co/category/tech/feed/'),
        source('science', 'THE STANDARD', 'https://thestandard.co/category/news/science/feed/'),
        source('sports', 'มติชน', 'https://www.matichon.co.th/sport/feed'),
        source('games', 'GamingDose', 'https://www.gamingdose.com/feed/'),
    ),
    'vi': (
        source('technology', 'Tuổi Trẻ', 'https://tuoitre.vn/rss/cong-nghe.rss'),
        source('science', 'Tuổi Trẻ', 'https://tuoitre.vn/rss/khoa-hoc.rss'),
        source('sports', 'Tuổi Trẻ', 'https://tuoitre.vn/rss/the-thao.rss'),
        source('travel', 'Tuổi Trẻ', 'https://tuoitre.vn/rss/du-lich.rss'),
        source('culture', 'Tuổi Trẻ', 'https://tuoitre.vn/rss/van-hoa.rss'),
    ),
    'hi': (
        source('nature', 'मोंगाबे', 'https://hindi.mongabay.com/feed/'),
        source('technology', 'TV9 भारतवर्ष', 'https://www.tv9hindi.com/technology/feed'),
        source('sports', 'TV9 भारतवर्ष', 'https://www.tv9hindi.com/sports/feed'),
    ),
    'id': (source('nature', 'Mongabay Indonesia', 'https://mongabay.co.id/feed/'),),
    'bn': (
        source('science', 'বিজ্ঞান ব্লগ', 'https://bigganblog.org/feed/'),
        source('sports', 'সংবাদ প্রতিদিন', 'https://www.sangbadpratidin.in/category/sports/feed/'),
        source('technology', 'সংবাদ প্রতিদিন', 'https://www.sangbadpratidin.in/category/lifestyle/tech/feed/'),
    ),
    'ca': (
        source('culture', 'VilaWeb', 'https://www.vilaweb.cat/categoria/cultura/feed/'),
        source('technology', 'Softcatalà', 'https://www.softcatala.org/feed/'),
    ),
    'cs': (
        source('technology', 'Root.cz', 'https://www.root.cz/rss/clanky/'),
        source('sports', 'Sport.cz', 'https://www.sport.cz/rss'),
        source('technology', 'Svět Androida', 'https://www.svetandroida.cz/feed/'),
    ),
    'da': (
        source('sports', 'DR', 'https://www.dr.dk/nyheder/service/feeds/sporten'),
        source('culture', 'DR', 'https://www.dr.dk/nyheder/service/feeds/kultur'),
        source('science', 'Videnskab.dk', 'https://videnskab.dk/feed/'),
        source('technology', 'Version2', 'https://www.version2.dk/rss'),
    ),
    'el': (
        source('technology', 'Techblog', 'https://techblog.gr/feed/'),
        source('technology', 'Techgear', 'https://www.techgear.gr/feed'),
        source('food', 'Γαστρονόμος', 'https://www.gastronomos.gr/feed/'),
    ),
    'fi': (
        source('technology', 'io-tech', 'https://www.io-tech.fi/feed/'),
        source('sports', 'Yle Urheilu', 'https://feeds.yle.fi/uutiset/v1/majorHeadlines/YLE_URHEILU.rss', 'yle.fi'),
        source('food', 'Ilta-Sanomat', 'https://www.is.fi/rss/ruokala.xml'),
    ),
    'gu': (
        source('technology', 'TV9 ગુજરાતી', 'https://tv9gujarati.com/technology/feed'),
        source('sports', 'TV9 ગુજરાતી', 'https://tv9gujarati.com/sports/feed'),
        source('food', 'TV9 ગુજરાતી', 'https://tv9gujarati.com/lifestyle/food/feed'),
    ),
    'hr': (
        source('sports', 'Index.hr', 'https://www.index.hr/rss/sport'),
        source('technology', 'Bug', 'https://www.bug.hr/rss'),
        source('technology', 'Netokracija', 'https://www.netokracija.com/feed'),
    ),
    'hu': (
        source('science', 'HVG', 'https://hvg.hu/rss/tudomany'),
        source('culture', 'HVG', 'https://hvg.hu/rss/kultura'),
        source('sports', 'HVG', 'https://hvg.hu/rss/sport'),
    ),
    'kn': (
        source('technology', 'TV9 ಕನ್ನಡ', 'https://tv9kannada.com/technology/feed'),
        source('sports', 'TV9 ಕನ್ನಡ', 'https://tv9kannada.com/sports/feed'),
        source('technology', 'ಗಿಜ್\u200cಬಾಟ್', 'https://kannada.gizbot.com/rss/gizbot-kannada-fb.xml'),
    ),
    'ml': (
        source('technology', 'ഏഷ്യാനെറ്റ് ന്യൂസ്', 'https://www.asianetnews.com/rss/technology'),
        source('sports', 'ഏഷ്യാനെറ്റ് ന്യൂസ്', 'https://www.asianetnews.com/rss/sports'),
    ),
    'mr': (
        source('technology', 'TV9 मराठी', 'https://www.tv9marathi.com/technology/feed'),
        source('sports', 'TV9 मराठी', 'https://www.tv9marathi.com/sports/feed'),
    ),
    'ms': (
        source('technology', 'Wiser', 'https://wiser.my/feed'),
        source('food', 'Azie Kitchen', 'https://www.aziekitchen.com/feeds/posts/default?alt=rss'),
        source('food', 'Saji', 'https://saji.my/feed/'),
    ),
    'nb': (
        source('sports', 'NRK', 'https://www.nrk.no/sport/toppsaker.rss'),
        source('culture', 'NRK', 'https://www.nrk.no/kultur/toppsaker.rss'),
        source('science', 'NRK', 'https://www.nrk.no/viten/toppsaker.rss'),
        source('technology', 'Digi.no', 'https://www.digi.no/rss'),
    ),
    'nl': (
        source('technology', 'WANT', 'https://www.want.nl/feed/'),
        source('food', 'Foodies', 'https://www.foodiesmagazine.nl/feed/'),
        source('science', 'Scientias', 'https://www.scientias.nl/feed/', 'scientias.nl'),
        source('science', 'Wetenschap.nu', 'https://wetenschap.nu/feed/'),
    ),
    'or': (
        source('sports', 'ଓଡ଼ିଶା ରିପୋର୍ଟର', 'https://odishareporter.in/sports/feed'),
    ),
    'pa': (
        source('sports', 'ਏਬੀਪੀ ਸਾਂਝਾ', 'https://punjabi.abplive.com/sports/feed'),
        source('technology', 'ਏਬੀਪੀ ਸਾਂਝਾ', 'https://punjabi.abplive.com/technology/feed'),
    ),
    'pl': (
        source('technology', 'CHIP', 'https://www.chip.pl/feed'),
        source('technology', 'Spider’s Web', 'https://spidersweb.pl/feed'),
        source('sports', 'Sport.pl', 'https://www.sport.pl/pub/rss/sport.xml'),
    ),
    'ro': (
        source('sports', 'G4Media', 'https://www.g4media.ro/category/sport/feed'),
        source('science', 'Descoperă', 'https://www.descopera.ro/feed'),
        source('food', 'JamilaCuisine', 'https://www.jamilacuisine.ro/feed/', 'jamilacuisine.ro'),
    ),
    'sk': (
        source('technology', 'TECHBOX', 'https://www.techbox.sk/feed'),
    ),
    'sl': (
        source('technology', 'Monitor', 'https://www.monitor.si/rss/'),
        source('sports', 'Sportklub', 'https://sportklub.n1info.si/feed/', 'sportklub.si'),
        source('culture', 'MMC RTV Slovenija', 'https://www.rtvslo.si/feeds/06.xml'),
    ),
    'sv': (
        source('sports', 'SVT', 'https://www.svt.se/sport/rss.xml'),
        source('culture', 'SVT', 'https://www.svt.se/kultur/rss.xml'),
        source('science', 'SVT', 'https://www.svt.se/nyheter/vetenskap/rss.xml'),
        source('technology', 'SweClockers', 'https://www.sweclockers.com/feeds/artiklar'),
        source('games', 'FZ', 'https://www.fz.se/feeds/nyheter'),
    ),
    'ta': (
        source('technology', 'கிஸ்பாட்', 'https://tamil.gizbot.com/rss/gizbot-tamil-fb.xml'),
    ),
    'te': (
        source('technology', 'TV9 తెలుగు', 'https://tv9telugu.com/technology/feed'),
        source('sports', 'TV9 తెలుగు', 'https://tv9telugu.com/sports/feed'),
        source('food', 'TV9 తెలుగు', 'https://tv9telugu.com/lifestyle/food/feed'),
        source('technology', 'గిజ్\u200cబాట్', 'https://telugu.gizbot.com/rss/gizbot-telugu-fb.xml'),
    ),
    'uk': (
        source('sports', 'Укрінформ', 'https://www.ukrinform.ua/rss/rubric-sports'),
        source('culture', 'Укрінформ', 'https://www.ukrinform.ua/rss/rubric-culture'),
    ),
    'fa': (
        source('technology', 'زومیت', 'https://www.zoomit.ir/feed/'),
        source('technology', 'دیجیاتو', 'https://digiato.com/feed'),
        source('games', 'گیمفا', 'https://gamefa.com/feed/'),
        source('travel', 'کجارو', 'https://www.kojaro.com/feed/'),
    ),
    'ur': (
        source('sports', 'ہم نیوز', 'https://www.humnews.pk/category/sports/feed/'),
    ),
}
PUBLISHERS = CATALOGS | SUPPLEMENTS
SOURCE_LANGUAGE = {s[2]: language for language, sources in PUBLISHERS.items() for s in sources}

# These editions publish a translated month name in their RSS dates.
MONTHS = {
    'fr': 'janv févr mars avr mai juin juil août sept oct nov déc',
    'es': 'ene feb mar abr may jun jul ago sep oct nov dic',
    'pt': 'jan fev mar abr mai jun jul ago set out nov dez',
    'id': 'jan feb mar apr mei jun jul agu sep okt nov des',
    'hi': 'जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितम्बर अक्टूबर नवम्बर दिसम्बर',
}


def publication_date(value, language):
    if language == 'vi' and '/' in value:
        local = datetime.strptime(' '.join(value.split()), '%m/%d/%Y %I:%M:%S %p')
        return local.replace(tzinfo=timezone(timedelta(hours=7)))
    if re.match(r'^\d{4}-\d{2}-\d{2}', value):
        date = datetime.fromisoformat(value)
        if date.tzinfo is None and language == 'ko':
            date = date.replace(tzinfo=KOREA)
        return date
    try:
        return parsedate_to_datetime(value)
    except ValueError:
        if language not in MONTHS:
            raise
        day, month, year, time, offset = value.split()
        number = MONTHS[language].split().index(month.lower().rstrip('.')) + 1
        return datetime.fromisoformat(f'{year}-{number:02d}-{day.zfill(2)}T{time}{offset}')


def declared_language(value):
    tag = value.lower().replace('_', '-').split('-')
    if tag[0] == 'zh':
        if len(tag) > 1 and tag[1] in {'cn', 'sg', 'hans'}:
            return 'zh-Hans'
        if len(tag) > 1 and tag[1] in {'tw', 'hk', 'mo', 'hant'}:
            return 'zh-Hant'
    return tag[0]


def timestamp(date):
    return date.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def clean_url(value, hosts):
    try:
        url = urlsplit(value.strip())
        if (url.scheme != 'https' or url.hostname not in hosts or url.username is not None
                or url.password is not None or url.port not in (None, 443) or '\\' in value):
            return None
        query = urlencode([
            (key, val) for key, val in parse_qsl(url.query, keep_blank_values=True)
            if not key.lower().startswith('utm_') and key.lower() not in {'fbclid', 'gclid'}
        ])
        result = urlunsplit(('https', url.hostname, url.path or '/', query, ''))
        return result if len(result) <= 2048 and not any(char.isspace() for char in result) else None
    except ValueError:
        return None


def matches_language(title, language):
    hangul = len(re.findall('[가-힣]', title))
    if language == 'ko':
        return hangul >= 2
    if hangul:
        return False
    if language == 'ja':
        return bool(re.search('[ぁ-んァ-ヶ]', title))
    if language in {'zh-Hans', 'zh-Hant'}:
        return bool(re.search('[一-鿿]', title)) and not re.search('[ぁ-んァ-ヶ]', title)
    scripts = {
        'ar': '[ء-ي]', 'fa': '[ء-ی]', 'ur': '[ء-ۓ]', 'he': '[א-ת]', 'th': '[ก-๛]', 'ru': '[А-Яа-яёЁ]',
        'uk': '[А-Яа-яіІїЇєЄґҐ]', 'el': '[Α-ωά-ώ]', 'hi': '[ऀ-ॿ]', 'mr': '[ऀ-ॿ]',
        'bn': '[ঀ-৿]', 'pa': '[਀-੿]', 'gu': '[઀-૿]', 'or': '[଀-୿]',
        'ta': '[஀-௿]', 'te': '[ఀ-౿]', 'kn': '[ಀ-೿]', 'ml': '[ഀ-ൿ]',
    }
    if language in scripts:
        return len(re.findall(scripts[language], title)) >= 2
    return language in PUBLISHERS and bool(re.search('[a-zA-ZÀ-ž]', title))


def headline(text, topic, language):
    # Some RSS descriptions include literal HTML breaks in the headline.
    title = ' '.join(re.sub(r'</?(?:br|b|strong|em|i)\s*/?>', ' ', unescape(text), flags=re.I).split())
    if not matches_language(title, language) or re.search(r'<[^>]+>|삭제\s*요청', title):
        return None
    if re.search(r'^\[(인사|부고|조간브리핑|게시판|연합뉴스[^\]]*|[^\]]*(?:전적|순위|일정))\]|^Lit Hub Daily:', title):
        return None
    if language == 'ja' and topic == 'food' and not re.search(
            r'おかず|料理|レシピ|飯|肉|野菜|食べ|焼き|炒め|煮|揚げ|ケーキ|スープ|パン|お菓子|鍋|サラダ|調理|作り方', title):
        return None
    if language == 'ko' and topic == 'culture' and not re.search(
            r'문화|공연|축제|연극|뮤지컬|미술|전시|예술|문학|음악|음반|음원|가요|영화|드라마|방송|'
            r'사진전|작가|작품|가수|배우|조각|화가|화보|화랑|시리즈|유산|박물관|오케스트라|콘서트|춤|무용|국악|공예|도예', title):
        return None
    return re.sub(r'\s*\((?:종합|속보)\d*보?\)$', '', title)[:180]


def read_data(url):
    request = Request(url, headers={'User-Agent': 'NBrowser-Discover/1.0'})
    with urlopen(request, timeout=12) as response:
        data = response.read(MAX_RSS_BYTES + 1)
    if len(data) > MAX_RSS_BYTES:
        raise ValueError('document exceeds size limit')
    return data


def rss_entries(data):
    for entry in ElementTree.fromstring(data).findall('./channel/item'):
        yield entry.findtext('title', ''), entry.findtext('link', ''), entry.findtext('pubDate', '')


def space_entries(data):
    for item in BeautifulSoup(data, 'html.parser').select('.board-item'):
        title = item.select_one('.title_wr a[href]')
        year_month = item.select_one('.date_ym')
        day = item.select_one('.date_d')
        if title and year_month and day:
            yield (' '.join(title.stripped_strings).replace('첨부파일 있음', ''),
                   urljoin(KASI, title['href']),
                   f'{year_month.get_text(strip=True)}-{day.get_text(strip=True).zfill(2)}')


def recipe_entries(data):
    # Extract dates from the Recipe schema, not today's date or the list order.
    links = dict.fromkeys(urljoin(RECIPES, a['href']) for a in
                          BeautifulSoup(data, 'html.parser').select('a[href]')
                          if re.fullmatch(r'/recipe/\d+', a['href']))

    def recipe(url):
        try:
            page = BeautifulSoup(read_data(url), 'html.parser')
            for script in page.select('script[type="application/ld+json"]'):
                record = json.loads(script.get_text())
                if isinstance(record, dict) and record.get('@type') == 'Recipe':
                    return record['name'], url, record['datePublished']
        except (OSError, HTTPException, KeyError, TypeError, ValueError):
            pass
        return None

    with ThreadPoolExecutor(max_workers=3) as pool:
        yield from filter(None, pool.map(recipe, list(links)[:16]))


def read_source(source, now):
    topic, name, feed_url, hosts = source
    language = SOURCE_LANGUAGE[feed_url]
    parse = {KASI: space_entries, RECIPES: recipe_entries}.get(feed_url, rss_entries)
    try:
        items = []
        for title, link, published in parse(read_data(feed_url)):
            title = headline(title, topic, language)
            if not title:
                continue
            # The Korean science RSS uses old HTTP links for its HTTPS pages.
            if feed_url == 'https://www.hellodd.com/rss/allArticle.xml' and link.startswith('http://www.hellodd.com/'):
                link = 'https://' + link[7:]
            url = clean_url(link, hosts)
            if not url:
                continue
            try:
                date = publication_date(published, language)
                if language in SUPPLEMENTS and date.tzinfo and now - date > timedelta(days=45):
                    continue
                if date.tzinfo is None or date > now + timedelta(minutes=5):
                    continue
                items.append({'topic': topic, 'title': title, 'source': name,
                              'url': url, 'publishedAt': timestamp(date)})
            except (TypeError, ValueError, OverflowError):
                continue
        if not items:
            raise ValueError('no valid entries')
    except (OSError, HTTPException, ValueError, ElementTree.ParseError) as error:
        print(f'{name}: {type(error).__name__}', file=sys.stderr)
        return []
    print(f'{name}: {len(items)} entries')
    return items
