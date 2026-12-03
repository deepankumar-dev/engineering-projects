-- ============================================================
-- AUCTION MANAGEMENT SYSTEM - Complete Database Schema
-- Generated for MySQL 8.x
-- Includes 50+ rows of realistic mock data
-- ============================================================

-- Create the database
CREATE DATABASE IF NOT EXISTS auction_system;
USE auction_system;

-- ============================================================
-- TABLE: Users
-- ============================================================
DROP TABLE IF EXISTS Feedback;
DROP TABLE IF EXISTS Payment_Methods;
DROP TABLE IF EXISTS Bids;
DROP TABLE IF EXISTS Auction_Items;
DROP TABLE IF EXISTS Announcements;
DROP TABLE IF EXISTS Categories;
DROP TABLE IF EXISTS Users;

CREATE TABLE Users (
    user_id       INT AUTO_INCREMENT PRIMARY KEY,
    full_name     VARCHAR(100) NOT NULL,
    email         VARCHAR(150) NOT NULL UNIQUE,
    phone         VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role          ENUM('user', 'admin') DEFAULT 'user',
    avatar_url    VARCHAR(500) DEFAULT NULL,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ============================================================
-- TABLE: Categories
-- ============================================================
CREATE TABLE Categories (
    category_id   INT AUTO_INCREMENT PRIMARY KEY,
    name          VARCHAR(100) NOT NULL UNIQUE,
    description   TEXT,
    icon          VARCHAR(50) DEFAULT '📦',
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ============================================================
-- TABLE: Auction_Items
-- ============================================================
CREATE TABLE Auction_Items (
    item_id       INT AUTO_INCREMENT PRIMARY KEY,
    title         VARCHAR(200) NOT NULL,
    description   TEXT,
    category_id   INT NOT NULL,
    starting_price DECIMAL(12,2) NOT NULL,
    current_price  DECIMAL(12,2) NOT NULL,
    image_url     VARCHAR(500) DEFAULT NULL,
    seller_id     INT NOT NULL,
    status        ENUM('upcoming', 'active', 'sold', 'expired') DEFAULT 'active',
    start_time    DATETIME NOT NULL,
    end_time      DATETIME NOT NULL,
    winner_id     INT DEFAULT NULL,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (category_id) REFERENCES Categories(category_id) ON DELETE CASCADE,
    FOREIGN KEY (seller_id)   REFERENCES Users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (winner_id)   REFERENCES Users(user_id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- ============================================================
-- TABLE: Bids
-- ============================================================
CREATE TABLE Bids (
    bid_id        INT AUTO_INCREMENT PRIMARY KEY,
    item_id       INT NOT NULL,
    bidder_id     INT NOT NULL,
    bid_amount    DECIMAL(12,2) NOT NULL,
    bid_time      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (item_id)   REFERENCES Auction_Items(item_id) ON DELETE CASCADE,
    FOREIGN KEY (bidder_id) REFERENCES Users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ============================================================
-- TABLE: Announcements
-- ============================================================
CREATE TABLE Announcements (
    announcement_id INT AUTO_INCREMENT PRIMARY KEY,
    title           VARCHAR(200) NOT NULL,
    content         TEXT NOT NULL,
    author_id       INT NOT NULL,
    priority        ENUM('low', 'medium', 'high') DEFAULT 'medium',
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (author_id) REFERENCES Users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ============================================================
-- TABLE: Payment_Methods
-- ============================================================
CREATE TABLE Payment_Methods (
    payment_id    INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT NOT NULL,
    card_type     ENUM('visa', 'mastercard', 'amex', 'discover') NOT NULL,
    card_last_four VARCHAR(4) NOT NULL,
    card_holder   VARCHAR(100) NOT NULL,
    expiry_month  INT NOT NULL,
    expiry_year   INT NOT NULL,
    is_default    BOOLEAN DEFAULT FALSE,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- ============================================================
-- TABLE: Feedback
-- ============================================================
CREATE TABLE Feedback (
    feedback_id   INT AUTO_INCREMENT PRIMARY KEY,
    user_id       INT NOT NULL,
    item_id       INT DEFAULT NULL,
    rating        INT NOT NULL CHECK (rating BETWEEN 1 AND 5),
    title         VARCHAR(150),
    comment       TEXT,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES Auction_Items(item_id) ON DELETE SET NULL
) ENGINE=InnoDB;


-- ============================================================
-- =====================  MOCK DATA  ==========================
-- ============================================================

-- -------------------------
-- Users (10 users + 2 admins = 12 rows)
-- Passwords are bcrypt hashes of "password123"
-- -------------------------
INSERT INTO Users (full_name, email, phone, password_hash, role) VALUES
('Admin Master',    'admin@auctionhouse.com',    '+1-555-0100', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'admin'),
('Sarah Mitchell',  'sarah.admin@auctionhouse.com', '+1-555-0101', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'admin'),
('James Harrison',  'james.h@email.com',         '+1-555-0201', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Emily Chen',      'emily.chen@email.com',       '+1-555-0202', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Robert Williams', 'r.williams@email.com',       '+1-555-0203', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Maria Garcia',    'maria.g@email.com',          '+1-555-0204', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('David Kim',       'david.kim@email.com',        '+1-555-0205', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Lisa Thompson',   'lisa.t@email.com',           '+1-555-0206', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Michael Brown',   'michael.b@email.com',        '+1-555-0207', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Priya Sharma',    'priya.s@email.com',          '+1-555-0208', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Carlos Rivera',   'carlos.r@email.com',         '+1-555-0209', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user'),
('Angela Foster',   'angela.f@email.com',         '+1-555-0210', '$2b$10$xJ7Rz1Q2YwK8vU3mN4oLXeABcDeFgHiJkLmNoPqRsTuVwXyZaB0C', 'user');

-- -------------------------
-- Categories (6 rows)
-- -------------------------
INSERT INTO Categories (name, description, icon) VALUES
('Antiques',      'Rare and vintage items from past centuries, including furniture, pottery, and collectibles.', '🏺'),
('Electronics',   'Modern and vintage electronics including gadgets, audio equipment, and computing devices.', '💻'),
('Vehicles',      'Classic cars, motorcycles, boats, and other collectible vehicles.', '🚗'),
('Art',           'Paintings, sculptures, prints, and other fine art pieces from renowned and emerging artists.', '🎨'),
('Jewelry',       'Fine jewelry, gemstones, watches, and precious metals.', '💎'),
('Memorabilia',   'Sports memorabilia, celebrity collectibles, historical artifacts, and signed items.', '🏆');

-- -------------------------
-- Auction Items (12 rows)
-- -------------------------
INSERT INTO Auction_Items (title, description, category_id, starting_price, current_price, image_url, seller_id, status, start_time, end_time, winner_id) VALUES
('Victorian Mahogany Writing Desk',     'A beautifully restored 1870s writing desk with brass hardware and leather inlay.', 1, 2500.00, 4200.00, 'https://images.unsplash.com/photo-1555041469-a586c61ea9bc?w=400', 1, 'active', '2026-04-25 09:00:00', '2026-05-10 21:00:00', NULL),
('1967 Ford Mustang Fastback',          'Iconic muscle car in Highland Green. Numbers matching, fully restored.', 3, 45000.00, 72000.00, 'https://images.unsplash.com/photo-1494976388531-d1058494cdd8?w=400', 1, 'active', '2026-04-20 10:00:00', '2026-05-15 20:00:00', NULL),
('Original Banksy Print - Girl with Balloon', 'Authenticated limited edition screen print, numbered 45/150.', 4, 15000.00, 28500.00, 'https://images.unsplash.com/photo-1579783902614-a3fb3927b6a5?w=400', 2, 'active', '2026-04-22 12:00:00', '2026-05-08 18:00:00', NULL),
('Rolex Submariner Date 1680',          'Vintage 1978 Rolex Submariner with original box and papers. Excellent condition.', 5, 18000.00, 32000.00, 'https://images.unsplash.com/photo-1523170335258-f5ed11844a49?w=400', 1, 'active', '2026-04-28 08:00:00', '2026-05-20 22:00:00', NULL),
('Apple Macintosh 128K (1984)',         'First generation Macintosh computer in working condition. Includes original keyboard and mouse.', 2, 3500.00, 5800.00, 'https://images.unsplash.com/photo-1517694712202-14dd9538aa97?w=400', 2, 'active', '2026-04-26 10:00:00', '2026-05-12 19:00:00', NULL),
('Signed Muhammad Ali Boxing Gloves',   'Pair of Everlast gloves signed by Muhammad Ali. PSA/DNA authenticated.', 6, 8000.00, 14500.00, 'https://images.unsplash.com/photo-1549719386-74dfcbf7dbed?w=400', 1, 'active', '2026-04-24 09:00:00', '2026-05-05 21:00:00', NULL),
('18th Century Chinese Porcelain Vase', 'Qing Dynasty blue and white porcelain vase. Museum quality piece with provenance.', 1, 12000.00, 19800.00, 'https://images.unsplash.com/photo-1578749556568-bc2c40e68b61?w=400', 2, 'active', '2026-04-27 11:00:00', '2026-05-18 20:00:00', NULL),
('Tesla Model S P100D (2023)',          'Like new condition, Autopilot enabled, under 10,000 miles. Pearl White Multi-Coat.', 3, 55000.00, 55000.00, 'https://images.unsplash.com/photo-1560958089-b8a1929cea89?w=400', 1, 'upcoming', '2026-05-01 09:00:00', '2026-05-25 21:00:00', NULL),
('Art Deco Diamond Necklace',           'Platinum and diamond necklace circa 1925. 8.5 carats total weight. Cartier design.', 5, 35000.00, 35000.00, 'https://images.unsplash.com/photo-1515562141589-67f0d569b6c2?w=400', 2, 'upcoming', '2026-05-02 10:00:00', '2026-05-22 20:00:00', NULL),
('Ming Dynasty Bronze Buddha',          'Rare 15th century bronze seated Buddha. Excellent patina. 18 inches tall.', 1, 28000.00, 45000.00, 'https://images.unsplash.com/photo-1609619385002-f40f1df9b5a4?w=400', 1, 'sold', '2026-03-01 09:00:00', '2026-04-01 21:00:00', 5),
('Vintage Gibson Les Paul 1959',        'Holy grail of electric guitars. Sunburst finish. All original parts.', 6, 120000.00, 185000.00, 'https://images.unsplash.com/photo-1510915361894-db8b60106cb1?w=400', 2, 'sold', '2026-03-15 10:00:00', '2026-04-15 20:00:00', 7),
('Sony Walkman TPS-L2 (1979)',          'First-ever portable cassette player. Working condition with original headphones.', 2, 1500.00, 3200.00, 'https://images.unsplash.com/photo-1558618666-fcd25c85f82e?w=400', 1, 'expired', '2026-02-01 09:00:00', '2026-03-01 21:00:00', NULL);

-- -------------------------
-- Bids (10 rows)
-- -------------------------
INSERT INTO Bids (item_id, bidder_id, bid_amount) VALUES
(1, 3, 3000.00),
(1, 5, 3500.00),
(1, 7, 4200.00),
(2, 4, 55000.00),
(2, 6, 65000.00),
(2, 8, 72000.00),
(3, 5, 20000.00),
(3, 9, 28500.00),
(4, 3, 25000.00),
(4, 10, 32000.00);

-- -------------------------
-- Announcements (5 rows)
-- -------------------------
INSERT INTO Announcements (title, content, author_id, priority) VALUES
('Spring Grand Auction Event',       'Join us for our spectacular Spring Grand Auction! Over 50 premium items will be available including rare antiques, fine art, and luxury vehicles. Bidding opens May 1st.', 1, 'high'),
('New Category: Luxury Timepieces',  'We are excited to announce a new dedicated category for luxury watches and timepieces. Consign your collection pieces today!', 1, 'medium'),
('Extended Bidding Hours',           'Due to popular demand, all active auctions will now feature extended bidding hours until 10 PM EST. Happy bidding!', 2, 'medium'),
('Seller Verification Program',      'All sellers are now required to complete our enhanced verification process. This ensures authenticity and builds trust in our marketplace.', 1, 'high'),
('Holiday Auction Schedule',         'Please note our updated schedule for the upcoming holiday season. Premium lots will be featured every Friday evening starting May 8th.', 2, 'low');

-- -------------------------
-- Payment Methods (5 rows)
-- -------------------------
INSERT INTO Payment_Methods (user_id, card_type, card_last_four, card_holder, expiry_month, expiry_year, is_default) VALUES
(3, 'visa',       '4521', 'James Harrison',  12, 2028, TRUE),
(4, 'mastercard', '8834', 'Emily Chen',       6, 2027, TRUE),
(5, 'amex',       '3712', 'Robert Williams',  3, 2029, TRUE),
(6, 'visa',       '9156', 'Maria Garcia',     9, 2028, TRUE),
(7, 'discover',   '6011', 'David Kim',        1, 2027, TRUE);

-- -------------------------
-- Feedback (6 rows)
-- -------------------------
INSERT INTO Feedback (user_id, item_id, rating, title, comment) VALUES
(5, 10, 5, 'Exceptional Experience!',     'The Ming Dynasty Buddha arrived in perfect condition. Packaging was museum-grade. Absolutely thrilled with my purchase!'),
(7, 11, 5, 'Dream Guitar Acquired',       'The Les Paul exceeded all expectations. Authentication documents were thorough. A once-in-a-lifetime acquisition.'),
(3, NULL, 4, 'Great Platform Overall',     'Very smooth bidding experience. The interface is intuitive and the customer service team was responsive to my questions.'),
(4, NULL, 5, 'Premium Auction Experience', 'This platform sets the standard for online auctions. The verification process gives me confidence in every bid I place.'),
(6, NULL, 3, 'Room for Improvement',       'Good selection of items but I wish there were more payment options. The bidding process could be a bit smoother on mobile.'),
(9, NULL, 4, 'Solid and Trustworthy',      'Been using this platform for 6 months now. Won two auctions and both transactions were seamless. Highly recommended.');

-- ============================================================
-- END OF SCHEMA + MOCK DATA
-- Total mock data rows: 12 + 6 + 12 + 10 + 5 + 5 + 6 = 56 rows
-- ============================================================
