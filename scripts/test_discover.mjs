import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';

const file = path => readFile(new URL('../' + path, import.meta.url), 'utf8');
const script = await file('discover/discover.js');
const labels = JSON.parse(await file('discover/languages.json'));
const ko = JSON.parse(await file('feeds/v1/latest.json'));
const base = 'https://raw.githubusercontent.com/Wayne-Kim/nbrowser-public/main/';

class Element extends EventTarget {
  children = [];
  classList = { remove: name => { if (this.className === name) this.className = ''; } };
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; }
  remove() { this.removed = true; }
  querySelector(selector) { return selector === ':checked' ? {value: 'all'} : new Element(); }
  querySelectorAll() { return [{value: 'science', nextElementSibling: new Element()}]; }
}

async function run(fetch, languages = ['ko-KR', 'en-US']) {
  const elements = {};
  const context = {
    document: {
      documentElement: {},
      querySelector: name => elements[name] ??= new Element(),
      createElement: () => new Element(),
    },
    fetch, navigator: {languages}, location: {search: ''}, Option: Element,
    URLSearchParams, URL, AbortController, setTimeout, clearTimeout,
  };
  await runInNewContext(script, context);
  return {context, elements};
}

test('retries invalid JSON and a failed edition on the matching branch without credentials', async () => {
  const calls = [];
  const {context, elements} = await run(async (url, options) => {
    assert.equal(options.credentials, 'omit');
    assert.equal(options.referrerPolicy, 'no-referrer');
    calls.push(url);
    if (url === 'languages.json') return new Response('<html>');
    if (url.startsWith('../')) return new Response(null, {status: 503});
    return Response.json(url.endsWith('languages.json') ? labels : ko);
  }, ['zz', 'ko_KR', 'en']);
  assert.deepEqual(calls, ['languages.json', base + 'discover/languages.json',
    '../feeds/v1/latest.json', base + 'feeds/v1/latest.json']);
  assert.equal(context.document.documentElement.lang, 'ko');
  assert.equal(elements['#feed'].children.length, ko.items.filter(i => i.topic === 'science').length);
});

test('two failed previews leave a usable text link without a stale illustration label', async () => {
  const article = ko.items.find(i => i.topic === 'science');
  const photo = '123456789abcdef123456789.jpg';
  const item = {...article, preview: {file: photo, source: 'generated'}};
  const {elements} = await run(async url => Response.json(url === 'languages.json' ? labels : {...ko, items:[item]}));
  const [row] = elements['#feed'].children;
  const [link] = row.children;
  const [picture, text] = link.children;
  const meta = text.children.at(-1);
  assert.equal(picture.src, '../feeds/v1/previews/' + photo);
  picture.dispatchEvent(new Event('error'));
  assert.equal(picture.src, base + 'feeds/v1/previews/' + photo);
  assert.ok(meta.textContent.includes(labels.ko.aiArt));
  assert.equal(row.className, 'featured');
  picture.dispatchEvent(new Event('error'));
  assert.ok(picture.removed);
  assert.ok(!meta.textContent.includes(labels.ko.aiArt));
  assert.equal(row.className, '');
  assert.equal(link.href, article.url);
  assert.equal(text.children.at(-2).textContent, article.title);
});

test('never prints another language when the primary page returns the wrong edition', async () => {
  const feed = {...ko, language: 'en'};
  const {elements} = await run(async url => Response.json(url === 'languages.json' ? labels : feed));
  assert.equal(elements['#feed'].children.length, 0);
  assert.equal(elements['#feed-status'].textContent, labels.ko.articleError);
});

test('a stale mixed edition on Pages is replaced by the Korean edition on main', async () => {
  const {elements} = await run(async url => {
    if (url === 'languages.json') return Response.json(labels);
    if (url === base + 'feeds/v1/latest.json') return Response.json(ko);
    return Response.json({...ko, language: undefined});
  });
  assert.ok(elements['#feed'].children.length);
});

test('a browser with partial month data uses a numeric date instead of M12', async () => {
  const {context} = await run(async url => Response.json(url === 'languages.json' ? labels : ko));
  for (const page of Object.values(labels)) {
    const value = context.dateFormatter(page.locale).format(new Date(2026, 11, 26));
    assert.doesNotMatch(value, /\bM12\b/);
  }
  class LimitedDates extends Intl.DateTimeFormat {
    formatToParts() { return [{type: 'month', value: 'M12'}]; }
  }
  context.Intl = { DateTimeFormat: LimitedDates };
  assert.equal(context.dateFormatter('az').resolvedOptions().month, '2-digit');
});
