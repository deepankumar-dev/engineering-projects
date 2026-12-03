require('dotenv').config();
const express = require('express');
const mysql = require('mysql2/promise');
const bcrypt = require('bcrypt');
const cors = require('cors');
const path = require('path');

const app = express();
const PORT = process.env.PORT || 3000;

app.use(cors());
app.use(express.json());
app.use(express.static(path.join(__dirname, '..', 'frontend')));

const pool = mysql.createPool({
    host: process.env.DB_HOST || 'localhost',
    user: process.env.DB_USER || 'root',
    password: process.env.DB_PASSWORD || '',
    database: process.env.DB_NAME || 'auction_system',
    port: process.env.DB_PORT || 3306,
    waitForConnections: true,
    connectionLimit: 10,
    charset: 'utf8mb4'
});

(async () => {
    try {
        const conn = await pool.getConnection();
        console.log('✅ MySQL Connected');
        conn.release();
    } catch (err) {
        console.error('❌ MySQL Connection Failed:', err.message);
    }
})();

// AUTH
app.post('/api/auth/register', async (req, res) => {
    try {
        const { full_name, email, phone, password } = req.body;
        if (!full_name || !email || !phone || !password) return res.status(400).json({ error: 'All fields required' });
        const [existing] = await pool.query('SELECT user_id FROM Users WHERE email = ?', [email]);
        if (existing.length > 0) return res.status(409).json({ error: 'Email already registered' });
        const hash = await bcrypt.hash(password, 10);
        const [result] = await pool.query('INSERT INTO Users (full_name, email, phone, password_hash, role) VALUES (?,?,?,?,?)', [full_name, email, phone, hash, 'user']);
        res.status(201).json({ message: 'Account created', user: { user_id: result.insertId, full_name, email, role: 'user' } });
    } catch (err) { res.status(500).json({ error: 'Registration failed' }); }
});

app.post('/api/auth/login', async (req, res) => {
    try {
        const { email, password } = req.body;
        if (!email || !password) return res.status(400).json({ error: 'Email and password required' });
        const [rows] = await pool.query('SELECT * FROM Users WHERE email = ?', [email]);
        if (rows.length === 0) return res.status(401).json({ error: 'Invalid credentials' });
        const user = rows[0];
        const valid = await bcrypt.compare(password, user.password_hash);
        if (!valid) return res.status(401).json({ error: 'Invalid credentials' });
        res.json({ message: 'Login successful', user: { user_id: user.user_id, full_name: user.full_name, email: user.email, phone: user.phone, role: user.role } });
    } catch (err) { res.status(500).json({ error: 'Login failed' }); }
});

