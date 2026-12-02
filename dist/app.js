(() => {
  const $ = selector => document.querySelector(selector);
  const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const html = value => String(value).replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[char]);
  const { art, today, key, money, label, weekday, month, shortDate, fullDate, expiry } = Cinema;
  const dialog = $('#dialog');
  const dialogBody = $('#dialog-content');
  const search = $('#movie-search');
  const genreFilter = $('#genre-filter');
  const languageFilter = $('#language-filter');
  const loginForm = $('#login-form');
  const adminPanel = $('#admin-view');
  const clientView = $('#program-view');
  const paymentTypes = ['Credit Card', 'PayPal', 'Apple Pay', 'Google Pay'];
  let user = null;
  let role = 'client';
  let demos = [];
  let selectedDate = '';
  let adminTab = 'shows';
  let booking;
  let data;
  let movieById;
  let roomById;

  function message(node, text) {
    node.textContent = text;
    node.hidden = !text;
  }

  async function api(route, body) {
    const request = body === undefined ? undefined : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    };
    const response = await fetch('/api/' + route, request);
    if (!response.headers.get('Content-Type')?.startsWith('application/json')) {
      throw new Error('Apri Cinema Studio dall’indirizzo del server locale per collegarti a MySQL.');
    }
    const payload = await response.json();
    if (!response.ok) {
      if (response.status === 401 && user) showLogin(payload.error);
      throw new Error(payload.error);
    }
    return payload;
  }

  const options = (values, text = value => value) => values.map(value => `<option value="${html(value)}">${html(text(value))}</option>`).join('');
  const distinct = values => [...new Set(values)].sort((a, b) => a.localeCompare(b, 'it'));
  const duration = movie => `${Math.floor(movie.minutes / 60)} h ${movie.minutes % 60} min`;
  const normalize = value => value.toLocaleLowerCase('it').normalize('NFD').replace(/\p{Diacritic}/gu, '').trim();
  const format = room => [room.is3D ? '3D' : '2D', room.premiumSound ? 'Audio premium' : ''].filter(Boolean).join(' · ');
  const seatsLabel = count => count === 0 ? 'Esaurito' : count === 1 ? '1 posto' : `${count} posti`;
  const paymentLabel = method => `${label(method.type)}${method.last4 ? ' •••• ' + method.last4 : ''}`;
  const empty = (title, copy, button = '') => `<div class="empty"><h3>${title}</h3><p>${copy}</p>${button}</div>`;
  const listedDates = () => [...new Set(data.catalog.shows.map(show => show.date))];

  function renderDemoButtons() {
    const accounts = demos.filter(demo => demo.role === role);
    $('#demo-access').hidden = !accounts.length;
    $('#demo-buttons').innerHTML = accounts.map(account => (
      `<button type="button" class="button button-outline" data-demo="${html(account.email)}">Usa ${html(account.name)}</button>`
    )).join('');
  }

  function selectRole(next) {
    role = next;
    document.querySelectorAll('[data-role]').forEach(button => button.setAttribute('aria-pressed', button.dataset.role === role));
    loginForm.reset();
    message($('#login-error'), '');
    renderDemoButtons();
  }

  function showLogin(error = '', focus = true) {
    user = null;
    data = null;
    if (dialog.open) dialog.close();
    for (const selector of ['#site-header', '#site-footer', '#program-view', '#ticket-view', '#admin-view']) $(selector).hidden = true;
    $('#login-view').hidden = false;
    message($('#page-error'), '');
    message($('#login-error'), error);
    loginForm.elements.password.value = '';
    if (focus) $('#login-title').focus();
    window.scrollTo(0, 0);
  }

  async function loadData(account = user) {
    const secondary = account.role === 'client' ? 'account' : 'reports';
    const [catalog, extra] = await Promise.all([api('catalog'), api(secondary)]);
    data = { catalog, ...extra };
    movieById = new Map(catalog.movies.map(movie => [movie.id, movie]));
    roomById = new Map(catalog.rooms.map(room => [room.id, room]));
  }

  async function enter(account, keepRoute = false) {
    await loadData(account);
    user = account;
    const isAdmin = user.role === 'admin';
    $('#login-view').hidden = true;
    $('#site-header').hidden = false;
    $('#site-footer').hidden = false;
    document.querySelectorAll('[data-nav]').forEach(link => {
      link.hidden = isAdmin !== (link.dataset.nav === 'gestione');
    });
    document.querySelectorAll('.brand[href]').forEach(link => link.setAttribute('href', isAdmin ? '#gestione' : '#'));
    $('#footer-status').textContent = user.name + (isAdmin ? ' · Amministratore' : ' · Cliente');
    $('#ticket-intro').textContent = 'Storico acquisti di ' + user.name + '.';
    if (!keepRoute || location.hash === '#gestione' && !isAdmin) {
      history.replaceState(null, '', isAdmin ? '#gestione' : location.pathname + location.search);
    }
    selectedDate = '';
    search.value = '';
    const catalog = data.catalog;
    genreFilter.innerHTML = '<option value="">Tutti i generi</option>' + options(distinct(catalog.movies.flatMap(movie => movie.genres.map(label))));
    languageFilter.innerHTML = '<option value="">Tutte le lingue</option>' + options(distinct(catalog.shows.map(show => show.language)), label);
    $('.hero').hidden = !movieById.has(7);
    $('#featured-button').hidden = !catalog.shows.some(show => show.movieId === 7);
    if (!isAdmin) render();
    navigate(keepRoute);
  }

  function renderDates() {
    const tabs = [{ date: '', label: 'Tutti i giorni', content: `${icon('calendar')}<small>Tutti</small>` },
      ...listedDates().map(date => ({
        date,
        label: date === today ? `Oggi, ${fullDate(date)}` : fullDate(date),
        content: `<small>${date === today ? 'Oggi' : weekday(date)}</small><span>${Number(date.slice(8))} ${month(date)}</span>`,
      })),
    ];
    $('#date-strip').innerHTML = tabs.map(({ date, label: name, content }) => (
      `<button type="button" class="date-button" data-select-date="${html(date)}" aria-label="${html(name)}" aria-pressed="${date === selectedDate}">${content}</button>`
    )).join('');
  }

  function programShows() {
    return data.catalog.shows.filter(show => (
      (!selectedDate || show.date === selectedDate) &&
      (!languageFilter.value || show.language === languageFilter.value)
    ));
  }

  function movieCard(movie, shows) {
    const day = shows[0].date;
    const times = shows.filter(show => show.date === day);
    const bestPrice = Math.min(...shows.map(show => show.price));
    const image = art.get(movie.id);
    const poster = image
      ? `<img src="assets/${image}" width="500" height="750" alt="">`
      : `<div class="poster-placeholder">${icon('film')}${html(movie.title)}</div>`;
    return `
      <article class="movie-card">
        <button type="button" class="poster-button" data-movie="${movie.id}" aria-label="Spettacoli di ${html(movie.title)}">
          ${poster}
          <span class="poster-badge">Da ${money(bestPrice)}</span>
        </button>
        <div class="movie-body">
          <h3>${html(movie.title)}</h3>
          <p class="movie-meta">${html(movie.genres.map(label).join(' · '))} · ${duration(movie)}</p>
          <p class="movie-date">${icon('calendar')} ${day === today ? 'Oggi' : shortDate(day)}</p>
          <div class="movie-times">${times.map(show => (
            `<button type="button" class="time-button" data-show="${html(key(show))}" aria-label="${html(movie.title)}, ore ${html(show.time)}, ${format(roomById.get(show.roomId))}, ${seatsLabel(show.remaining)}" ${show.remaining > 0 ? '' : 'disabled'}>${html(show.time)}</button>`
          )).join('')}</div>
          <button type="button" class="movie-link" data-movie="${movie.id}">Dettagli e orari</button>
        </div>
      </article>`;
  }

  function renderProgram() {
    const query = normalize(search.value);
    const shows = programShows();
    const matches = data.catalog.movies.filter(movie => (
      normalize(movie.title).includes(query) &&
      (!genreFilter.value || movie.genres.map(label).includes(genreFilter.value)) &&
      shows.some(show => show.movieId === movie.id)
    ));
    $('#results-count').textContent = matches.length === 1 ? '1 film' : `${matches.length} film`;
    $('#movie-grid').innerHTML = matches.length
      ? matches.map(movie => movieCard(movie, shows.filter(show => show.movieId === movie.id))).join('')
      : empty('Nessuno spettacolo trovato', 'Prova a cambiare giorno, lingua o titolo.', '<button type="button" class="button button-outline" data-reset>Reimposta filtri</button>');
  }

  function renderTickets() {
    const count = data.orders.reduce((total, order) => total + order.count, 0);
    const badge = $('#ticket-count');
    badge.textContent = count;
    badge.hidden = count === 0;
    $('#ticket-list').innerHTML = data.orders.length
      ? data.orders.map(order => `
        <article class="saved-ticket">
          <span class="brand-mark">${icon('ticket')}</span>
          <div><h2>${html(order.title)}</h2>
          <p>${fullDate(order.date)} · ${html(order.time)} · Sala ${order.roomId}</p>
          <p>${order.count} ${order.count === 1 ? 'biglietto' : 'biglietti'} · ${html(order.payment ? label(order.payment) : 'In cassa')}</p></div>
          <p class="receipt-code"><strong>${money(order.total)}</strong>${html(order.id)}</p>
        </article>`).join('')
      : empty('Ancora nessun biglietto', 'Scegli un film e un orario per prenotare.', '<a class="button button-primary" href="#programmazione">Vai alla programmazione</a>');
    $('#payment-list').innerHTML = data.methods.length
      ? data.methods.map(method => `<article class="saved-ticket">
        <span class="brand-mark">${icon('ticket')}</span>
        <div><h3>${html(paymentLabel(method))}</h3><p>Scadenza ${expiry(method.expires)}</p>
        ${method.used ? '<p>Associato a un acquisto</p>' : ''}</div>
        ${method.used ? '' : `<button type="button" class="button button-outline" data-delete-method="${method.id}">Rimuovi</button>`}
      </article>`).join('')
      : '<p class="small-note">Nessun metodo registrato. È sempre disponibile il pagamento in cassa.</p>';
  }

  function table(headers, rows, label) {
    return `<div class="table-wrap" tabindex="0" role="region" aria-label="${label}"><table class="admin-table"><thead><tr>${headers.map(cell => `<th scope="col">${cell}</th>`).join('')}</tr></thead><tbody>${
      rows.map(row => `<tr>${row.map(cell => `<td>${html(cell)}</td>`).join('')}</tr>`).join('')
    }</tbody></table></div>`;
  }

  function renderAdmin() {
    const { catalog, films, total, tickets } = data;
    const stats = [['Spettacoli in archivio', catalog.shows.length], ['Biglietti venduti', tickets], ['Incasso registrato', money(total)]];
    $('#admin-stats').innerHTML = stats.map(([name, value]) => `<dl class="stat"><dt>${name}</dt><dd>${value}</dd></dl>`).join('');
    document.querySelectorAll('[data-admin-tab]').forEach(button => button.setAttribute('aria-pressed', button.dataset.adminTab === adminTab));
    if (adminTab === 'shows') {
      const rows = catalog.shows.map(show => {
        const capacity = roomById.get(show.roomId).capacity;
        return [
          movieById.get(show.movieId).title, fullDate(show.date), show.time, show.roomId, label(show.language),
          capacity, capacity - show.remaining, show.remaining, money(show.price),
        ];
      });
      $('#admin-content').innerHTML = table(['Film', 'Giorno', 'Ora', 'Sala', 'Lingua', 'Capienza', 'Venduti', 'Liberi', 'Prezzo'], rows, 'Capienza per spettacolo');
    } else {
      const rows = films.map(film => [film.title, film.orders, money(film.total)]);
      $('#admin-content').innerHTML = table(['Film', 'Acquisti', 'Incasso'], rows, 'Vendite per film');
    }
  }

  function render() {
    if (user.role === 'admin') {
      renderAdmin();
    } else {
      renderDates();
      renderProgram();
      renderTickets();
    }
  }

  function navigate(initial = false) {
    if (!user) return;
    const fragment = location.hash.slice(1);
    if (fragment === 'content' && !initial) return;
    const route = user.role === 'admin' ? 'gestione' : fragment === 'biglietti' ? 'biglietti' : 'programmazione';
    clientView.hidden = route !== 'programmazione';
    $('#ticket-view').hidden = route !== 'biglietti';
    adminPanel.hidden = route !== 'gestione';
    for (const link of document.querySelectorAll('header [data-nav]')) {
      if (link.dataset.nav === route) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    if (route === 'gestione') renderAdmin();
    if (route === 'gestione' || route === 'biglietti') {
      window.scrollTo(0, 0);
      if (!initial) $(route === 'gestione' ? '#admin-title' : '#tickets-title').focus({ preventScroll: true });
    } else if (fragment === 'programmazione') {
      $('#programmazione').scrollIntoView();
    } else {
      window.scrollTo(0, 0);
      if (!initial) $('#content').focus({ preventScroll: true });
    }
  }

  function showDialog(markup) {
    dialogBody.innerHTML = markup;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    $('#dialog-title').focus({ preventScroll: true });
  }

  const title = text => `<h2 id="dialog-title" tabindex="-1">${html(text)}</h2>`;
  const submitActions = text => `<p class="form-error" role="alert" hidden></p>
    <div class="dialog-actions"><button type="submit" class="button button-primary">${text}</button></div>`;

  function chooseShow(movieId, filtered = false) {
    const movie = movieById.get(movieId);
    const shows = (filtered ? programShows() : data.catalog.shows).filter(show => show.movieId === movieId);
    const list = shows.map(show => {
      const available = show.remaining;
      return `<button type="button" class="show-choice" data-show="${html(key(show))}" ${available > 0 ? '' : 'disabled'}>
        <span><strong>${show.date === today ? 'Oggi' : shortDate(show.date)} · ${html(show.time)}</strong><small>Sala ${show.roomId} · ${html(label(show.language))} · ${format(roomById.get(show.roomId))}</small></span>
        <span><strong>${available > 0 ? money(show.price) : 'Esaurito'}</strong>${available > 0 ? `<small>${seatsLabel(available)} disponibili</small>` : ''}</span>
      </button>`;
    }).join('');
    showDialog(`${title(movie.title)}<p class="dialog-description">${html(movie.description)}<br>${duration(movie)} · ${html(movie.genres.map(label).join(' · '))}</p>
      <h3>Scegli uno spettacolo</h3><div class="show-list">${list || '<p class="small-note">Nessun orario disponibile per i filtri selezionati.</p>'}</div>
      ${filtered ? `<button type="button" class="movie-link" data-movie="${movieId}" data-all-shows>Mostra tutti gli orari</button>` : ''}`);
  }

  function startBooking(showKey) {
    const show = data.catalog.shows.find(item => key(item) === showKey);
    if (!show || show.remaining <= 0) return;
    booking = { show, count: 1 };
    const methods = data.methods.map(method => `<option value="${method.id}">${html(paymentLabel(method))}</option>`).join('');
    showDialog(`${title(movieById.get(show.movieId).title)}
      <div class="booking-summary">
        <span>${icon('calendar')} ${fullDate(show.date)} alle ${html(show.time)}</span>
        <span>${icon('film')} Sala ${show.roomId} · ${format(roomById.get(show.roomId))} · ${html(label(show.language))}</span>
        <span>${icon('ticket')} ${seatsLabel(show.remaining)} disponibili · ${money(show.price)} a biglietto</span>
      </div>
      <form class="booking-form" id="booking-form">
        <div class="booking-line"><span>Biglietti</span><div class="stepper">
          <button type="button" class="icon-button" data-quantity="-1" aria-label="Togli un biglietto">${icon('minus')}</button>
          <output id="quantity" aria-label="Quantità biglietti"></output>
          <button type="button" class="icon-button" data-quantity="1" aria-label="Aggiungi un biglietto">${icon('plus')}</button>
        </div></div>
        <label class="field">Pagamento<select name="payment" class="control"><option value="">In cassa</option>${methods}</select></label>
        <div class="booking-line total-line"><span>Totale</span><strong id="booking-total" aria-live="polite"></strong></div>
        <p class="small-note">Il pagamento è registrato a fini dimostrativi.</p>
        <p class="form-error" role="alert" hidden></p>
        <div class="dialog-actions">
          <button type="button" class="button button-outline" data-movie="${show.movieId}" data-all-shows>Altri orari</button>
          <button type="submit" class="button button-primary">Conferma prenotazione</button>
        </div>
      </form>`);
    updateQuantity(0);
  }

  function updateQuantity(delta) {
    booking.count = Math.min(Math.max(booking.count + delta, 1), booking.show.remaining);
    $('#quantity').value = booking.count;
    $('#booking-total').textContent = money(booking.count * booking.show.price);
    $('[data-quantity="-1"]').disabled = booking.count <= 1;
    $('[data-quantity="1"]').disabled = booking.count >= booking.show.remaining;
  }

  function receipt(order, show, count) {
    showDialog(`<div class="success-mark">${icon('check')}</div>${title('Prenotazione confermata')}
      <p class="dialog-description">${html(movieById.get(show.movieId).title)} · ${count} ${count === 1 ? 'biglietto' : 'biglietti'}<br>
      ${fullDate(show.date)} alle ${html(show.time)} · Sala ${show.roomId}</p>
      <div class="booking-line booking-summary"><span>Codice ${html(order.id)}</span><strong>${money(order.total)}</strong></div>
      <div class="dialog-actions"><button type="button" class="button button-outline" data-close>Chiudi</button>
      <a href="#biglietti" class="button button-primary" data-close>I miei biglietti</a></div>`);
  }

  function addShowDialog() {
    const { movies, rooms } = data.catalog;
    if (!movies.length || !rooms.length) return;
    showDialog(`${title('Aggiungi spettacolo')}
      <form id="add-show-form" class="admin-form">
        <label class="field">Film<select class="control" name="movieId">${movies.map(movie => `<option value="${movie.id}">${html(movie.title)}</option>`).join('')}</select></label>
        <div class="paired-fields">
          <label class="field">Giorno<input class="control" type="date" name="date" value="${today}" required></label>
          <label class="field">Orario<input class="control" type="time" name="time" min="10:00" max="23:59" value="10:00" required></label>
        </div>
        <div class="paired-fields">
          <label class="field">Sala<select class="control" name="roomId">${rooms.map(room => `<option value="${room.id}">Sala ${room.id} · ${format(room)}</option>`).join('')}</select></label>
          <label class="field">Lingua<select class="control" name="language">${options(movies[0].languages, label)}</select></label>
        </div>
        <p class="small-note">Gli spettacoli devono rientrare tra le 10:00 e le 23:59, senza sovrapposizioni nella stessa sala.</p>
        ${submitActions('Salva spettacolo')}
      </form>`);
  }

  function addPaymentDialog() {
    showDialog(`${title('Aggiungi metodo demo')}
      <form id="add-payment-form" class="admin-form">
        <label class="field">Tipo<select class="control" name="type">${options(paymentTypes, label)}</select></label>
        <div class="paired-fields">
          <label class="field">Ultime 4 cifre fittizie<input class="control" name="last4" type="text" inputmode="numeric" pattern="[0-9]{4}" maxlength="4" placeholder="1234" required></label>
          <label class="field">Scadenza<input class="control" type="date" name="expires" required></label>
        </div>
        ${submitActions('Salva metodo')}
      </form>`);
  }

  function deletePaymentDialog(id) {
    const method = data.methods.find(item => item.id === id);
    if (!method || method.used) return;
    showDialog(`${title('Rimuovi metodo di pagamento')}
      <p class="dialog-description">Vuoi rimuovere ${html(paymentLabel(method))} dai tuoi metodi di pagamento?</p>
      <form id="delete-payment-form">
        <input type="hidden" name="methodId" value="${method.id}">
        ${submitActions('Rimuovi metodo')}
      </form>`);
  }

  function resetFilters() {
    selectedDate = '';
    search.value = '';
    genreFilter.value = '';
    languageFilter.value = '';
    renderDates();
    renderProgram();
    search.focus();
  }

  document.addEventListener('click', event => {
    const action = event.target.closest('button, a[data-close]');
    if (!action) return;
    const { movie, show, quantity, selectDate, adminTab: tab, role: newRole, demo, deleteMethod } = action.dataset;
    if (newRole) selectRole(newRole);
    else if (demo) {
      const account = demos.find(item => item.email === demo);
      loginForm.elements.email.value = account.email;
      loginForm.elements.password.value = account.password;
      loginForm.querySelector('button[type="submit"]').focus();
    } else if (action.matches('.dialog-close, [data-close]')) dialog.close();
    else if (movie) chooseShow(Number(movie), !action.hasAttribute('data-all-shows'));
    else if (show) startBooking(show);
    else if (quantity) updateQuantity(Number(quantity));
    else if (deleteMethod) deletePaymentDialog(Number(deleteMethod));
    else if (action.hasAttribute('data-reset')) resetFilters();
    else if (selectDate !== undefined) {
      selectedDate = selectDate;
      $('#date-strip').querySelectorAll('button').forEach(button => button.setAttribute('aria-pressed', button === action));
      renderProgram();
    } else if (tab) {
      adminTab = tab;
      renderAdmin();
    }
  });

  dialog.addEventListener('click', event => {
    if (event.target !== dialog) return;
    const bounds = dialog.getBoundingClientRect();
    if (event.clientX < bounds.left || event.clientX > bounds.right || event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
  });

  dialog.addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.target;
    const button = form.querySelector('button[type="submit"]');
    if (button.disabled) return;
    const error = form.querySelector('.form-error');
    button.disabled = true;
    message(error, '');
    let receiptDetails;
    try {
      const fields = Object.fromEntries(new FormData(form));
      if (form.id === 'booking-form') {
        const { show, count } = booking;
        const { roomId, date, time } = show;
        const order = await api('bookings', { roomId, date, time, count, paymentId: fields.payment ? Number(fields.payment) : null });
        receiptDetails = [order, show, count];
      } else if (form.id === 'add-show-form') {
        await api('screenings', { ...fields, movieId: Number(fields.movieId), roomId: Number(fields.roomId) });
        adminTab = 'shows';
      } else if (form.id === 'add-payment-form') {
        await api('payments', fields);
      } else if (form.id === 'delete-payment-form') {
        await api('payments/delete', { id: Number(fields.methodId) });
      }
    } catch (failure) {
      message(error, failure.message);
      button.disabled = false;
      return;
    }
    if (dialog.open) {
      if (receiptDetails) receipt(...receiptDetails);
      else dialog.close();
    }
    try {
      await loadData();
      render();
      message($('#page-error'), '');
    } catch (failure) {
      if (user) message($('#page-error'), 'Modifica salvata. Ricarica la pagina per aggiornare i dati.');
    }
  });

  dialog.addEventListener('change', event => {
    if (event.target.name === 'movieId') {
      const movie = movieById.get(Number(event.target.value));
      event.target.form.elements.language.innerHTML = options(movie.languages, label);
    }
  });

  loginForm.addEventListener('submit', async event => {
    event.preventDefault();
    const button = loginForm.querySelector('button[type="submit"]');
    if (button.disabled) return;
    button.disabled = true;
    message($('#login-error'), '');
    try {
      const fields = Object.fromEntries(new FormData(loginForm));
      const session = await api('login', { ...fields, role });
      loginForm.reset();
      adminTab = 'shows';
      await enter(session.user);
    } catch (error) {
      message($('#login-error'), error.message);
    } finally {
      button.disabled = false;
    }
  });

  $('#logout').addEventListener('click', async event => {
    const button = event.currentTarget;
    button.disabled = true;
    try {
      await api('logout', {});
      history.replaceState(null, '', location.pathname + location.search);
      showLogin();
      selectRole('client');
    } catch (error) {
      message($('#page-error'), error.message);
    } finally {
      button.disabled = false;
    }
  });

  search.addEventListener('input', renderProgram);
  genreFilter.addEventListener('change', renderProgram);
  languageFilter.addEventListener('change', renderProgram);
  $('#featured-button').addEventListener('click', () => chooseShow(7));
  $('#add-show').addEventListener('click', addShowDialog);
  $('#add-payment').addEventListener('click', addPaymentDialog);
  window.addEventListener('hashchange', () => navigate());
  (async () => {
    try {
      if (location.protocol === 'file:') {
        throw new Error('Avvia il server locale e apri http://127.0.0.1:8765 per collegarti a MySQL.');
      }
      const session = await api('session');
      demos = session.demos;
      renderDemoButtons();
      if (session.user) await enter(session.user, true);
    } catch (error) {
      showLogin(error.message, false);
    }
  })();
})();
