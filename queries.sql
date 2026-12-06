-- Part 4: five queries. Run this file in the selected cinema database.

-- QUERY 1: Search screenings by movie title (joins, filtering and ordering).
SELECT M.title, S.screening_date, S.screening_time, S.movie_language, T.room_id
FROM Movies M
JOIN Schedule S ON M.movie_id = S.movie_id
JOIN Theaters T ON S.room_id = T.room_id
WHERE M.title LIKE '%Inception%'
ORDER BY S.screening_date ASC, S.screening_time ASC;

-- QUERY 2: Parameterized purchase history, also executed by Client.prev_purch.
-- EXECUTE passes the sample client ID to the ? placeholder.
SET @client_id = 1;
PREPARE purchase_history FROM
    'SELECT p.tot_amount, p.ticket_sold,
            CASE WHEN pm.payment_type IS NULL THEN ''Cash'' ELSE pm.payment_type END AS payment_type,
            p.screening_date, p.screening_time
     FROM Ticket_Purchase p LEFT JOIN Payment_Method pm ON pm.p_method_id = p.p_method_id
     WHERE p.client_id = ?
     ORDER BY p.screening_date DESC, p.screening_time DESC';
EXECUTE purchase_history USING @client_id;
DEALLOCATE PREPARE purchase_history;

-- QUERY 3: Revenue by movie, including movies with no purchases.
-- The administrator analytic executes this three-table aggregate query.
SELECT M.title, COUNT(P.purchase_id) AS purchases,
       SUM(CASE WHEN P.tot_amount IS NULL THEN 0 ELSE P.tot_amount END) AS revenue
FROM Movies M
LEFT JOIN Schedule S ON M.movie_id = S.movie_id
LEFT JOIN Ticket_Purchase P
    ON S.room_id = P.room_id
    AND S.screening_date = P.screening_date
    AND S.screening_time = P.screening_time
GROUP BY M.movie_id, M.title
ORDER BY revenue DESC;

-- QUERY 4: Remaining seats from a chosen date.
SELECT M.title, S.screening_date, S.screening_time, T.room_id, T.max_capacity,
       CASE WHEN sales.tickets_sold IS NULL THEN T.max_capacity
            ELSE T.max_capacity - sales.tickets_sold END AS available_seats
FROM Schedule S
JOIN Movies M ON S.movie_id = M.movie_id
JOIN Theaters T ON S.room_id = T.room_id
LEFT JOIN Screening_Sales sales
  ON sales.room_id = S.room_id AND sales.screening_date = S.screening_date
 AND sales.screening_time = S.screening_time
WHERE S.screening_date >= '2026-11-19'
ORDER BY available_seats ASC, S.screening_date ASC, S.screening_time ASC;

-- QUERY 5: Clients who purchased more than one ticket (GROUP BY and HAVING).
SELECT U.name, SUM(P.ticket_sold) AS total_tickets, SUM(P.tot_amount) AS total_spent
FROM Users U
JOIN Ticket_Purchase P ON U.user_id = P.client_id
GROUP BY U.user_id, U.name
HAVING SUM(P.ticket_sold) > 1
ORDER BY total_spent DESC;
