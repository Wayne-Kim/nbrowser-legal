"""Resolve small, first-party thumbnails when publishing, never on a reader's device."""

import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from http.client import HTTPException, IncompleteRead
from io import BytesIO
from itertools import takewhile
from math import dist, sqrt
from pathlib import Path
from ssl import SSLCertVerificationError
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from bs4 import BeautifulSoup, ParserRejectedMarkup
from PIL import Image, ImageOps

# Additional image hosts used by the publishers. Never follow a page
# or image redirect to an arbitrary host on the build machine.
CDNS = {
    'cdn.gamemeca.com', 'cdn.hellodd.com', 'cdn.readersnews.com', 'cdn.travie.com',
    'cdn.aitimes.com', 'recipe1.ezmember.co.kr', 'static.toss.im',
    'static.greenpeace.org', 'www.greenpeace.org', 'www.greenkorea.org',
    'ichef.bbci.co.uk', 'th-thumbnailer.cdn-si-edu.com', 'media.esa.int',
    'assets.science.nasa.gov', 'cdn.arstechnica.net', 'i.guim.co.uk',
    'i0.wp.com', 'i1.wp.com', 'i2.wp.com', 'img.kr.news.samsung.com',
    'imgs.mongabay.com', 's26162.pcdn.co', 'xboxwire.thesourcemediaassets.com',
    'indomgb.s3.amazonaws.com', 'cdn.prod.www.spiegel.de', 's.france24.com',
    'i.blogs.es', 'media.loom-app.com', 'imgu.web.nhk', 'img.4gamers.com.tw',
    'img.technews.tw', 'img.ithome.com', 'img1.ithome.com', 'cdn8.futura-sciences.com',
    'wp-assets.orangepage.net', 'former-cdn.cinra.net', 'cdn2.tuoitre.vn',
    'trthaberstatic.cdn.wp.trt.com.tr', 'i.nefisyemektarifleri.com',
    'media.ixbt.com', 'images.stopgame.ru', 'newcdn.igromania.ru',
    'ynet-pic1.yit.co.il', 'ynet-pic2.yit.co.il',
    'asset.dr.dk', 'bi.im-g.pl', 'bilder.nrk.no', 'blogger.googleusercontent.com',
    'cdn-sw.spidersweb.pl', 'd16-a.sdn.cz', 'feeds.abplive.com', 'gfx.nrk.no', 'i.iinfo.cz',
    'image.digi.no', 'images.gizbot.com', 'images.sanoma-sndp.fi', 'images.tv9gujarati.com',
    'images.tv9hindi.com', 'images.tv9kannada.com', 'images.tv9marathi.com',
    'images.tv9telugu.com', 'imatges.vilaweb.cat', 'img-cdn.publive.online', 'img.hvg.hu',
    'img.img-cdn.yle.fi', 'img.rtvcdn.si', 'ip.index.hr', 'konto.chip.pl',
    'static.asianetnews.com', 'static.ukrinform.com',
    'wiserspace.sgp1.cdn.digitaloceanspaces.com', 'www.svtstatic.se',
    'api2.kojaro.com', 'api2.zoomit.ir', 'i.humnews.pk', 'static.digiato.com',
    *(f'img{n}.yna.co.kr' for n in range(10)),
}
MAX_HTML = 2 * 1024 * 1024
MAX_IMAGE = 8 * 1024 * 1024
FILE = re.compile(r'[0-9a-f]{24}\.jpg')
DECORATION = re.compile(
    r'(?:^|[\W_])(?:ads?|advertisement|avatar|author|banner|byline|comment|'
    r'default|favicon|gravatar|icon|logo|no[-_]?image|pixel|placeholder|profile|'
    r'related|reporter|share|sidebar|signature|social|spacer|sponsor|tracker)(?:[\W_]|$)', re.I)
