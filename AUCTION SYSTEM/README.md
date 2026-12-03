# 🔨 Auction Management System

A full-stack auction platform built with **Node.js + Express + MySQL + Vanilla JS**.

---

## 📁 Folder Structure

```
AUCTION SYSTEM/
├── database/
│   └── schema.sql          ← MySQL schema + 56 rows of mock data
├── backend/
│   ├── server.js           ← Express API server
│   ├── package.json
│   └── .env                ← DB credentials (edit this!)
└── frontend/
    ├── index.html          ← Login / Register page
    ├── dashboard.html      ← User dashboard
    ├── admin.html          ← Admin panel
    ├── style.css           ← Global styles (Mahogany + Gold theme)
    ├── auth.js             ← Login / Register logic
    ├── app.js              ← User dashboard logic
    └── admin.js            ← Admin panel logic
```

---

## ⚙️ Setup Instructions

### Step 1 — MySQL Database

1. Open **MySQL Workbench** or any MySQL client.
2. Run the full contents of `database/schema.sql`.
3. This creates the `auction_system` database with **7 tables** and **56 rows** of mock data.

### Step 2 — Configure Environment

Edit `backend/.env`:

```env
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=YOUR_MYSQL_PASSWORD_HERE
DB_NAME=auction_system
DB_PORT=3306
PORT=3000
```

### Step 3 — Install & Run Backend

Open a terminal in the `backend/` folder:

```powershell
npm install
node server.js
```

### Step 4 — Open the App

Visit → **http://localhost:3000**

---

## 🔐 Demo Login Credentials

| Role  | Email                        | Password    |
|-------|------------------------------|-------------|
| Admin | admin@auctionhouse.com       | password123 |
| Admin | sarah.admin@auctionhouse.com | password123 |
| User  | james.h@email.com            | password123 |
| User  | emily.chen@email.com         | password123 |

---

## 🗃️ Database Tables

| Table            | Description                           |
|------------------|---------------------------------------|
| `Users`          | Registered users & admins             |
| `Categories`     | Item categories (Antiques, Art, etc.) |
| `Auction_Items`  | Auction lots with prices & timings    |
| `Bids`           | All bid records                       |
| `Announcements`  | Admin-posted announcements            |
| `Payment_Methods`| Saved payment cards per user          |
| `Feedback`       | User reviews and ratings              |

---

## 🌟 Features

### User Dashboard
- 🏺 Browse all auction items with live search & category filter
- 🔨 Place bids (validated against current highest bid)
- 📜 View full bid history per item
- 📢 Read admin announcements (with priority levels)
- 💳 Add/remove payment methods
- ⭐ Submit and view feedback/reviews

### Admin Panel
- 📊 Live stats dashboard (users, items, bids, revenue, rating)
- ➕ **Add new auction items** with title, price, category, image URL, dates
- 🗑️ Delete items, users, categories, announcements
- 👥 Manage all registered users
- 🗂️ Add/remove item categories
- 📢 Post announcements with Low/Medium/High priority
- ⭐ View all user feedback in a table

---

## 🎨 Design Theme

- **Primary:** Deep Mahogany (`#4A1020`)
- **Accent:** Gold / Amber (`#C9A84C`)
- **Background:** Cream (`#FAF6EE`)
- **Fonts:** Playfair Display (headings) + Inter (body)
- Smooth hover effects, glassmorphism modals, micro-animations
