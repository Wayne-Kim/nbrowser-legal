function link(text, href) {
  const el = document.createElement('a');
  el.textContent = text;
  el.href = href;
  el.referrerPolicy = 'no-referrer';
  return el;
}

const list = document.querySelector('#credits');
fetch('../feeds/v1/credits.json', { credentials: 'omit' })
  .then(response => response.json())
  .then(credits => {
    for (const [name, credit] of Object.entries(credits)) {
      if (!/^[a-f0-9]{24}\.jpg$/.test(name) || !credit.source.startsWith('https://commons.wikimedia.org/wiki/File:')) continue;
      const item = document.createElement('li');
      item.id = name;
      const preview = new Image();
      preview.alt = '';
      preview.loading = 'lazy';
      preview.src = '../feeds/v1/previews/' + name;
      const details = document.createElement('div');
      const title = decodeURIComponent(credit.source.split('File:')[1]).replaceAll('_', ' ');
      details.append(link(title, credit.source), document.createElement('br'), credit.author, ' · ');
      details.append(credit.terms.startsWith('https://creativecommons.org/') ? link(credit.licence, credit.terms) : credit.licence);
      item.append(preview, details);
      list.append(item);
    }
    document.getElementById(location.hash.slice(1))?.scrollIntoView();
  }).catch(() => { list.textContent = 'Unable to load image credits.'; });