ILLUSTRATIONS = Path(__file__).with_name('illustrations.json')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def allowed(url, hosts):
    try:
        parts = urlsplit(url)
        return (len(url) <= 4096 and parts.scheme == 'https' and parts.hostname in hosts
                and parts.username is None and parts.password is None
                and parts.port in (None, 443) and '\\' not in url)
    except ValueError:
        return False


def _download_once(url, limit, mime):
    request = Request(quote(url, safe=":/?&=%+;,!$'()*@[]~"),
                      headers={'User-Agent': 'NBrowser-Discover/1.0'})
    with build_opener(NoRedirect()).open(request, timeout=6) as response:
        content_type = response.headers.get_content_type()
        # GameMeca's CDN serves WebP photos as generic binary files.
        webp = (mime == 'image/' and content_type == 'application/octet-stream'
                and urlsplit(url).hostname == 'cdn.gamemeca.com' and urlsplit(url).path.endswith('.webp'))
        if response.status != 200 or not (content_type.startswith(mime) or webp):
            raise ValueError('unexpected response')
        data = response.read(limit + 1)
        if webp and not (data[:4] == b'RIFF' and data[8:12] == b'WEBP'):
            raise ValueError('expected WebP')
        if len(data) > limit:
            raise ValueError('response exceeds size limit')
        return data


def download(url, limit, mime):
    # One fresh connection for a transient failure. Keep certificate errors,
    # publisher rate limits, redirects and rejected content final.
    for attempt in range(2):
        try:
            return _download_once(url, limit, mime)
        except HTTPError as error:
            error.close()
            if attempt or error.code not in {502, 503, 504} or error.headers.get('Retry-After'):
                raise
        except URLError as error:
            if attempt or isinstance(error.reason, SSLCertVerificationError):
                raise
        except (TimeoutError, ConnectionError, IncompleteRead):
            if attempt:
                raise
        sleep(1)


def body_sources(root):
    for img in root.find_all('img'):
        if img.find_parent(['nav', 'aside', 'footer', 'template', 'noscript']) or img.has_attr('hidden'):
            continue
        # Skip non-content containers even if the actual file has an opaque name.
        parents = takewhile(lambda tag: tag is not root, img.parents)
        if any(DECORATION.search(' '.join(tag.get('class', [])) + ' ' + tag.get('id', ''))
               for tag in [img, *parents]):
            continue
        if any(re.fullmatch(r'\d{1,2}(px)?', img.get(k, '')) for k in ('width', 'height')):
            continue
        for attr in ('data-src', 'data-original', 'data-lazy-src', 'src'):
            yield img.get(attr)
        sources = [img]
        if img.parent.name == 'picture':
            sources.extend(img.parent.find_all('source'))
        for source in sources:
            srcset = source.get('data-srcset') or source.get('srcset', '')
            for part in reversed(srcset.split(',')):
                if part.strip():
                    yield part.split()[0]


