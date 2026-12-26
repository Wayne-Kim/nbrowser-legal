const list = document.querySelector('#feed');
const status = document.querySelector('#feed-status');
const topics = document.querySelector('fieldset');
const edition = document.querySelector('#edition');
const languages = new URLSearchParams(location.search).get('lang');
const backup = 'https://raw.githubusercontent.com/Wayne-Kim/nbrowser-public/main/';

// Show every selected topic once before adding the next story from a wire.
function mixTopics(items) {
  const counts = new Map();
  const rounds = [];
  for (const item of items) {
    const index = counts.get(item.topic) || 0;
    (rounds[index] ??= []).push(item);
    counts.set(item.topic, index + 1);
  }
  return rounds.flat();
}

function dateFormatter(locale) {
  const numeric = { year: 'numeric', month: '2-digit', day: '2-digit' };
  // Browsers built with a smaller locale database can emit CLDR placeholders
  // such as "M12" instead of a month name. Avoid switching the reader's language.
  if (!Intl.DateTimeFormat.supportedLocalesOf(locale).length)
    return new Intl.DateTimeFormat('en-CA', numeric);
  const medium = new Intl.DateTimeFormat(locale, { dateStyle: 'medium' });
  const parts = medium.formatToParts(new Date(2026, 11, 26));
  return parts.some(p => p.type === 'month' && /^M\d{1,2}$/.test(p.value))
    ? new Intl.DateTimeFormat(locale, numeric)
    : medium;
}

function render(feed, labels) {
  const formatDate = dateFormatter(labels.locale);
  const topic = topics.querySelector(':checked').value;
  const items = topic === 'all' ? mixTopics(feed.items) : feed.items.filter(item => item.topic === topic);
  const rows = items.map((item, index) => {
    const row = document.createElement('li');
    const link = document.createElement('a');
    const copy = document.createElement('div');
    const title = document.createElement('strong');
    const metadata = document.createElement('small');
    link.href = item.url;
    link.referrerPolicy = 'no-referrer';
    copy.className = 'article-copy';
    const topicLabel = labels[item.topic];
    const file = item.preview?.file;
    const details = item.source + (item.publishedAt ? ' · ' + formatDate.format(new Date(item.publishedAt)) : '');
    metadata.textContent = details;
    if (typeof file === 'string' && /^[a-f0-9]{24}\.jpg$/.test(file) &&
        ['og', 'article', 'generated'].includes(item.preview.source)) {
      const preview = document.createElement('img');
      preview.className = 'article-preview';
      preview.referrerPolicy = 'no-referrer';
      preview.addEventListener('error', () => {
        preview.addEventListener('error', () => {
          preview.remove();
          metadata.textContent = details;
          row.classList.remove('featured');
          link.classList.remove('has-preview');
        }, { once: true });
        preview.src = backup + 'feeds/v1/previews/' + file;
      }, { once: true });
      preview.alt = '';
      preview.width = 768;
      preview.height = 512;
      preview.decoding = 'async';
      preview.loading = index === 0 ? 'eager' : 'lazy';
      if (item.preview.source === 'generated') metadata.textContent += ' · ' + labels.aiArt;
      if (index === 0) preview.fetchPriority = 'high';
      preview.src = '../feeds/v1/previews/' + file;
      if (index === 0) row.className = 'featured';
      link.className = 'has-preview';
      link.append(preview);
    }
    if (topicLabel) {
      const category = document.createElement('span');
      category.className = 'article-topic';
      category.textContent = topicLabel;
      copy.append(category);
    }
    title.textContent = item.title;
    copy.append(title, metadata);
    link.append(copy);
    row.append(link);
    return row;
  });
  list.replaceChildren(...rows);
  status.textContent = rows.length
    ? labels.updated.replace('{0}', formatDate.format(new Date(feed.updatedAt)))
    : labels.noArticles;
}

async function readJSON(url, language) {
  // Retry the exact edition on main, including during a Pages deployment.
  for (const path of [url, new URL(url, backup + 'discover/').href]) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 6000);
    try {
      const response = await fetch(path, {
        credentials: 'omit', referrerPolicy: 'no-referrer', signal: controller.signal,
      });
      if (!response.ok) continue;
      const data = await response.json();
      if (!language) {
        if (data?.ko && data?.en) return data;
      } else if (data?.version === 1 && data.language === language &&
                 Array.isArray(data.items) && data.items.length) {
        return data;
      }
    } catch {
      // A proxy can return HTML instead of the feed.
    } finally {
      clearTimeout(timer);
    }
  }
  throw new Error('Download failed');
}

