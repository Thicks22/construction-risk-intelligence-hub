'use strict';

(async () => {
  const search = document.getElementById('talk-search');
  const category = document.getElementById('talk-category');
  const sort = document.getElementById('talk-sort');
  const results = document.getElementById('talk-results');
  const count = document.getElementById('talk-count');
  const element = (tag,text,className) => {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const normalize = value => value.toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  let talks;
  try {
    const response = await fetch('toolbox-talks.json');
    if (!response.ok) throw new Error('Directory unavailable');
    talks = await response.json();
  } catch {
    count.textContent = 'The toolbox talks directory could not load. Refresh to try again.';
    return;
  }
  const videoTopics = new Set();
  try {
    const response = await fetch('safety-videos.json');
    if (response.ok) {
      const videos = await response.json();
      for (const video of videos) {
        for (const id of video.talkIds) videoTopics.add(id);
      }
    }
  } catch {
    // The talks directory can still render when the video catalog is unavailable.
  }
  for (const name of [...new Set(talks.map(talk => talk.category))].sort()) {
    category.add(new Option(name,name));
  }
  const index = talks.map(talk => ({
    talk, text:normalize([talk.title,talk.description,talk.category,...talk.keywords].join(' '))
  }));
  function card(talk) {
    const article = element('article','','story');
    article.id = talk.id;
    article.append(element('h3',talk.title),element('p',talk.category,'meta'),element('p',talk.description));
    if (!talk.resources.length) {
      article.append(element('p','Talk needed','meta'));
    } else {
      const resources = element('ul','');
      for (const resource of talk.resources) {
        const item = element('li','');
        const label = [resource.title || 'Open talk',resource.format].filter(Boolean).join(' · ');
        const anchor = element('a',label);
        anchor.href = resource.url;
        item.append(anchor,element('span',' · ' + resource.publisher + (resource.related ? ' · Related resource' : ''),'meta'));
        resources.append(item);
      }
      article.append(resources);
    }
    if (videoTopics.has(talk.id)) {
      const related = element('p','');
      const link = element('a','Related videos');
      link.href = 'safety-videos.html?topic=' + encodeURIComponent(talk.id);
      link.setAttribute('aria-label','Related videos: ' + talk.title);
      related.append(link);
      article.append(related);
    }
    return article;
  }
  function render() {
    const words = normalize(search.value).split(' ').filter(Boolean);
    const matches = index.filter(entry => (!category.value || entry.talk.category === category.value) &&
      words.every(word => entry.text.includes(word)));
    matches.sort((a,b) => sort.value === 'az' ? a.talk.title.localeCompare(b.talk.title) :
      b.talk.title.localeCompare(a.talk.title));
    count.textContent = matches.length + (matches.length === 1 ? ' topic' : ' topics');
    results.replaceChildren(...matches.map(entry => card(entry.talk)));
    if (!matches.length) results.append(element('p','No topics match. Try a different search or clear the filters.'));
  }
  search.addEventListener('input',render);
  category.addEventListener('change',render);
  sort.addEventListener('change',render);
  document.getElementById('talk-clear').addEventListener('click',() => {
    search.value = '';
    category.value = '';
    sort.value = 'az';
    render();
    search.focus();
  });
  render();
  const target = document.getElementById(location.hash.slice(1));
  if (target && results.contains(target)) target.scrollIntoView();
})();