def candidates(html, page, hosts):
    soup = BeautifulSoup(html, 'html.parser')
    og = [meta.get('content') for meta in soup.find_all('meta')
          if (meta.get('property') or meta.get('name') or '').strip().lower()
          in {'og:image', 'og:image:url', 'og:image:secure_url'}]
    # Stay inside the story. Never pick a recommendation from the page footer.
    root = (soup.select_one('.et_pb_post_content, .content-left .article') or
            soup.select_one('[itemprop="articleBody"], .story-news, .single_contents, '
                            '.markdown-body, .story-content, .entry-content, .post-content, .article-body, '
                            '#article-view-content-div, .article-veiw-body, .board_body .txt, #articleBody, #paragraph.post_content')
            or soup.select_one('article:not(.story-summary)') or soup.find('main'))
    # Several Korean publications link a 300px rendition in Open Graph.
    # Prefer the full size of that exact photo when the article provides it.
    originals = []
    for value in og:
        if value and root and urlsplit(page).hostname in {'www.travie.com', 'www.hellodd.com'}:
            large = re.sub(r'_v\d+(?=\.jpg$)', '', value.replace('/news/thumbnail/', '/news/photo/'))
            if large != value and root.find('img', src=large):
                originals.append(large)
        originals.append(value)
        # WordPress Photon exposes the original host and upload path. If the
        # resized OG image fails, try that same photo directly on this publisher.
        if urlsplit(page).hostname == 'bigganblog.org' and value:
            original = re.fullmatch(
                r'https://i[0-2]\.wp\.com/bigganblog\.org(/wp-content/uploads/[0-9]{4}/[0-9]{2}/[\w-]+\.(?:png|jpe?g|webp))(?:\?.*)?',
                value, re.I)
            if original:
                originals.append('https://bigganblog.org' + original[1])
    seen = set()
    for kind, values, limit in [('og', originals, 3), ('article', body_sources(root) if root else (), 5)]:
        count = 0
        for value in values:
            if not value:
                continue
            try:
                url = urljoin(page, value.strip()).split('#', 1)[0]
                path = unquote(urlsplit(url).path)
            except ValueError:
                continue
            # Odisha Reporter's publication name is part of its CDN path.
            # Keep rejecting author pictures and other reporter directories.
            if urlsplit(url).hostname == 'img-cdn.publive.online':
                path = path.replace('/odisha-reporter/media/media_files/', '/media_files/')
            if kind == 'og' and urlsplit(url).hostname == 'media.esa.int':
                path = path.replace('__social_share/', '/')
            if kind == 'og' and urlsplit(url).hostname == 'www.ign.com.cn':
                path = path.replace('/screenshot/default/', '/screenshot/')
            if (url in seen or not allowed(url, hosts) or DECORATION.search(path)
                    or '/wp-content/themes/' in path or '__frame_card/' in path
                    or path.lower().endswith(('.svg', '.ico'))):
                continue
            seen.add(url)
            yield kind, url
            count += 1
            if count == limit:
                break


def thumbnail(data):
    with Image.open(BytesIO(data), formats=('JPEG', 'PNG', 'WEBP', 'GIF', 'AVIF')) as image:
        w, h = image.size
        if w < 240 or h < 126 or not 0.5 <= w / h <= 3.2 or w * h > 24000000:
            raise ValueError('unsuitable dimensions')
        image.thumbnail((720, 720), Image.Resampling.LANCZOS)
        image = ImageOps.exif_transpose(image)
        if image.has_transparency_data:
            background = Image.new('RGB', image.size, 'white')
            background.paste(image, mask=image.convert('RGBA').getchannel('A'))
            image = background
        image = image.convert('RGB')
        if max(hi - lo for lo, hi in image.getextrema()) < 12:
            raise ValueError('blank image')
        output = BytesIO()
        image.save(output, 'JPEG', quality=79, optimize=True)
        return output.getvalue()


def filename(data):
    return sha256(data).hexdigest()[:24] + '.jpg'


def valid_file(folder, name):
    return (isinstance(name, str) and FILE.fullmatch(name)
            and (folder / name).is_file() and filename((folder / name).read_bytes()) == name)


def remember_if_distinct(samples, data):
    # A wire service may resize and recompress the same photo for an update.
    # Compare coarse RGB samples, allowing only a small RMS difference (4/255).
    with Image.open(BytesIO(data), formats=('JPEG',)) as image:
        sample = image.convert('RGB').resize((16, 16), Image.Resampling.BOX).tobytes()
    tolerance = 4 * sqrt(len(sample))
    if any(dist(sample, other) <= tolerance for other in samples):
        return False
    samples.append(sample)
    return True


def retire_photos(previous, items, folder):
    """Remove only publisher thumbnails retired by this successful feed update."""
    keep = {item.get('preview', {}).get('file') for item in items}
    keep.update(json.loads(ILLUSTRATIONS.read_text(encoding='utf-8')).values())
    for item in previous:
        preview = item.get('preview', {})
        name = preview.get('file')
        if (preview.get('source') in {'og', 'article'} and name not in keep
                and valid_file(folder, name)):
            (folder / name).unlink()


