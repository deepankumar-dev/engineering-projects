USE auction_system;

-- Fix charset on the database and all tables
ALTER DATABASE auction_system CHARACTER SET = utf8mb4 COLLATE = utf8mb4_unicode_ci;
ALTER TABLE Categories CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER TABLE Auction_Items CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER TABLE Users CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER TABLE Bids CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER TABLE Announcements CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER TABLE Payment_Methods CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
ALTER TABLE Feedback CONVERT TO CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- Re-insert categories with correct emoji icons
DELETE FROM Categories;
INSERT INTO Categories (category_id, name, description, icon) VALUES
(1, 'Antiques',    'Rare and vintage items from past centuries, including furniture, pottery, and collectibles.', '🏺'),
(2, 'Electronics', 'Modern and vintage electronics including gadgets, audio equipment, and computing devices.', '💻'),
(3, 'Vehicles',    'Classic cars, motorcycles, boats, and other collectible vehicles.', '🚗'),
(4, 'Art',         'Paintings, sculptures, prints, and other fine art pieces from renowned and emerging artists.', '🎨'),
(5, 'Jewelry',     'Fine jewelry, gemstones, watches, and precious metals.', '💎'),
(6, 'Memorabilia', 'Sports memorabilia, celebrity collectibles, historical artifacts, and signed items.', '🏆');

-- Verify
SELECT category_id, name, icon FROM Categories;
