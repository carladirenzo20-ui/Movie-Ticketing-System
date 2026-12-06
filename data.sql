-- Part 3: synthetic data. Run once after schema.sql.
-- Movie 9 tests the EUR 15 undiscounted price; room 99 tests the last seat.

-- 1) Users
INSERT INTO Users (user_id, email, password, address, name, account_role) VALUES
(1, 'carla.direnzo@email.it', 'Girasole84', 'Via Roma 10, Roma', 'Carla Direnzo', 'client'),
(2, 'yara.messina@email.it', 'Mareblu27', 'Corso Italia 22, Milano', 'Yara Messina', 'client'),
(3, 'alessandro.vertunni@email.it', 'Etna4Ever', 'Via Etnea 45, Catania', 'Alessandro Vertunni', 'client'),
(4, 'gabriele.agosta@email.it', 'Pizzafritta12', 'Via Toledo 12, Napoli', 'Gabriele Agosta', 'client'),
(5, 'eleonora.raimondo@email.it', 'Torri2Bo', 'Via Zamboni 5, Bologna', 'Eleonora Raimondo', 'client'),
(6, 'lorenzo.pazienza@email.it', 'Mole1863', 'Via Po 8, Torino', 'Lorenzo Pazienza', 'client'),
(7, 'franco.moreno@email.it', 'Ponte_Vecchio', 'Via Dante 15, Firenze', 'Franco Moreno', 'client'),
(8, 'carlo.soprano@email.it', 'Trastevere9', 'Via Toledo 20, Roma', 'Carlo Soprano', 'client'),
(99, 'admin@cinema.it', 'Sala99Admin!', 'Cinema Headquarters', 'Cinema Administrator', 'admin');

-- 2) Clients
INSERT INTO Client (user_id) VALUES (1), (2), (3), (4), (5), (6), (7), (8);

-- 3) Administrator
INSERT INTO Administrator (user_id) VALUES (99);

-- 4) Payment Methods
INSERT INTO Payment_Method (p_method_id, client_id, payment_type, card_number, billing_address, expiring_date) VALUES
(1, 1, 'Credit Card', '4532-XXXX-XXXX-1111', 'Via Roma 10, Roma', '2028-12-31'),
(2, 1, 'Credit Card', '4532-XXXX-XXXX-2345', 'Via Roma 10, Roma', '2029-01-31'),
(3, 2, 'Credit Card', '5412-XXXX-XXXX-2222', 'Corso Italia 22, Milano', '2027-06-30'),
(4, 3, 'Apple Pay', '3782-XXXX-XXXX-3333', 'Via Etnea 45, Catania', '2029-01-31'),
(5, 4, 'Credit Card', '4000-XXXX-XXXX-4444', 'Via Toledo 12, Napoli', '2026-11-30'),
(6, 5, 'Google Pay', '5588-XXXX-XXXX-5588', 'Via Zamboni 5, Bologna', '2028-09-30'),
(7, 7, 'Credit Card', '4000-XXXX-XXXX-7777', 'Via Dante 15, Firenze', '2028-05-31');

-- 5) Theaters
INSERT INTO Theaters (room_id, is_3D, max_capacity, premium_sound) VALUES
(1, FALSE, 100, FALSE),
(2, FALSE, 80, TRUE),
(99, TRUE, 10, FALSE);

-- 6) Movies
INSERT INTO Movies (movie_id, title, release_date, running_time, description, original_language) VALUES
(1, 'Inception', '2010-09-24', 148, 'A thief who steals corporate secrets through dreams.', 'English'),
(2, 'Avatar: The Way of Water', '2022-12-16', 192, 'Jake Sully lives with his newfound family.', 'English'),
(3, 'Parasite', '2019-11-07', 132, 'Two families from opposite social backgrounds.', 'Korean'),
(4, 'Amélie', '2001-04-25', 122, 'A young Parisian woman helps others.', 'French'),
(5, 'Interstellar', '2014-11-06', 169, 'A journey through a wormhole.', 'English'),
(7, 'Dune: Part Two', '2024-03-01', 166, 'Paul Atreides unites with the Fremen.', 'English'),
(8, 'Oppenheimer', '2023-07-21', 180, 'The story of J. Robert Oppenheimer.', 'English'),
(9, 'The Last Lantern', '2026-10-01', 100, 'A lighthouse keeper searches for her missing brother along a stormy coast.', 'English');

-- 7) Movie genres
INSERT INTO Movie_Genres (movie_id, genre) VALUES
(1, 'Science Fiction'), (1, 'Thriller'),
(2, 'Science Fiction'), (2, 'Adventure'),
(3, 'Thriller'), (3, 'Drama'),
(4, 'Comedy'), (4, 'Romance'),
(5, 'Science Fiction'), (5, 'Drama'),
(7, 'Science Fiction'), (7, 'Adventure'),
(8, 'Biography'), (8, 'Drama'),
(9, 'Drama');

-- 8) Movie Available Languages
INSERT INTO Movie_Languages (movie_id, available_language) VALUES
(1, 'English'), (1, 'Italian'),
(2, 'English'), (2, 'Italian'),
(3, 'Korean'), (3, 'Italian'),
(4, 'French'), (4, 'Italian'),
(5, 'English'), (5, 'Italian'),
(7, 'English'), (7, 'Italian'),
(8, 'English'), (8, 'Italian'),
(9, 'English'), (9, 'Italian');

-- 9) Schedule
INSERT INTO Schedule (room_id, screening_date, screening_time, movie_language, movie_id) VALUES
(1, '2026-11-15', '15:30:00', 'English', 1),
(2, '2026-11-15', '18:30:00', 'Italian', 1),
(99, '2026-11-15', '19:30:00', 'English', 2),
(2, '2026-11-16', '16:00:00', 'Korean', 3),
(1, '2026-11-17', '17:00:00', 'English', 5),
(99, '2026-11-25', '21:00:00', 'English', 7),
(1, '2026-11-18', '16:00:00', 'English', 1),
(2, '2026-11-18', '18:00:00', 'Italian', 7),
(99, '2026-11-19', '14:00:00', 'English', 8),
(2, '2026-11-19', '19:00:00', 'Italian', 2),
(1, '2026-11-21', '18:00:00', 'Korean', 3),
(2, '2026-11-22', '20:00:00', 'French', 4),
(1, '2026-11-23', '16:00:00', 'English', 9);

-- 10) Ticket Purchases
INSERT INTO Ticket_Purchase (purchase_id, tot_amount, ticket_sold, client_id, room_id, screening_date, screening_time, p_method_id) VALUES
(1, 24.00, 2, 1, 1, '2026-11-15', '15:30:00', 1),
(2, 14.40, 1, 1, 2, '2026-11-15', '18:30:00', 2),
(3, 12.00, 1, 2, 1, '2026-11-15', '15:30:00', 3),
(4, 32.00, 2, 2, 99, '2026-11-15', '19:30:00', 3),
(5, 28.80, 2, 3, 2, '2026-11-16', '16:00:00', 4),
(6, 12.00, 1, 4, 1, '2026-11-17', '17:00:00', 5),
(7, 72.00, 5, 6, 2, '2026-11-16', '16:00:00', NULL),
(8, 144.00, 9, 5, 99, '2026-11-25', '21:00:00', 6);