def register_illustration(items, folder, url, path):
    """Attach a reviewed illustration to one published article, never a topic."""
    item = next((entry for entry in items if entry['url'] == url), None)
    if not item:
        raise ValueError('The URL must match an article in the current feed.')
    if item.get('preview', {}).get('source') in {'og', 'article'}:
        raise ValueError('This article already has a publisher photo.')
    illustrations = json.loads(ILLUSTRATIONS.read_text(encoding='utf-8'))
    data = thumbnail(Path(path).read_bytes())
    name = filename(data)
    if (any(other != url and file == name for other, file in illustrations.items())
            or any(i['url'] != url and i.get('preview', {}).get('file') == name for i in items)):
        raise ValueError('This image already belongs to another article.')
    folder.mkdir(exist_ok=True, parents=True)
    (folder / name).write_bytes(data)
    illustrations[url] = name
    temporary = ILLUSTRATIONS.with_suffix('.tmp')
    temporary.write_text(json.dumps(illustrations, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(ILLUSTRATIONS)


def add_previews(items, previous, folder, hosts, pages=None):
    folder.mkdir(exist_ok=True, parents=True)
    originals = {i['url']: i['preview'] for i in previous if i.get('preview')}
    illustrations = json.loads(ILLUSTRATIONS.read_text(encoding='utf-8'))
    samples = []

    def reuse(name):
        return valid_file(folder, name) and remember_if_distinct(samples, (folder / name).read_bytes())

    pending = []
    for item in items:
        item.pop('preview', None)
        cached = originals.get(item['url'])
        if cached and cached.get('source') == 'og' and reuse(cached.get('file')):
            item['preview'] = cached
        elif allowed(item['url'], hosts):
            pending.append(item)

    # Keep publication within the existing workflow timeout, even on an outage.
    deadline = monotonic() + 360

    def inspect(item):
        try:
            if monotonic() < deadline:
                html = (pages or {}).get(item['url']) or download(item['url'], MAX_HTML, 'text/html')
                return list(candidates(html, item['url'], hosts | CDNS))
        except (OSError, HTTPException, ValueError, ParserRejectedMarkup, RecursionError):
            pass
        return []

    with ThreadPoolExecutor(max_workers=5) as pool:
        options = list(pool.map(inspect, pending))
        # Reject a site's default sharing card on every article, including the first.
        occurrences = Counter(url for choices in options for kind, url in choices if kind == 'og')

        def fetch_image(url):
            if monotonic() < deadline:
                try:
                    return thumbnail(download(url, MAX_IMAGE, 'image/'))
                except (OSError, HTTPException, ValueError, SyntaxError, Image.DecompressionBombError):
                    pass
            return None

        # Try one candidate per article at a time. Commit in feed order so two
        # different URLs for the same photo cannot race and fill two cards.
        queues = [[(kind, url) for kind, url in choices if occurrences[url] < 2]
                  for choices in options]
        while monotonic() < deadline:
            batch = [(item, *q.pop(0)) for item, q in zip(pending, queues)
                     if q and 'preview' not in item]
            if not batch:
                break
            results = pool.map(fetch_image, (url for _, _, url in batch))
            for (item, kind, _), data in zip(batch, results):
                if not data or not remember_if_distinct(samples, data):
                    continue
                name = filename(data)
                (folder / name).write_bytes(data)
                item['preview'] = {'file': name, 'source': kind}

    for item in pending:
        if 'preview' in item:
            continue
        cached = originals.get(item['url'], {})
        if cached.get('source') == 'article' and reuse(cached.get('file')):
            item['preview'] = cached
        else:
            # Editorial illustrations are approved for one exact article only.
            name = illustrations.get(item['url'])
            if not reuse(name):
                continue
            item['preview'] = {'file': name, 'source': 'generated'}
    print('Previews:', dict(Counter(i.get('preview', {}).get('source', 'none') for i in items)))
