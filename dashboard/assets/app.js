// Builds the sidebar from registry.js and marks the current page as active.
// Each page sets data-root on <body> so links work from any folder depth.

function buildSidebar() {
  const sidebar = document.getElementById('sidebar');
  const root = document.body.dataset.root || '';
  const currentPage = document.body.dataset.page || '';

  const home = document.createElement('a');
  home.className = 'sidebar-home';
  home.href = root + 'index.html';
  home.textContent = 'Commerce Toolbox';
  sidebar.append(home);

  for (const category of window.TOOLBOX_REGISTRY) {
    const section = document.createElement('section');
    section.className = 'sidebar-category';

    const heading = document.createElement('h2');
    heading.textContent = category.label;
    section.append(heading);

    const list = document.createElement('ul');
    for (const script of category.scripts) {
      const link = document.createElement('a');
      link.href = root + script.page;
      link.textContent = script.title;
      if (script.page === currentPage) {
        link.classList.add('active');
        link.setAttribute('aria-current', 'page');
      }
      const item = document.createElement('li');
      item.append(link);
      list.append(item);
    }
    section.append(list);
    sidebar.append(section);
  }
}

function buildScriptIndex() {
  const index = document.getElementById('script-index');
  if (!index) return;

  for (const category of window.TOOLBOX_REGISTRY) {
    const heading = document.createElement('h2');
    heading.textContent = category.label;
    index.append(heading);

    const list = document.createElement('ul');
    list.className = 'script-cards';
    for (const script of category.scripts) {
      const card = document.createElement('li');
      const link = document.createElement('a');
      link.href = script.page;
      link.textContent = script.title;
      const summary = document.createElement('p');
      summary.textContent = script.summary;
      card.append(link, summary);
      list.append(card);
    }
    index.append(list);
  }
}

buildSidebar();
buildScriptIndex();
