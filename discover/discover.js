const list = document.querySelector('#feed');
const status = document.querySelector('#feed-status');
const topics = document.querySelector('fieldset');
const formatDate = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul' });
const topicLabels = new Map([
  ['technology', '기술'],
  ['science', '과학·우주'],
  ['games', '게임'],
  ['travel', '여행'],
  ['food', '요리'],
  ['culture', '문화·예술'],
  ['books', '책'],
  ['sports', '스포츠'],
  ['nature', '자연·환경'],
]);

function render(feed) {
  const topic = topics.querySelector(':checked').value;
  const items = feed.items.filter(item => topic === 'all' || item.topic === topic);
  const rows = items.map((item, index) => {
    const row = document.createElement('li');
    const link = document.createElement('a');
    const copy = document.createElement('div');
    const title = document.createElement('strong');
    const metadata = document.createElement('small');
    link.href = item.url;
    copy.className = 'article-copy';
    const topicLabel = topicLabels.get(item.topic);
    if (topicLabel) {
      const preview = document.createElement('img');
      preview.className = 'article-preview';
      preview.src = 'images/' + item.topic + '.jpg';
      preview.alt = '';
      preview.width = 768;
      preview.height = 512;
      preview.decoding = 'async';
      preview.loading = index === 0 ? 'eager' : 'lazy';
      if (index === 0) preview.fetchPriority = 'high';
      const category = document.createElement('span');
      category.className = 'article-topic';
      category.textContent = topicLabel;
      if (index === 0) row.className = 'featured';
      link.className = 'has-preview';
      link.append(preview);
      copy.append(category);
    }
    title.textContent = item.title;
    metadata.textContent = item.source + ' · ' + formatDate.format(new Date(item.publishedAt));
    copy.append(title, metadata);
    link.append(copy);
    row.append(link);
    return row;
  });
  list.replaceChildren(...rows);
  status.textContent = rows.length
    ? '갱신 ' + formatDate.format(new Date(feed.updatedAt))
    : '이 주제에 표시할 글이 없습니다.';
}

fetch('../feeds/v1/latest.json', { credentials: 'omit' })
  .then(response => {
    if (!response.ok) throw new Error('Feed request failed');
    return response.json();
  })
  .then(feed => {
    if (feed.version !== 1 || !Array.isArray(feed.items)) throw new Error('Invalid feed');
    feed.items = feed.items.filter(item => {
      if (typeof item?.url !== 'string') return false;
      try {
        const url = new URL(item.url);
        return url.protocol === 'https:' && !url.username && !url.password;
      } catch {
        return false;
      }
    });
    render(feed);
    topics.addEventListener('change', () => render(feed));
  })
  .catch(() => {
    status.textContent = '글을 불러오지 못했습니다. 페이지를 새로고침해 주세요.';
  });
