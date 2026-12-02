// Display conventions and artwork for the catalog returned by MySQL.
const Cinema = (() => {
  const art = new Map([
    [1, 'inception.jpg'], [5, 'interstellar.jpg'], [3, 'parasite.jpg'], [2, 'avatar.jpg'],
    [8, 'oppenheimer.jpg'], [7, 'dune.jpg'], [4, 'amelie.jpg'],
  ]);
  const labels = new Map(Object.entries({
    Adventure: 'Avventura', Biography: 'Biografico', Comedy: 'Commedia', Drama: 'Drammatico',
    Romance: 'Romantico', 'Sci-Fi': 'Fantascienza', 'Science Fiction': 'Fantascienza',
    Italian: 'Italiano', English: 'Inglese', Korean: 'Coreano', French: 'Francese',
    'Credit Card': 'Carta di credito',
  }));
  const calendar = new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Rome', year: 'numeric', month: '2-digit', day: '2-digit' });
  const weekday = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', weekday: 'short' });
  const month = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', month: 'short' });
  const shortDate = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short' });
  const fullDate = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
  const expiry = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', month: '2-digit', year: 'numeric' });
  const currency = new Intl.NumberFormat('it-IT', { style: 'currency', currency: 'EUR' });
  const asDate = date => new Date(date + 'T12:00:00Z');

  return {
    art,
    today: calendar.format(new Date()),
    money: amount => currency.format(amount / 100),
    key: show => [show.date, show.time, show.roomId].join('|'),
    label: value => labels.get(value) ?? value,
    weekday: date => weekday.format(asDate(date)).replace('.', ''),
    month: date => month.format(asDate(date)),
    shortDate: date => shortDate.format(asDate(date)),
    fullDate: date => fullDate.format(asDate(date)),
    expiry: date => expiry.format(asDate(date)),
  };
})();
