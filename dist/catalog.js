// Catalog, rooms, and pricing rules adapted from the original cinema database.
const Cinema = (() => {
  const movies = [
    { id: 1, title: 'Inception', image: 'inception.jpg', released: '2010-09-24', minutes: 148, genres: ['Fantascienza', 'Thriller'], languages: ['Italiano', 'Inglese'], description: 'Un ladro capace di entrare nei sogni riceve un incarico diverso dal solito: piantare un’idea nella mente di un’altra persona.' },
    { id: 5, title: 'Interstellar', image: 'interstellar.jpg', released: '2014-11-06', minutes: 169, genres: ['Fantascienza', 'Drammatico'], languages: ['Italiano', 'Inglese'], description: 'Un gruppo di astronauti attraversa un wormhole alla ricerca di una nuova casa per l’umanità.' },
    { id: 3, title: 'Parasite', image: 'parasite.jpg', released: '2019-11-07', minutes: 132, genres: ['Thriller', 'Drammatico'], languages: ['Italiano', 'Coreano'], description: 'L’incontro tra due famiglie di estrazione sociale opposta mette in moto una catena di eventi inattesi.' },
    { id: 2, title: 'Avatar: La via dell’acqua', image: 'avatar.jpg', released: '2022-12-16', minutes: 192, genres: ['Fantascienza', 'Avventura'], languages: ['Italiano', 'Inglese'], description: 'Jake Sully e la sua famiglia lasciano la foresta per cercare rifugio tra i clan del mare di Pandora.' },
    { id: 8, title: 'Oppenheimer', image: 'oppenheimer.jpg', released: '2023-07-21', minutes: 180, genres: ['Biografico', 'Drammatico'], languages: ['Italiano', 'Inglese'], description: 'Il fisico J. Robert Oppenheimer guida il Progetto Manhattan e affronta le conseguenze della propria scoperta.' },
    { id: 7, title: 'Dune: Parte Due', image: 'dune.jpg', released: '2024-03-01', minutes: 166, genres: ['Fantascienza', 'Avventura'], languages: ['Italiano', 'Inglese'], description: 'Su Arrakis, Paul Atreides si unisce ai Fremen e affronta le conseguenze del proprio destino.' },
    { id: 4, title: 'Amélie', image: 'amelie.jpg', released: '2001-04-25', minutes: 122, genres: ['Commedia', 'Romantico'], languages: ['Italiano', 'Francese'], description: 'A Montmartre, una giovane cameriera decide di cambiare in segreto la vita delle persone che la circondano.' },
    { id: 9, title: 'The Last Lantern', released: '2026-10-01', minutes: 100, genres: ['Drammatico'], languages: ['Italiano', 'Inglese'], description: 'Un film immaginario del catalogo demo, incluso per mostrare la tariffa intera di una nuova uscita.' },
  ];
  const rooms = [
    { id: 1, capacity: 100, format: '2D', surcharge: 0 },
    { id: 2, capacity: 80, format: 'Audio premium', surcharge: 300 },
    { id: 99, capacity: 10, format: '3D', surcharge: 500 },
  ];
  const movieById = new Map(movies.map(movie => [movie.id, movie]));
  const roomById = new Map(rooms.map(room => [room.id, room]));
  const payments = ['In cassa', 'Carta demo'];
  const timezone = 'Europe/Rome';
  const calendar = new Intl.DateTimeFormat('sv-SE', { timeZone: timezone, year: 'numeric', month: '2-digit', day: '2-digit' });
  const weekday = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', weekday: 'short' });
  const shortDate = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', weekday: 'short', day: 'numeric', month: 'short' });
  const fullDate = new Intl.DateTimeFormat('it-IT', { timeZone: 'UTC', weekday: 'long', day: 'numeric', month: 'long' });
  const currency = new Intl.NumberFormat('it-IT', { style: 'currency', currency: 'EUR' });

  const today = calendar.format(new Date());
  const asDate = date => new Date(date + 'T12:00:00Z');
  const money = cents => currency.format(cents / 100);
  const minutes = time => Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5));
  const key = show => [show.date, show.time, show.roomId].join('|');

  function shift(date, days) {
    const value = asDate(date);
    value.setUTCDate(value.getUTCDate() + days);
    return value.toISOString().slice(0, 10);
  }

  const week = Array.from({ length: 7 }, (_, index) => shift(today, index));
  const slots = [[1, '15:15'], [2, '17:00'], [1, '19:30'], [99, '14:30'], [2, '13:15'], [2, '20:30'], [1, '11:15'], [2, '10:00'], [99, '18:30']];
  function showsForDate(date) {
    const weekdayIndex = asDate(date).getUTCDay();
    return slots.map(([roomId, time], index) => {
      const movie = movies[index === 8 ? 5 : index];
      return {
        date, time, roomId, movieId: movie.id,
        language: movie.languages[(index + weekdayIndex) % movie.languages.length],
        demoSold: roomId === 99 ? (index === 8 ? 9 : 2 + weekdayIndex % 4) : 14 + (weekdayIndex * 7 + index * 3) % 29,
      };
    });
  }

  function price(show) {
    const year = Number(show.date.slice(0, 4)) - 2;
    const month = Number(show.date.slice(5, 7));
    const day = Math.min(Number(show.date.slice(8)), new Date(Date.UTC(year, month, 0)).getUTCDate());
    const threshold = `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
    const standard = 1500 + roomById.get(show.roomId).surcharge;
    return movieById.get(show.movieId).released < threshold ? standard * 80 / 100 : standard;
  }

  function sold(show, orders) {
    return show.demoSold + orders.reduce((total, order) => order.showKey === key(show) ? total + order.count : total, 0);
  }

  function remaining(show, orders) {
    return Math.max(roomById.get(show.roomId).capacity - sold(show, orders), 0);
  }

  return {
    movies, rooms, payments, movieById, roomById, today, week, showsForDate, key, price, sold, remaining, minutes, money,
    weekday: date => weekday.format(asDate(date)).replace('.', ''),
    shortDate: date => shortDate.format(asDate(date)),
    fullDate: date => fullDate.format(asDate(date)),
  };
})();
