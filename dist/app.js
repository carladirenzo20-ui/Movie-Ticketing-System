(() => {
  const $ = selector => document.querySelector(selector);
  const icon = name => `<svg class="icon" aria-hidden="true"><use href="#i-${name}"/></svg>`;
  const html = value => String(value).replace(/[&<>"']/g, char => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[char]);
  const {
    movies, rooms, movieById, roomById, payments, today, week, showsForDate,
    key, price, remaining, sold, minutes, money, weekday, shortDate, fullDate,
  } = Cinema;
  const storeKey = 'cinema-studio-demo-v1';
  const datePattern = /^\d{4}-\d{2}-\d{2}$/;
  const timePattern = /^(?:[01]\d|2[0-3]):[0-5]\d$/;
  const dialog = $('#dialog');
  const dialogBody = $('#dialog-content');
  const search = $('#movie-search');
  const genreFilter = $('#genre-filter');
  const languageFilter = $('#language-filter');
  let selectedDate = today;
  let adminTab = 'shows';
  let booking;
  let state = readState();

  function readState() {
    try {
      const saved = JSON.parse(localStorage.getItem(storeKey));
      if (Array.isArray(saved?.shows) && Array.isArray(saved?.orders)) return saved;
    } catch {
      // The public catalog remains available when browser storage is blocked.
    }
    return { shows: [], orders: [] };
  }

  function saveState(next) {
    try {
      localStorage.setItem(storeKey, JSON.stringify(next));
    } catch {
      throw new Error('Il browser non ha salvato le modifiche. Verifica le impostazioni di archiviazione e riprova.');
    }
    state = next;
  }

  function withLatestState(action) {
    const update = () => {
      state = readState();
      return action();
    };
    return navigator.locks ? navigator.locks.request(storeKey, update) : Promise.resolve().then(update);
  }

  function listedDates() {
    return [...new Set([...week, ...state.shows.map(show => show.date).filter(date => date >= today)])].sort();
  }

  function allShows() {
    return [...listedDates().flatMap(showsForDate), ...state.shows.filter(show => show.date >= today)]
      .sort((a, b) => key(a).localeCompare(key(b)));
  }

  const options = values => values.map(value => `<option value="${html(value)}">${html(value)}</option>`).join('');
  const distinct = values => [...new Set(values)].sort((a, b) => a.localeCompare(b, 'it'));
  const duration = movie => `${Math.floor(movie.minutes / 60)} h ${movie.minutes % 60} min`;
  const normalize = value => value.toLocaleLowerCase('it').normalize('NFD').replace(/\p{Diacritic}/gu, '').trim();
  const format = show => roomById.get(show.roomId).format;
  const seatsLabel = count => count === 0 ? 'Esaurito' : count === 1 ? '1 posto' : `${count} posti`;
  const empty = (title, copy, button) => `<div class="empty"><h3>${title}</h3><p>${copy}</p>${button}</div>`;

  genreFilter.insertAdjacentHTML('beforeend', options(distinct(movies.flatMap(movie => movie.genres))));
  languageFilter.insertAdjacentHTML('beforeend', options(distinct(movies.flatMap(movie => movie.languages))));

  function renderDates() {
    const tabs = [{ date: '', label: 'Tutti i giorni', content: `${icon('calendar')}<small>Tutti</small>` },
      ...listedDates().map(date => ({
        date,
        label: date === today ? `Oggi, ${fullDate(date)}` : fullDate(date),
        content: `<small>${date === today ? 'Oggi' : weekday(date)}</small><span>${Number(date.slice(8))}</span>`,
      })),
    ];
    $('#date-strip').innerHTML = tabs.map(({ date, label, content }) => (
      `<button type="button" class="date-button" data-select-date="${html(date)}" aria-label="${html(label)}" aria-pressed="${date === selectedDate}">${content}</button>`
    )).join('');
  }

  function programShows() {
    return allShows().filter(show => (
      (!selectedDate || show.date === selectedDate) &&
      (!languageFilter.value || show.language === languageFilter.value)
    ));
  }

  function movieCard(movie, shows) {
    const day = shows[0].date;
    const times = shows.filter(show => show.date === day);
    const bestPrice = Math.min(...shows.map(price));
    const poster = movie.image
      ? `<img src="assets/${movie.image}" width="500" height="750" alt="">`
      : `<div class="poster-placeholder">${icon('film')}${html(movie.title)}</div>`;
    return `
      <article class="movie-card">
        <button type="button" class="poster-button" data-movie="${movie.id}" aria-label="Spettacoli di ${html(movie.title)}">
          ${poster}
          <span class="poster-badge">Da ${money(bestPrice)}</span>
        </button>
        <div class="movie-body">
          <h3>${html(movie.title)}</h3>
          <p class="movie-meta">${movie.genres[0]} · ${duration(movie)}</p>
          <p class="movie-date">${icon('calendar')} ${day === today ? 'Oggi' : shortDate(day)}</p>
          <div class="movie-times">${times.map(show => {
            const available = remaining(show, state.orders);
            return `<button type="button" class="time-button" data-show="${html(key(show))}" aria-label="${html(movie.title)}, ore ${html(show.time)}, ${format(show)}, ${seatsLabel(available)}" ${available ? '' : 'disabled'}>${html(show.time)}</button>`;
          }).join('')}</div>
          <button type="button" class="movie-link" data-movie="${movie.id}">Dettagli e orari</button>
        </div>
      </article>`;
  }

  function renderProgram() {
    const query = normalize(search.value);
    const shows = programShows();
    const matches = movies.filter(movie => (
      normalize(movie.title).includes(query) &&
      (!genreFilter.value || movie.genres.includes(genreFilter.value)) &&
      shows.some(show => show.movieId === movie.id)
    ));
    $('#results-count').textContent = matches.length === 1 ? '1 film' : `${matches.length} film`;
    $('#movie-grid').innerHTML = matches.length
      ? matches.map(movie => movieCard(movie, shows.filter(show => show.movieId === movie.id))).join('')
      : empty('Nessuno spettacolo trovato', 'Prova a cambiare giorno, lingua o titolo.', '<button type="button" class="button button-outline" data-reset>Reimposta filtri</button>');
  }

  function renderTickets() {
    const count = state.orders.reduce((total, order) => total + order.count, 0);
    const badge = $('#ticket-count');
    badge.textContent = count;
    badge.hidden = count === 0;
    $('#ticket-list').innerHTML = state.orders.length
      ? [...state.orders].reverse().map(order => `
        <article class="saved-ticket">
          <span class="brand-mark">${icon('ticket')}</span>
          <div><h2>${html(movieById.get(order.movieId)?.title || 'Spettacolo')}</h2>
          <p>${fullDate(order.date)} · ${html(order.time)} · Sala ${Number(order.roomId)}</p>
          <p>${Number(order.count)} ${order.count === 1 ? 'biglietto' : 'biglietti'} · ${html(order.payment)}</p></div>
          <p class="receipt-code"><strong>${money(order.total)}</strong>${html(order.id)}</p>
        </article>`).join('')
      : empty('Ancora nessun biglietto', 'Scegli un film e un orario per fare una prenotazione demo.', '<a class="button button-primary" href="#programmazione">Vai alla programmazione</a>');
  }

  function table(headers, rows, label) {
    return `<div class="table-wrap" tabindex="0" role="region" aria-label="${label}"><table class="admin-table"><thead><tr>${headers.map(cell => `<th scope="col">${cell}</th>`).join('')}</tr></thead><tbody>${
      rows.map(row => `<tr>${row.map(cell => `<td>${html(cell)}</td>`).join('')}</tr>`).join('')
    }</tbody></table></div>`;
  }

  function renderAdmin() {
    if ($('#admin-view').hidden) return;
    const shows = allShows();
    const volume = state.orders.reduce((total, order) => total + order.count, 0);
    const revenue = state.orders.reduce((total, order) => total + order.total, 0);
    const stats = [['Spettacoli in calendario', shows.length], ['Biglietti prenotati qui', volume], ['Incasso demo in questo browser', money(revenue)]];
    $('#admin-stats').innerHTML = stats.map(([label, value]) => `<dl class="stat"><dt>${label}</dt><dd>${value}</dd></dl>`).join('');
    document.querySelectorAll('[data-admin-tab]').forEach(button => button.setAttribute('aria-pressed', button.dataset.adminTab === adminTab));
    if (adminTab === 'shows') {
      const rows = shows.map(show => [
        movieById.get(show.movieId).title, shortDate(show.date), show.time, show.roomId, show.language,
        roomById.get(show.roomId).capacity, sold(show, state.orders), remaining(show, state.orders), money(price(show)),
      ]);
      $('#admin-content').innerHTML = table(['Film', 'Giorno', 'Ora', 'Sala', 'Lingua', 'Capienza', 'Venduti', 'Liberi', 'Prezzo'], rows, 'Capienza per spettacolo');
    } else {
      const rows = movies.map(movie => {
        const orders = state.orders.filter(order => order.movieId === movie.id);
        return [movie.title, orders.length, orders.reduce((total, order) => total + order.count, 0), orders.reduce((total, order) => total + order.total, 0)];
      }).sort((a, b) => b[3] - a[3]).map(([title, count, tickets, total]) => [title, count, tickets, money(total)]);
      $('#admin-content').innerHTML = table(['Film', 'Prenotazioni', 'Biglietti', 'Incasso demo'], rows, 'Vendite demo per film');
    }
  }

  function render() {
    renderDates();
    renderProgram();
    renderTickets();
    renderAdmin();
  }

  function navigate(initial = false) {
    const fragment = location.hash.slice(1);
    if (fragment === 'content' && !initial) return;
    const route = ['gestione', 'biglietti'].includes(fragment) ? fragment : 'programmazione';
    $('#program-view').hidden = route !== 'programmazione';
    $('#ticket-view').hidden = route !== 'biglietti';
    $('#admin-view').hidden = route !== 'gestione';
    for (const link of document.querySelectorAll('header [data-nav]')) {
      if (link.dataset.nav === route) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    renderAdmin();
    if (route === 'gestione' || route === 'biglietti') {
      window.scrollTo(0, 0);
      if (!initial) $(route === 'gestione' ? '#admin-title' : '#tickets-title').focus({ preventScroll: true });
    } else if (fragment === 'programmazione') {
      $('#programmazione').scrollIntoView();
    } else {
      window.scrollTo(0, 0);
    }
  }

  function showDialog(markup) {
    dialogBody.innerHTML = markup;
    if (!dialog.open) dialog.showModal();
    dialog.scrollTop = 0;
    $('#dialog-title').focus({ preventScroll: true });
  }

  const title = text => `<h2 id="dialog-title" tabindex="-1">${html(text)}</h2>`;

  function chooseShow(movieId, filtered = false) {
    const movie = movieById.get(movieId);
    const shows = (filtered ? programShows() : allShows()).filter(show => show.movieId === movieId);
    const list = shows.map(show => {
      const available = remaining(show, state.orders);
      return `<button type="button" class="show-choice" data-show="${html(key(show))}" ${available ? '' : 'disabled'}>
        <span><strong>${show.date === today ? 'Oggi' : shortDate(show.date)} · ${html(show.time)}</strong><small>Sala ${Number(show.roomId)} · ${html(show.language)} · ${format(show)}</small></span>
        <span><strong>${available ? money(price(show)) : 'Esaurito'}</strong>${available ? `<small>${seatsLabel(available)} disponibili</small>` : ''}</span>
      </button>`;
    }).join('');
    showDialog(`${title(movie.title)}<p class="dialog-description">${html(movie.description)}<br>${duration(movie)} · ${movie.genres.join(' · ')}</p>
      <h3>Scegli uno spettacolo</h3><div class="show-list">${list || '<p class="small-note">Nessun orario disponibile per i filtri selezionati.</p>'}</div>
      ${filtered ? `<button type="button" class="movie-link" data-movie="${movieId}" data-all-shows>Mostra tutti gli orari</button>` : ''}`);
  }

  function startBooking(showKey) {
    const show = allShows().find(item => key(item) === showKey);
    if (!show || !remaining(show, state.orders)) return;
    booking = { show, count: 1 };
    showDialog(`${title(movieById.get(show.movieId).title)}
      <div class="booking-summary">
        <span>${icon('calendar')} ${fullDate(show.date)} alle ${html(show.time)}</span>
        <span>${icon('film')} Sala ${Number(show.roomId)} · ${format(show)} · ${html(show.language)}</span>
        <span>${icon('ticket')} ${seatsLabel(remaining(show, state.orders))} disponibili · ${money(price(show))} a biglietto</span>
      </div>
      <form class="booking-form" id="booking-form">
        <div class="booking-line"><span>Biglietti</span><div class="stepper">
          <button type="button" class="icon-button" data-quantity="-1" aria-label="Togli un biglietto">${icon('minus')}</button>
          <output id="quantity" aria-label="Quantità biglietti"></output>
          <button type="button" class="icon-button" data-quantity="1" aria-label="Aggiungi un biglietto">${icon('plus')}</button>
        </div></div>
        <label class="field">Pagamento simulato<select name="payment" class="control">${options(payments)}</select></label>
        <div class="booking-line total-line"><span>Totale</span><strong id="booking-total" aria-live="polite"></strong></div>
        <p class="small-note">Prenotazione demo. Non verrà effettuato alcun addebito.</p>
        <p class="form-error" role="alert" hidden></p>
        <div class="dialog-actions">
          <button type="button" class="button button-outline" data-movie="${show.movieId}" data-all-shows>Altri orari</button>
          <button type="submit" class="button button-primary">Conferma prenotazione</button>
        </div>
      </form>`);
    updateQuantity(0);
  }

  function updateQuantity(delta) {
    const available = remaining(booking.show, state.orders);
    booking.count = Math.min(Math.max(booking.count + delta, 1), available);
    $('#quantity').value = booking.count;
    $('#booking-total').textContent = money(booking.count * price(booking.show));
    $('[data-quantity="-1"]').disabled = booking.count <= 1;
    $('[data-quantity="1"]').disabled = booking.count >= available;
  }

  function createOrder(payment) {
    const { show, count } = booking;
    return withLatestState(() => {
      const available = remaining(show, state.orders);
      if (count > available) throw new Error(`La disponibilità è cambiata. ${seatsLabel(available)}. Riapri lo spettacolo per riprovare.`);
      if (!payments.includes(payment)) throw new Error('Scegli un metodo di pagamento demo.');
      const id = 'CS-' + crypto.getRandomValues(new Uint32Array(2)).join('').slice(0, 12);
      const order = {
        id, showKey: key(show), date: show.date, time: show.time, movieId: show.movieId,
        roomId: show.roomId, count, payment, total: count * price(show),
      };
      saveState({ ...state, orders: [...state.orders, order] });
      return order;
    });
  }

  function receipt(order) {
    showDialog(`<div class="success-mark">${icon('check')}</div>${title('Prenotazione confermata')}
      <p class="dialog-description">${html(movieById.get(order.movieId).title)} · ${order.count} ${order.count === 1 ? 'biglietto' : 'biglietti'}<br>
      ${fullDate(order.date)} alle ${html(order.time)} · Sala ${Number(order.roomId)}</p>
      <div class="booking-line booking-summary"><span>Codice ${html(order.id)}</span><strong>${money(order.total)}</strong></div>
      <div class="dialog-actions"><button type="button" class="button button-outline" data-close>Chiudi</button>
      <a href="#biglietti" class="button button-primary" data-close>I miei biglietti</a></div>`);
  }

  function addShowDialog() {
    showDialog(`${title('Aggiungi spettacolo')}
      <form id="add-show-form" class="admin-form">
        <label class="field">Film<select class="control" name="movieId">${movies.map(movie => `<option value="${movie.id}">${html(movie.title)}</option>`).join('')}</select></label>
        <div class="paired-fields">
          <label class="field">Giorno<input class="control" type="date" name="date" min="${today}" value="${today}" required></label>
          <label class="field">Orario<input class="control" type="time" name="time" min="10:00" max="23:59" value="10:00" required></label>
        </div>
        <div class="paired-fields">
          <label class="field">Sala<select class="control" name="roomId">${rooms.map(room => `<option value="${room.id}" ${room.id === 99 ? 'selected' : ''}>Sala ${room.id} · ${room.format}</option>`).join('')}</select></label>
          <label class="field">Lingua<select class="control" name="language">${options(movies[0].languages)}</select></label>
        </div>
        <p class="small-note">Gli spettacoli devono rientrare tra le 10:00 e le 23:59, senza sovrapposizioni nella stessa sala.</p>
        <p class="form-error" role="alert" hidden></p>
        <div class="dialog-actions"><button type="submit" class="button button-primary">Salva spettacolo</button></div>
      </form>`);
  }

  function addShow(fields) {
    const date = fields.get('date');
    const time = fields.get('time');
    const movieId = Number(fields.get('movieId'));
    const roomId = Number(fields.get('roomId'));
    const language = fields.get('language');
    const movie = movieById.get(movieId);
    if (!datePattern.test(date) || date < today || !timePattern.test(time) || !roomById.has(roomId) || !movie?.languages.includes(language)) {
      throw new Error('Controlla la data, la sala e la lingua del film.');
    }
    const start = minutes(time);
    const end = start + movie.minutes;
    if (start < minutes('10:00') || end > minutes('23:59')) throw new Error('Lo spettacolo deve terminare entro le 23:59.');
    return withLatestState(() => {
      const sameRoom = [...showsForDate(date), ...state.shows.filter(show => show.date === date)].filter(show => show.roomId === roomId);
      if (sameRoom.some(show => {
        const otherStart = minutes(show.time);
        return otherStart < end && otherStart + movieById.get(show.movieId).minutes > start;
      })) throw new Error('La sala è già occupata in questa fascia oraria.');
      saveState({ ...state, shows: [...state.shows, { date, time, movieId, roomId, language, demoSold: 0 }] });
    });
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
    const { movie, show, quantity, selectDate, adminTab: tab } = action.dataset;
    if (action.matches('.dialog-close, [data-close]')) dialog.close();
    else if (movie) chooseShow(Number(movie), !action.hasAttribute('data-all-shows'));
    else if (show) startBooking(show);
    else if (quantity) updateQuantity(Number(quantity));
    else if (action.hasAttribute('data-reset')) resetFilters();
    else if (selectDate !== undefined) {
      selectedDate = selectDate;
      for (const button of $('#date-strip').querySelectorAll('button')) button.setAttribute('aria-pressed', button === action);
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
    error.hidden = true;
    try {
      const fields = new FormData(form);
      if (form.id === 'booking-form') {
        const order = await createOrder(fields.get('payment'));
        render();
        if (dialog.open) receipt(order);
      } else {
        await addShow(fields);
        adminTab = 'shows';
        render();
        if (dialog.open) dialog.close();
      }
    } catch (failure) {
      error.textContent = failure.message;
      error.hidden = false;
    } finally {
      button.disabled = false;
    }
  });

  dialog.addEventListener('change', event => {
    if (event.target.name === 'movieId') {
      const movie = movieById.get(Number(event.target.value));
      event.target.form.elements.language.innerHTML = options(movie.languages);
    }
  });

  search.addEventListener('input', renderProgram);
  genreFilter.addEventListener('change', renderProgram);
  languageFilter.addEventListener('change', renderProgram);
  $('#featured-button').addEventListener('click', () => chooseShow(7));
  $('#add-show').addEventListener('click', addShowDialog);
  window.addEventListener('hashchange', () => navigate());
  window.addEventListener('storage', event => {
    if (event.key === storeKey || event.key === null) {
      state = readState();
      if (selectedDate && !listedDates().includes(selectedDate)) selectedDate = today;
      render();
    }
  });
  render();
  navigate(true);
})();
