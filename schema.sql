-- Part 2: select an empty database before running this file.

-- 1) Users
CREATE TABLE Users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(100) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    address VARCHAR(100),
    name VARCHAR(100) NOT NULL,
    account_role ENUM('client', 'admin') NOT NULL,
    UNIQUE (user_id, account_role),
    CHECK (account_role IN ('client', 'admin')),
    CHECK (account_role <> 'client' OR REGEXP_LIKE(address, '[^[:space:]]') IS TRUE)
) ENGINE=InnoDB;

-- 2) Client (ISA from Users)
CREATE TABLE Client (
    user_id INT PRIMARY KEY,
    account_role ENUM('client', 'admin') NOT NULL DEFAULT 'client',
    CHECK (account_role = 'client'),
    FOREIGN KEY (user_id, account_role) REFERENCES Users(user_id, account_role)
) ENGINE=InnoDB;

-- 3) Administrator (ISA from Users)
CREATE TABLE Administrator (
    user_id INT PRIMARY KEY,
    account_role ENUM('client', 'admin') NOT NULL DEFAULT 'admin',
    CHECK (account_role = 'admin'),
    FOREIGN KEY (user_id, account_role) REFERENCES Users(user_id, account_role)
) ENGINE=InnoDB;

-- 4) Payment methods; the composite key validates ownership on purchases
CREATE TABLE Payment_Method (
    p_method_id INT NOT NULL AUTO_INCREMENT,
    client_id INT NOT NULL,
    payment_type VARCHAR(50) NOT NULL,
    card_number VARCHAR(50) NOT NULL,
    billing_address VARCHAR(100),
    expiring_date DATE NOT NULL,
    PRIMARY KEY (p_method_id),
    UNIQUE (p_method_id, client_id),
    FOREIGN KEY (client_id) REFERENCES Client(user_id) ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 5) Theaters
CREATE TABLE Theaters (
    room_id INT PRIMARY KEY,
    max_capacity INT NOT NULL,
    is_3D BOOLEAN NOT NULL DEFAULT FALSE,
    premium_sound BOOLEAN NOT NULL DEFAULT FALSE,
    CHECK (max_capacity > 0),
    CHECK (is_3D IN (0, 1)),
    CHECK (premium_sound IN (0, 1))
) ENGINE=InnoDB;

-- 6) Movies
CREATE TABLE Movies (
    movie_id INT PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    release_date DATE NOT NULL,
    running_time INT NOT NULL,
    description TEXT NOT NULL,
    original_language VARCHAR(100) NOT NULL,
    CHECK (running_time > 0),
    CHECK (REGEXP_LIKE(description, '[^[:space:]]'))
) ENGINE=InnoDB;

-- 7) The ER's multivalued genre attribute has one row per movie and genre.
CREATE TABLE Movie_Genres (
    movie_id INT NOT NULL,
    genre VARCHAR(100) NOT NULL,
    PRIMARY KEY (movie_id, genre),
    FOREIGN KEY (movie_id) REFERENCES Movies(movie_id) ON DELETE CASCADE,
    CHECK (REGEXP_LIKE(genre, '[^[:space:]]'))
) ENGINE=InnoDB;

-- 8) Movie Available Languages
CREATE TABLE Movie_Languages (
    movie_id INT NOT NULL,
    available_language VARCHAR(100) NOT NULL,
    PRIMARY KEY (movie_id, available_language),
    FOREIGN KEY (movie_id) REFERENCES Movies(movie_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 9) The screening key identifies a show within a theater.
-- movie_id and movie_language implement the shown relationship and its language.
CREATE TABLE Schedule (
    room_id INT NOT NULL,
    screening_date DATE NOT NULL,
    screening_time TIME NOT NULL,
    movie_language VARCHAR(100) NOT NULL,
    movie_id INT NOT NULL,
    PRIMARY KEY (room_id, screening_date, screening_time),
    FOREIGN KEY (room_id) REFERENCES Theaters(room_id) ON DELETE RESTRICT,
    FOREIGN KEY (movie_id, movie_language) REFERENCES Movie_Languages(movie_id, available_language) ON DELETE RESTRICT
) ENGINE=InnoDB;

-- 10) Purchases; referenced payment methods cannot be deleted
CREATE TABLE Ticket_Purchase (
    purchase_id INT AUTO_INCREMENT PRIMARY KEY,
    tot_amount DECIMAL(10,2) NOT NULL,
    ticket_sold INT NOT NULL,
    client_id INT NOT NULL,
    room_id INT NOT NULL,
    screening_date DATE NOT NULL,
    screening_time TIME NOT NULL,
    -- NULL represents a cash payment and is displayed as 'Cash' in purchase history.
    p_method_id INT NULL,
    FOREIGN KEY (client_id) REFERENCES Client(user_id) ON DELETE RESTRICT,
    FOREIGN KEY (room_id, screening_date, screening_time) REFERENCES Schedule(room_id, screening_date, screening_time) ON DELETE RESTRICT,
    FOREIGN KEY (p_method_id, client_id)
        REFERENCES Payment_Method(p_method_id, client_id) ON DELETE RESTRICT,
    CHECK (ticket_sold > 0),
    CHECK (tot_amount >= 0)
) ENGINE=InnoDB;

-- Sales are derived from purchases. Screenings without purchases have no row here.
CREATE VIEW Screening_Sales AS
SELECT room_id, screening_date, screening_time, SUM(ticket_sold) AS tickets_sold
FROM Ticket_Purchase
GROUP BY room_id, screening_date, screening_time;

-- Useful indexes
CREATE INDEX idx_movies_title ON Movies(title);
CREATE INDEX idx_schedule_datetime ON Schedule(screening_date, screening_time);