// USERS
app.get('/api/users', async (req, res) => {
    try { const [rows] = await pool.query('SELECT user_id, full_name, email, phone, role, created_at FROM Users ORDER BY created_at DESC'); res.json(rows); }
    catch (err) { res.status(500).json({ error: 'Failed to fetch users' }); }
});
app.delete('/api/users/:id', async (req, res) => {
    try { const [r] = await pool.query('DELETE FROM Users WHERE user_id = ? AND role != ?', [req.params.id, 'admin']); if (r.affectedRows === 0) return res.status(404).json({ error: 'Not found or admin' }); res.json({ message: 'User deleted' }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// CATEGORIES
app.get('/api/categories', async (req, res) => {
    try { const [rows] = await pool.query('SELECT * FROM Categories ORDER BY name'); res.json(rows); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.post('/api/categories', async (req, res) => {
    try { const { name, description, icon } = req.body; const [r] = await pool.query('INSERT INTO Categories (name, description, icon) VALUES (?,?,?)', [name, description || '', icon || '📦']); res.status(201).json({ message: 'Created', category_id: r.insertId }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.delete('/api/categories/:id', async (req, res) => {
    try { await pool.query('DELETE FROM Categories WHERE category_id = ?', [req.params.id]); res.json({ message: 'Deleted' }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// ITEMS
app.get('/api/items', async (req, res) => {
    try {
        const { status, category_id } = req.query;
        let q = 'SELECT ai.*, c.name as category_name, c.icon as category_icon, u.full_name as seller_name, w.full_name as winner_name FROM Auction_Items ai JOIN Categories c ON ai.category_id = c.category_id JOIN Users u ON ai.seller_id = u.user_id LEFT JOIN Users w ON ai.winner_id = w.user_id';
        const conds = [], params = [];
        if (status) { conds.push('ai.status = ?'); params.push(status); }
        if (category_id) { conds.push('ai.category_id = ?'); params.push(category_id); }
        if (conds.length) q += ' WHERE ' + conds.join(' AND ');
        q += ' ORDER BY ai.created_at DESC';
        const [rows] = await pool.query(q, params);
        res.json(rows);
    } catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.get('/api/items/:id', async (req, res) => {
    try { const [rows] = await pool.query('SELECT ai.*, c.name as category_name, c.icon as category_icon, u.full_name as seller_name FROM Auction_Items ai JOIN Categories c ON ai.category_id = c.category_id JOIN Users u ON ai.seller_id = u.user_id WHERE ai.item_id = ?', [req.params.id]); if (!rows.length) return res.status(404).json({ error: 'Not found' }); res.json(rows[0]); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.post('/api/items', async (req, res) => {
    try {
        const { title, description, category_id, starting_price, image_url, seller_id, status, start_time, end_time } = req.body;
        if (!title || !category_id || !starting_price || !start_time || !end_time) return res.status(400).json({ error: 'Missing required fields' });
        const [r] = await pool.query('INSERT INTO Auction_Items (title, description, category_id, starting_price, current_price, image_url, seller_id, status, start_time, end_time) VALUES (?,?,?,?,?,?,?,?,?,?)', [title, description || '', category_id, starting_price, starting_price, image_url || null, seller_id || 1, status || 'active', start_time, end_time]);
        res.status(201).json({ message: 'Item created', item_id: r.insertId });
    } catch (err) { console.error(err); res.status(500).json({ error: 'Failed' }); }
});
app.delete('/api/items/:id', async (req, res) => {
    try { await pool.query('DELETE FROM Auction_Items WHERE item_id = ?', [req.params.id]); res.json({ message: 'Deleted' }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// BIDS
app.get('/api/bids/:itemId', async (req, res) => {
    try { const [rows] = await pool.query('SELECT b.*, u.full_name as bidder_name FROM Bids b JOIN Users u ON b.bidder_id = u.user_id WHERE b.item_id = ? ORDER BY b.bid_amount DESC', [req.params.itemId]); res.json(rows); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.post('/api/bids', async (req, res) => {
    try {
        const { item_id, bidder_id, bid_amount } = req.body;
        if (!item_id || !bidder_id || !bid_amount) return res.status(400).json({ error: 'All fields required' });
        const [items] = await pool.query('SELECT * FROM Auction_Items WHERE item_id = ? AND status = ?', [item_id, 'active']);
        if (!items.length) return res.status(400).json({ error: 'Item not available' });
        if (parseFloat(bid_amount) <= parseFloat(items[0].current_price)) return res.status(400).json({ error: `Bid must exceed $${items[0].current_price}` });
        await pool.query('INSERT INTO Bids (item_id, bidder_id, bid_amount) VALUES (?,?,?)', [item_id, bidder_id, bid_amount]);
        await pool.query('UPDATE Auction_Items SET current_price = ? WHERE item_id = ?', [bid_amount, item_id]);
        res.status(201).json({ message: 'Bid placed!', new_price: bid_amount });
    } catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// ANNOUNCEMENTS
app.get('/api/announcements', async (req, res) => {
    try { const [rows] = await pool.query('SELECT a.*, u.full_name as author_name FROM Announcements a JOIN Users u ON a.author_id = u.user_id ORDER BY a.created_at DESC'); res.json(rows); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.post('/api/announcements', async (req, res) => {
    try { const { title, content, author_id, priority } = req.body; const [r] = await pool.query('INSERT INTO Announcements (title, content, author_id, priority) VALUES (?,?,?,?)', [title, content, author_id, priority || 'medium']); res.status(201).json({ message: 'Created', announcement_id: r.insertId }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.delete('/api/announcements/:id', async (req, res) => {
    try { await pool.query('DELETE FROM Announcements WHERE announcement_id = ?', [req.params.id]); res.json({ message: 'Deleted' }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// PAYMENTS
app.get('/api/payments/:userId', async (req, res) => {
    try { const [rows] = await pool.query('SELECT * FROM Payment_Methods WHERE user_id = ? ORDER BY is_default DESC', [req.params.userId]); res.json(rows); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.post('/api/payments', async (req, res) => {
    try { const { user_id, card_type, card_last_four, card_holder, expiry_month, expiry_year, is_default } = req.body; if (is_default) await pool.query('UPDATE Payment_Methods SET is_default = FALSE WHERE user_id = ?', [user_id]); const [r] = await pool.query('INSERT INTO Payment_Methods (user_id, card_type, card_last_four, card_holder, expiry_month, expiry_year, is_default) VALUES (?,?,?,?,?,?,?)', [user_id, card_type, card_last_four, card_holder, expiry_month, expiry_year, is_default || false]); res.status(201).json({ message: 'Added', payment_id: r.insertId }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.delete('/api/payments/:id', async (req, res) => {
    try { await pool.query('DELETE FROM Payment_Methods WHERE payment_id = ?', [req.params.id]); res.json({ message: 'Deleted' }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// FEEDBACK
app.get('/api/feedback', async (req, res) => {
    try { const [rows] = await pool.query('SELECT f.*, u.full_name as user_name, ai.title as item_title FROM Feedback f JOIN Users u ON f.user_id = u.user_id LEFT JOIN Auction_Items ai ON f.item_id = ai.item_id ORDER BY f.created_at DESC'); res.json(rows); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});
app.post('/api/feedback', async (req, res) => {
    try { const { user_id, item_id, rating, title, comment } = req.body; if (!user_id || !rating || !comment) return res.status(400).json({ error: 'Required fields missing' }); const [r] = await pool.query('INSERT INTO Feedback (user_id, item_id, rating, title, comment) VALUES (?,?,?,?,?)', [user_id, item_id || null, rating, title || '', comment]); res.status(201).json({ message: 'Submitted', feedback_id: r.insertId }); }
    catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// STATS
app.get('/api/stats', async (req, res) => {
    try {
        const [[{totalUsers}]] = await pool.query('SELECT COUNT(*) as totalUsers FROM Users WHERE role="user"');
        const [[{totalItems}]] = await pool.query('SELECT COUNT(*) as totalItems FROM Auction_Items');
        const [[{activeAuctions}]] = await pool.query('SELECT COUNT(*) as activeAuctions FROM Auction_Items WHERE status="active"');
        const [[{totalBids}]] = await pool.query('SELECT COUNT(*) as totalBids FROM Bids');
        const [[{totalRevenue}]] = await pool.query('SELECT COALESCE(SUM(current_price),0) as totalRevenue FROM Auction_Items WHERE status="sold"');
        const [[{avgRating}]] = await pool.query('SELECT ROUND(AVG(rating),1) as avgRating FROM Feedback');
        res.json({ totalUsers, totalItems, activeAuctions, totalBids, totalRevenue, avgRating: avgRating || 0 });
    } catch (err) { res.status(500).json({ error: 'Failed' }); }
});

// SERVE PAGES
app.get('/', (req, res) => res.sendFile(path.join(__dirname, '..', 'frontend', 'index.html')));
app.get('/dashboard', (req, res) => res.sendFile(path.join(__dirname, '..', 'frontend', 'dashboard.html')));
app.get('/admin', (req, res) => res.sendFile(path.join(__dirname, '..', 'frontend', 'admin.html')));

app.listen(PORT, () => {
    console.log(`\n🔨 Auction System Server: http://localhost:${PORT}\n`);
});