// Keep the browser's ordered language preferences and writing systems in sync
// with the app. Both Portuguese variants share a single reading edition.
function chooseLanguage(catalog) {
  const aliases = { no: 'nb', tl: 'fil', iw: 'he', in: 'id', ji: 'yi', cmn: 'zh', jw: 'jv' };
  const scripts = {
    pa: 'guru', uz: 'latn', sd: 'arab', az: 'latn', mn: 'cyrl',
    ku: 'latn', ha: 'latn', ug: 'arab', kk: 'cyrl', tg: 'cyrl',
  };
  for (const tag of [languages, ...(navigator.languages || [navigator.language])]) {
    if (!tag) continue;
    const [first, ...parts] = tag.trim().toLowerCase().replaceAll('_', '-').split(/-[a-z0-9]-/)[0].split('-');
    let code = Object.hasOwn(aliases, first) ? aliases[first] : first;
    const script = parts.find(p => /^[a-z]{4}$/.test(p));
    const region = parts.find(p => p.length === 2);
    if (script && Object.hasOwn(scripts, code) && scripts[code] !== script) continue;
    if (!script && ['pa-pk','sd-in','az-ir','mn-cn','uz-af'].includes(code + '-' + region)) continue;
    if (code === 'zh' || code === 'yue') {
      const traditional = script === 'hant' || (script !== 'hans' &&
        (code === 'yue' || ['tw','hk','mo'].includes(region)));
      code = traditional ? 'zh-Hant' : 'zh-Hans';
    } else if (code === 'sr') {
      if (script && !['latn','cyrl'].includes(script)) continue;
      if (script === 'latn' || (!script && region === 'me')) code = 'sr-Latn';
    }
    if (Object.hasOwn(catalog, code)) return code;
  }
  return 'en';
}

async function start() {
  const catalog = await readJSON('languages.json');
  const language = chooseLanguage(catalog);
  const labels = catalog[language];
  document.documentElement.lang = labels.locale;
  document.documentElement.dir = ['ar','fa','he','ur','ps','sd','yi','ug'].includes(language) ? 'rtl' : 'ltr';
  if (language !== 'ko') document.title = labels.discover + ' | NBrowser';
  document.querySelector('h1').textContent = labels.heading || labels.discover;
  const introduction = document.querySelector('main > p');
  introduction.textContent = labels.intro || '';
  introduction.hidden = !labels.intro;
  document.querySelector('meta[name="description"]').content = labels.intro || labels.interests;
  topics.querySelector('legend').textContent = labels.interests;
  for (const input of topics.querySelectorAll('input')) {
    input.nextElementSibling.textContent = labels[input.value];
  }
  document.querySelector('#support').textContent = labels.support;
  document.querySelector('footer a').textContent = labels.privacy;
  status.textContent = labels.loadingArticles;
  edition.ariaLabel = labels.language;
  edition.replaceChildren(...Object.entries(catalog).map(([code, page]) => {
    const option = new Option(page.name, code, false, code === language);
    option.lang = page.locale;
    return option;
  }));
  edition.addEventListener('change', () => {
    const url = new URL(location.href);
    url.searchParams.set('lang', edition.value);
    location.assign(url.href);
  });
  try {
    const path = language === 'ko' ? 'latest.json' : 'latest.' + language + '.json';
    const feed = await readJSON('../feeds/v1/' + path, language);
    const categories = new Set([...topics.querySelectorAll('input')].map(input => input.value));
    categories.delete('all');
    feed.items = feed.items.filter(item => {
      if (typeof item?.url !== 'string' || typeof item.title !== 'string' || !categories.has(item.topic)) return false;
      if (language === 'ko' && !/[가-힣].*[가-힣]/.test(item.title)) return false;
      if (language === 'en' && (/[가-힣]/.test(item.title) || !/[a-z]/i.test(item.title))) return false;
      try {
        const url = new URL(item.url);
        if (url.protocol !== 'https:' || url.username || url.password) return false;
        if (item.publishedAt !== null) return true;
        if (language === 'ko' || language === 'en') return false;
        const wiki = {nb: 'no', fil: 'tl'}[language] || language.split('-')[0];
        const section = {'zh-Hans': 'zh-hans', 'zh-Hant': 'zh-hant', sr: 'sr-ec', 'sr-Latn': 'sr-el'}[language] || 'wiki';
        return url.host === wiki + '.wikipedia.org' && url.pathname.startsWith('/' + section + '/');
      } catch {
        return false;
      }
    });
    if (feed.items.some(item => !item.publishedAt && item.preview)) {
      const credits = document.createElement('a');
      credits.href = 'credits.html';
      credits.textContent = 'Wikimedia Commons · CC';
      document.querySelector('footer').append(credits);
    }
    render(feed, labels);
    topics.addEventListener('change', () => render(feed, labels));
  } catch {
    status.textContent = labels.articleError;
  }
}
start().catch(() => {
  status.textContent = '목록을 불러오지 못했습니다. / Unable to load articles.';
});
