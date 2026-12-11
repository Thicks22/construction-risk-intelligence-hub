'use strict';

(async () => {
  const search = document.getElementById('video-search');
  const category = document.getElementById('video-category');
  const count = document.getElementById('video-count');
  const results = document.getElementById('video-results');
  const topic = new URLSearchParams(location.search).get('topic');
  const normalize = value => value.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

  function element(tag, text, className) {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  async function readCatalog(path) {
    const response = await fetch(path);
    if (!response.ok) throw new Error('Catalog unavailable');
    return response.json();
  }

  let videos;
  try {
    videos = await readCatalog('safety-videos.json');
  } catch {
    count.textContent = 'The video directory could not load. Refresh to try again.';
    return;
  }
  const talks = await readCatalog('toolbox-talks.json').catch(() => []);
  const talkTitles = new Map(talks.map(talk => [talk.id, talk.title]));
  let activeTopic = videos.some(video => video.talkIds.includes(topic)) ? topic : null;

  for (const name of [...new Set(videos.map(video => video.category))].sort()) {
    category.add(new Option(name, name));
  }
  videos.sort((a, b) => a.title.localeCompare(b.title));
  const index = videos.map(video => ({
    video,
    text: normalize([video.title, video.description, video.equipment, video.category, ...video.keywords].join(' '))
  }));

  function card(video) {
    const article = element('article', '', 'story');
    article.id = video.id;
    const meta = [video.category, video.publisher, video.runtime].filter(Boolean).join(' · ');
    article.append(element('h3', video.title), element('p', meta, 'meta'), element('p', video.description));
    if (video.equipment) article.append(element('p', 'Equipment shown: ' + video.equipment, 'meta'));

    const watch = element('a', video.startTime ? 'Watch video at ' + video.startTime : 'Watch video');
    watch.href = video.url;
    watch.setAttribute('aria-label', watch.textContent + ': ' + video.title);
    const actions = element('p', '');
    actions.append(watch);
    for (const id of video.talkIds.filter(id => talkTitles.has(id))) {
      const link = element('a', talkTitles.get(id));
      link.href = 'toolbox-talks.html#' + encodeURIComponent(id);
      link.setAttribute('aria-label', 'Toolbox talk: ' + talkTitles.get(id));
      actions.append(' · ', link);
    }
    article.append(actions);
    return article;
  }

  function render() {
    const words = normalize(search.value).split(' ').filter(Boolean);
    const matches = index.filter(({video, text}) =>
      (!activeTopic || video.talkIds.includes(activeTopic)) &&
      (!category.value || video.category === category.value) &&
      words.every(word => text.includes(word))
    );
    const topicTitle = talkTitles.get(activeTopic);
    count.textContent = matches.length + (matches.length === 1 ? ' video' : ' videos') +
      (topicTitle ? ' for ' + topicTitle : '');
    results.replaceChildren(...matches.map(({video}) => card(video)));
    if (!matches.length) results.append(element('p', 'No videos match. Try another search or clear the filters.'));
  }

  search.addEventListener('input', render);
  category.addEventListener('change', render);
  document.getElementById('video-clear').addEventListener('click', () => {
    search.value = '';
    category.value = '';
    if (activeTopic) {
      activeTopic = null;
      history.replaceState(null, '', location.pathname);
    }
    render();
    search.focus();
  });
  render();
})();
