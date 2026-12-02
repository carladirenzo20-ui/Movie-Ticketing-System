-- Copy the previous cinema_db into the selected empty database created by schema.sql.
-- Run in batch mode without --force so a failed insert aborts the transaction.
START TRANSACTION;

INSERT INTO Users (user_id, email, password, address, name, account_role)
SELECT user_id, email, password, address, name, account_role FROM cinema_db.Users;

INSERT INTO Client (user_id)
SELECT user_id FROM cinema_db.Client;

INSERT INTO Administrator (user_id)
SELECT user_id FROM cinema_db.Administrator;

INSERT INTO Payment_Method
    (p_method_id, client_id, payment_type, card_number, billing_address, expiring_date)
SELECT p_method_id, client_id, payment_type, card_number, billing_address, expiring_date
FROM cinema_db.Payment_Method;

INSERT INTO Theaters (room_id, max_capacity, is_3D, premium_sound)
SELECT room_id, max_capacity, is_3D, premium_sound FROM cinema_db.Theaters;

INSERT INTO Movies (movie_id, title, release_date, running_time, description, original_language)
SELECT movie_id, title, release_date, running_time, description, original_language
FROM cinema_db.Movies;

INSERT INTO Movie_Genres (movie_id, genre)
SELECT movie_id, genre FROM cinema_db.Movie_Genres;

INSERT INTO Movie_Languages (movie_id, available_language)
SELECT movie_id, available_language FROM cinema_db.Movie_Languages;

INSERT INTO Schedule (room_id, screening_date, screening_time, movie_language, movie_id)
SELECT room_id, screening_date, screening_time, movie_language, movie_id
FROM cinema_db.Schedule;

INSERT INTO Ticket_Purchase
    (purchase_id, tot_amount, ticket_sold, client_id, room_id, screening_date,
     screening_time, p_method_id)
SELECT purchase_id, tot_amount, ticket_sold, client_id, room_id, screening_date,
       screening_time, p_method_id
FROM cinema_db.Ticket_Purchase;

COMMIT;

-- Review any legacy counter that disagrees with the copied purchases.
SELECT s.room_id, s.screening_date, s.screening_time, s.tickets_sold AS old_count,
       COALESCE(sales.tickets_sold, 0) AS tickets_in_purchases
FROM cinema_db.Schedule s
LEFT JOIN Screening_Sales sales USING (room_id, screening_date, screening_time)
WHERE s.tickets_sold <> COALESCE(sales.tickets_sold, 0);
