(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const icons = {
    home: 'M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
    download: 'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
    cpu: 'M5 7q0-2 2-2h10q2 0 2 2v10q0 2-2 2H7q-2 0-2-2ZM9 9h6v6H9ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
    message: 'M21 13a6 6 0 0 1-6 6H9l-6 3 1.5-5A8 8 0 0 1 3 12v-1a8 8 0 0 1 8-8h2a8 8 0 0 1 8 8Z',
    history: 'M3 4v5h5M3 9a9 9 0 1 1 .6 7m8.4-9v5l3 2',
    user: 'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21a8 6 0 0 1 16 0Z',
    folder: 'M2 7q0-2 2-2h5l3 3h8q2 0 2 2v8q0 2-2 2H4q-2 0-2-2Z',
    palette: 'M12 3a9 9 0 1 0 0 18c5 0-1.7-6 4-6h1a4 4 0 0 0 4-4c0-4-4-8-9-8ZM7 12h.5M9 8h.5M13 7h.5M16 10h.5',
    shield: 'M12 2 3.5 6v6c0 5 5 8 8.5 10 3.5-2 8.5-5 8.5-10V6Z M8.5 12l2.4 2.4 4.6-5',
    keyboard: 'M2 7q0-2 2-2h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2ZM6 9h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M6 12h.1m3.9 0h.1m3.9 0h.1m3.9 0h.1M8 15h8',
    life: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M9 9a3.1 3.1 0 1 1 5 2.4c-1.1.9-2 1.2-2 2.6m0 3v.1',
    spark: 'm10 4 2.3 6L18 12l-5.7 2L10 21l-2.4-7L2 12l5.6-2ZM19 2v6m-3-3h6m-2 12v4m-2-2h4',
    box: 'm3 7 9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
    search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
    globe: 'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 1 1 19 0M12 2.5c-5.1 5-5.1 14 0 19 5.1-5 5.1-14 0-19ZM3 12h18',
    book: 'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
    terminal: 'm4 5 7 7-7 7m9-1h8', play: 'M6 4q0-1 1-.5l13 8q.8.5 0 1l-13 8Q6 21 6 20Z',
    right: 'm9 6 6 6-6 6', left: 'm15 6-6 6 6 6', down: 'm6 9 6 6 6-6',
    arrow: 'M4 12h16m-7-7 7 7-7 7', enter: 'M20 5v10H5m5-5-5 5 5 5',
    copy: 'M8 10q0-2 2-2h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2ZM15 5V4q0-1-1-1H5Q3 3 3 5v9q0 1 1 1h1',
    menu: 'M3 6h18M3 12h18M3 18h18', close: 'M5 5l14 14M19 5 5 19',
    reset: 'M3 4v5h5M3 9a9 9 0 1 1 .6 7',
  };
  const icon = name => `<svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${icons[name]}"/></svg>`;
  const params = new URLSearchParams(location.search);
  const lang = params.get('lang') === 'en' ? 1 : 0;
  const t = (es, en) => lang ? en : es;
  const normalize = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim();
  const matches = (text, term) => normalize(term).split(/\s+/).every(word => normalize(text).includes(word));

  // Keep the selected language and lesson in links, including on file://.
  document.documentElement.lang = t('es-MX', 'en');
  if (lang) {
    all('[data-en]').forEach(el => el.textContent = el.dataset.en);
    all('[data-label]').forEach(el => el.setAttribute('aria-label', el.dataset.label));
    $('#query').placeholder = 'Search for a task or command';
    $('#filter').placeholder = 'Find a command or task';
  }
  $('#lang-code').textContent = t('ES', 'EN');
  $('.language select').value = t('es', 'en');
  $('.language select').onchange = event => {
    const url = new URL(location.href);
    url.searchParams.set('lang', event.target.value);
    location.assign(url);
  };

  const sections = [
    ['inicio', 'home', 'Introducción', 'Introduction'],
    ...lessons.map(({id, symbol, title}) => [id, symbol, ...title]),
    ['comandos', 'terminal', 'Comandos', 'Commands'],
    ['simulador', 'play', 'Simulador', 'Simulator'],
  ];
  const labels = {
    inicio: t('Primeros pasos', 'Getting started'),
    historial: t('Usar PatchDawn', 'Using PatchDawn'),
    atajos: t('Recursos', 'Resources'),
  };
  const navLink = ([id, symbol, es, en]) =>
    `<a href="#${id}" data-icon="${symbol}">${t(es, en)}</a>`;
  $('#sidebar nav').innerHTML = `<div class="mobile-links">${sections.slice(-2).map(navLink).join('')}</div>` +
    sections.slice(0, -2).map(item => (labels[item[0]] ? `<h2>${labels[item[0]]}</h2>` : '') + navLink(item)).join('');
  all('[data-icon]').forEach(el => el.insertAdjacentHTML('afterbegin', icon(el.dataset.icon)));

  const menu = $('.menu');
  function toggleMenu(show) {
    menu.setAttribute('aria-expanded', show);
    menu.setAttribute('aria-label', show ? t('Cerrar navegación', 'Close navigation') : t('Abrir navegación', 'Open navigation'));
    menu.innerHTML = icon(show ? 'close' : 'menu');
    $('#shade').hidden = !show;
    $('#sidebar').classList.toggle('open', show);
    $('main').inert = show;
    if (show) $('#sidebar a').focus();
  }
  menu.onclick = () => toggleMenu($('#shade').hidden);
  $('#shade').onclick = () => { toggleMenu(false); menu.focus(); };
  matchMedia('(max-width: 1000px)').addEventListener('change', () => toggleMenu(false));

  let toastTimer;
  async function copy(text) {
    let success = false;
    try {
      await navigator.clipboard.writeText(text);
      success = true;
    } catch {
      const field = document.createElement('textarea');
      field.value = text;
      const active = document.activeElement;
      document.body.append(field);
      field.select();
      try { success = document.execCommand('copy'); } catch { /* Manual copy below. */ }
      field.remove();
      active.focus();
    }
    if (!success) return window.prompt(t('Copia el texto', 'Copy this text'), text);
    const toast = $('.toast');
    toast.textContent = t('Copiado al portapapeles', 'Copied to clipboard');
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toast.hidden = true, 2000);
  }
  const copyButton = () => `<button class="icon-button" data-copy aria-label="${t('Copiar ejemplo', 'Copy example')}">${icon('copy')}</button>`;
  document.addEventListener('click', event => {
    const button = event.target.closest('[data-copy]');
    if (button) copy(button.parentElement.querySelector('code').textContent);
    if (event.target.closest('a') && !$('#shade').hidden) toggleMenu(false);
  });

  const slides = [
    ['pd', t('Abrir PatchDawn','Open PatchDawn'),
      `<b>~</b> % pd<br><br><b>∞ PatchDawn</b> &nbsp;v8.0.0<br><em>[C]</em> &nbsp;Companion<br><em>[F]</em> &nbsp;Choose project in Finder<br><br>Project <b>›</b> <i></i>`],
    ['/setup', t('Conectar el modelo', 'Connect a model'),
      'Project <b>›</b> C<br><br><b>› /setup</b><br><em>1</em> &nbsp;LM Studio<br><em>2</em> &nbsp;Ollama<br><br><b>›</b> <i></i>'],
    ['/chats pizza', t('Encontrar un chat', 'Find a chat'),
      `<b>› /chats pizza</b><br><br><em>Companion</em><br>› &nbsp;${t('Pizza casera','Homemade pizza')}<br>&nbsp;&nbsp; ${t('Pizza para seis','Pizza for six')}<br><br><em>↑ ↓</em> &nbsp;Enter &nbsp;Esc`],
  ];
  function demo(index) {
    const [value, title, lines] = slides[index];
    $('#screen').innerHTML = lines;
    $('#slide-title').textContent = `${index+1} / ${slides.length} · ${title}`;
    $('#copy-demo').onclick = () => copy(value);
    all('.pager button').forEach((button, i) => {
      button.onclick = () => demo((index + (i ? 1 : -1) + slides.length) % slides.length);
    });
  }
  demo(0);
  // Render only authored lesson text as markup. Search terms and practice answers
  // are never parsed as HTML.
  const inline = text => text.replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>');
  const block = value => {
    if (typeof value === 'string') return `<div class="snippet"><code>${value}</code>${copyButton()}</div>`;
    const content = inline(value[lang]);
    return content.startsWith('## ') ? `<h2>${content.slice(3)}</h2>` : `<p>${content}</p>`;
  };
  function showLesson(lesson) {
    const next = sections[sections.findIndex(item => item[0] === lesson.id) + 1];
    $('#lesson').innerHTML = `<h1>${lesson.title[lang]}</h1>` + lesson.blocks.map(block).join('');
    $('.next').innerHTML = `<a class="inline" href="#${next[0]}">${t('Siguiente', 'Next')} · ${next[2 + lang]} ${icon('arrow')}</a>`;
  }

  const commands = commandGroups.flatMap(group => group.entries);
  const commandRow = ([name, example, es, en, companion]) => `
    <div class="command">
      <div><b>${name}</b>${companion ? '' : `<small>${t('Proyecto', 'Project')}</small>`}
        <p>${t(es,en)}</p></div>
      <div class="snippet"><code>${example}</code>${copyButton()}</div>
    </div>`;
  $('#quick').innerHTML = ['/chats','/history','/theme','/setup'].map(name =>
    commandRow(commands.find(cmd => cmd[0] === name))).join('');
  const filter = $('#filter'), group = $('#group');
  group.add(new Option(t('Todas las categorías','All categories'), ''));
  group.add(new Option(t('Solo Companion', 'Companion only'), 'companion'));
  commandGroups.forEach(({title}, i) => group.add(new Option(title[lang], i)));
  function filterCommands() {
    let count = 0;
    const term = normalize(filter.value);
    const exact = commands.some(([name]) => name === term);
    $('#results').innerHTML = commandGroups.map(({title, entries}, index) => {
      if (group.value && group.value !== 'companion' && +group.value !== index) return '';
      const filtered = entries.filter(entry => {
        if (group.value === 'companion' && !entry[4]) return false;
        return exact ? entry[0] === term : matches(entry.slice(0, 4).join(' '), term);
      });
      count += filtered.length;
      return filtered.length ? `<h2>${title[lang]}</h2>${filtered.map(commandRow).join('')}` : '';
    }).join('');
    $('#count').textContent = count
      ? t(`${count} de ${commands.length} comandos`, `${count} of ${commands.length} commands`)
      : t('Sin resultados. Prueba con “chat” o cambia la categoría.', 'No results. Try “chat” or change the category.');
  }
  filter.oninput = group.onchange = filterCommands;

  const dialog = $('dialog'), query = $('#query');
  const index = sections.slice(1).map(([id, symbol, es, en]) => {
    const lesson = lessons.find(item => item.id === id);
    const terms = lesson ? lesson.blocks.flat().join(' ') : '';
    return {label: t(es, en), terms: [es, en, terms].join(' '), symbol, id};
  }).concat(commands.map(([name, example, es, en]) => ({
    label: name, terms: [example, es, en].join(' '), symbol: 'terminal',
    description: t(es, en), id: 'comandos/' + name.slice(1)
  })));
  function searchGuide() {
    const key = normalize(query.value);
    const score = item => {
      const name = normalize(item.label).replace(/^\//, '');
      const term = key.replace(/^\//, '');
      return name === term ? 0 : name.startsWith(term) ? 1 : 2;
    };
    const found = index.filter(item => matches(item.label + ' ' + item.terms, key))
      .sort((a,b) => score(a) - score(b));
    $('#matches').innerHTML = found.map(({label, symbol, id, description}) =>
      `<a href="#${id}">${icon(symbol)}<span>${label}${description ? `<small>${description}</small>` : ''}</span>${icon('right')}</a>`
    ).join('') || `<p>${t('Sin resultados. Prueba con “modelo” o “pizza”.', 'No results. Try “model” or “pizza”.')}</p>`;
    $('#matches').scrollTop = 0;
  }
  query.oninput = searchGuide;
  $('.search').onclick = () => {
    toggleMenu(false);
    query.value = '';
    searchGuide();
    dialog.showModal();
    query.focus();
  };
  $('dialog button').onclick = () => dialog.close();
  dialog.onclick = event => {
    if (event.target.closest('a')) dialog.close();
    if (event.target === dialog) {
      const box = dialog.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right ||
          event.clientY < box.top || event.clientY > box.bottom) dialog.close();
    }
  };
  dialog.onkeydown = event => {
    const links = all('#matches a');
    if (event.key === 'Enter' && event.target === query) {
      event.preventDefault();
      links[0]?.click();
      return;
    }
    if (!['ArrowDown','ArrowUp'].includes(event.key)) return;
    event.preventDefault();
    const pos = links.indexOf(document.activeElement);
    const next = pos + (event.key === 'ArrowDown' ? 1 : -1);
    (links[next] || query).focus();
  };
  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      if (!dialog.open) $('.search').click();
      else query.select();
    }
    if (event.key === 'Escape' && !$('#shade').hidden) $('#shade').click();
  });

  const planet = t('planeta', 'planet');
  const practice = [
    ['~ %', 'pd', t('Abre PatchDawn desde Terminal. Escribe `pd` y pulsa Enter.', 'Launch PatchDawn from Terminal. Type `pd` and press Enter.'),
      '∞ PatchDawn   [C] Companion   [F] Finder'],
    ['Project ›', 'C', t('Elige `C` para conversar sin abrir una carpeta.', 'Choose `C` to chat without opening a folder.'),
      'Companion'],
    ['›', t('¿Qué planeta tiene anillos?', 'Which planet has rings?'),
      t('El modelo ya está conectado en esta práctica. Pregunta «¿Qué planeta tiene anillos?» y pulsa Enter.', 'The demo model is already connected. Ask “Which planet has rings?” and press Enter.'),
      t('Saturno es famoso por sus anillos de hielo y roca.', 'Saturn is famous for its rings of ice and rock.')],
    ['›', '/rename Saturn', t('Guarda un título para la conversación con `/rename Saturn`.', 'Name the conversation with `/rename Saturn`.'), 'Saturn'],
    ['›', '/new', t('Empieza otro chat con `/new`. El anterior sigue guardado.', 'Start another chat with `/new`. The previous one is still saved.'), 'New chat'],
    ['›', '/chats ' + planet, t('Busca una palabra que escribiste con `/chats planeta`. Con `/history` solo verías el chat nuevo.', 'Search for a word you wrote with `/chats planet`. Using `/history` would only show the new chat.'), '› Saturn'],
    ['›', '', t('Saturn ya está seleccionado. Pulsa Enter sin escribir nada para abrirlo.', 'Saturn is selected. Press Enter without typing anything to open it.'), 'Saturn · Companion'],
  ];
  let step = 0;
  const answer = $('#answer'), log = $('#log');
  function updatePractice() {
    const done = step === practice.length;
    $('#practice').hidden = done;
    $('#feedback').textContent = '';
    $('#fill').hidden = done || !practice[step][1];
    $('#step').textContent = done ? t('¡Recuperaste el chat!', 'You found the chat!') :
      t(`Paso ${step+1} de ${practice.length}`, `Step ${step+1} of ${practice.length}`);
    $('#instruction').innerHTML = done
      ? t('Ahora puedes probarlo con tus chats en PatchDawn. Pulsa la flecha circular para repetir.', 'Now try it with your own PatchDawn chats. Press the circular arrow to repeat.')
      : inline(practice[step][2]);
    answer.value = '';
    if (!done) {
      $('#prompt').textContent = practice[step][0];
      answer.placeholder = practice[step][1] ? t('Escribe aquí', 'Type here') : t('Pulsa Enter', 'Press Enter');
      answer.setAttribute('aria-label', t('Respuesta de práctica', 'Practice input'));
    }
    (done ? $('#reset') : answer).focus({preventScroll: true});
    log.scrollTop = log.scrollHeight;
  }
  $('#practice').onsubmit = event => {
    event.preventDefault();
    const [prompt, expected, , reply] = practice[step];
    const input = answer.value.trim();
    const question = step === 2 && !input.startsWith('/') && normalize(input).includes(planet)
      && normalize(input).includes(t('anillo', 'ring'));
    if (!question && input.toLowerCase() !== expected.toLowerCase() && !(step === 0 && input === 'patchdawn')) {
      $('#feedback').textContent = t('Prueba con el ejemplo de este paso.', 'Try this step’s example.');
      answer.focus();
      answer.select();
      return;
    }
    const line = document.createElement('b');
    line.textContent = prompt + ' ' + input;
    log.append(line, document.createElement('br'), reply, document.createElement('br'));
    step++;
    updatePractice();
  };
  $('#reset').onclick = () => { log.replaceChildren(); step = 0; updatePractice(); };
  $('#fill').onclick = () => { answer.value = practice[step][1]; answer.focus(); };

  function navigate() {
    const [slug, command] = location.hash.slice(1).split('/');
    const section = sections.find(item => item[0] === slug) || sections[0];
    const id = section[0];
    const lesson = lessons.find(item => item.id === id);
    const page = lesson ? $('article') : $('#' + id);
    all('.page').forEach(el => el.hidden = el !== page);
    if (lesson) showLesson(lesson);
    if (id === 'comandos') {
      group.value = '';
      filter.value = commands.find(cmd => cmd[0] === '/' + command)?.[0] || '';
      filterCommands();
    }
    document.title = section[2+lang] + ' · PatchDawn';
    const top = ['comandos','simulador'].includes(id) ? id : 'inicio';
    all('nav a').forEach(el => {
      if (el.hash === '#' + (el.closest('.top') ? top : id)) el.setAttribute('aria-current','page');
      else el.removeAttribute('aria-current');
    });
    if (slug) $('main').focus({preventScroll: true});
    if (id === 'simulador') updatePractice();
    window.scrollTo(0, 0);
  }
  $('.skip').onclick = event => {
    event.preventDefault();
    toggleMenu(false);
    $('main').focus();
  };
  window.addEventListener('hashchange', navigate);
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href^="#"]');
    if (link && link.hash === location.hash) { event.preventDefault(); navigate(); }
  });
  navigate();
})();
