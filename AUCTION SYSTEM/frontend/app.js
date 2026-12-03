// ============================================================
// app.js — User Dashboard Logic
// ============================================================

const API = 'http://localhost:3000/api';
let currentUser = null;
let allItems = [];
let allCategories = [];
let activeBidItemId = null;
let activeBidCurrentPrice = 0;

// ── Init ─────────────────────────────────────────────────────
(function init() {
  const stored = sessionStorage.getItem('user');
  if (!stored) return (window.location.href = '/');
  currentUser = JSON.parse(stored);
  if (currentUser.role === 'admin') return (window.location.href = '/admin');

  const initials = currentUser.full_name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
  document.getElementById('avatarInitials').textContent = initials;
  document.getElementById('userName').textContent = currentUser.full_name;
  document.getElementById('welcomeName').textContent = currentUser.full_name.split(' ')[0];

  loadCategories();
  loadItems();
})();

// ── Section Navigation ────────────────────────────────────────
function showSection(name) {
  document.querySelectorAll('.section-content').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('.sidebar-link').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));
  document.getElementById(`sec-${name}`).classList.add('active');
  const sl = document.getElementById(`sl-${name}`);
  if (sl) sl.classList.add('active');

  if (name === 'announcements') loadAnnouncements();
  if (name === 'payments')      loadPayments();
  if (name === 'feedback')      loadFeedback();
}

// ── Toast ─────────────────────────────────────────────────────
function showToast(message, type = 'info') {
  const icons = { success: '✅', error: '❌', warning: '⚠️', info: '💡' };
  const container = document.getElementById('toastContainer');
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.innerHTML = `<span>${icons[type] || '💡'}</span><span>${message}</span>`;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.animation = 'slideOut 0.3s ease forwards';
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

function formatCurrency(n) { return '$' + parseFloat(n).toLocaleString('en-US', { minimumFractionDigits: 2 }); }
function formatDate(d) { return new Date(d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }); }
function getTimeLeft(endTime) {
  const diff = new Date(endTime) - new Date();
  if (diff <= 0) return 'Ended';
  const d = Math.floor(diff / 86400000), h = Math.floor((diff % 86400000) / 3600000), m = Math.floor((diff % 3600000) / 60000);
  return d > 0 ? `${d}d ${h}h` : h > 0 ? `${h}h ${m}m` : `${m}m left`;
}

// ── AUCTIONS ──────────────────────────────────────────────────
async function loadCategories() {
  try {
    const res = await fetch(`${API}/categories`);
    allCategories = await res.json();
    const sel = document.getElementById('categoryFilter');
    allCategories.forEach(c => {
      const opt = document.createElement('option');
      opt.value = c.category_id;
      opt.textContent = `${c.icon} ${c.name}`;
      sel.appendChild(opt);
    });
  } catch (err) { console.error(err); }
}

async function loadItems() {
  try {
    const res = await fetch(`${API}/items`);
    allItems = await res.json();
    renderItems(allItems);
  } catch (err) {
    document.getElementById('itemsGrid').innerHTML = '<div class="empty-state"><div class="empty-icon">⚠️</div><h3>Failed to load items</h3><p>Make sure the server is running.</p></div>';
  }
}

function renderItems(items) {
  const grid = document.getElementById('itemsGrid');
  if (!items.length) {
    grid.innerHTML = '<div class="empty-state"><div class="empty-icon">🏺</div><h3>No Items Found</h3><p>Try adjusting your filters.</p></div>';
    return;
  }
  grid.innerHTML = items.map(item => {
    const timeLeft = getTimeLeft(item.end_time);
    const badgeClass = `badge-${item.status}`;
    const imgHtml = item.image_url
      ? `<img class="item-image" src="${item.image_url}" alt="${item.title}" onerror="this.style.display='none';this.nextElementSibling.style.display='flex'"/><div class="item-image-placeholder" style="display:none">${item.category_icon}</div>`
      : `<div class="item-image-placeholder">${item.category_icon}</div>`;
    return `
      <div class="item-card">
        ${imgHtml}
        <div class="item-body">
          <div class="item-category">${item.category_icon} ${item.category_name}</div>
          <h3 class="item-title">${item.title}</h3>
          <p class="item-desc">${item.description}</p>
          <div class="item-price-row">
            <div class="item-current-price">
              ${formatCurrency(item.current_price)}
              <small>Current Bid</small>
            </div>
            <span class="badge ${badgeClass}">${item.status.toUpperCase()}</span>
          </div>
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
            <span style="font-size:0.8rem;color:var(--gray-600);">Ends: ${formatDate(item.end_time)}</span>
            ${item.status === 'active' ? `<span class="item-timer">⏱ ${timeLeft}</span>` : ''}
          </div>
          ${item.status === 'active'
            ? `<button class="btn btn-primary btn-full" onclick="openBidModal(${item.item_id}, '${item.title.replace(/'/g,"\\'")}', ${item.current_price})">🔨 Place Bid</button>`
            : item.status === 'upcoming'
              ? `<button class="btn btn-ghost btn-full" disabled>📅 Not Yet Open</button>`
              : `<button class="btn btn-ghost btn-full" disabled>🏁 Auction Closed</button>`
          }
        </div>
      </div>`;
  }).join('');
}

function filterItems() {
  const search = document.getElementById('searchInput').value.toLowerCase();
  const cat = document.getElementById('categoryFilter').value;
  const status = document.getElementById('statusFilter').value;
  const filtered = allItems.filter(item =>
    (!search || item.title.toLowerCase().includes(search) || item.description.toLowerCase().includes(search)) &&
    (!cat || String(item.category_id) === cat) &&
    (!status || item.status === status)
  );
  renderItems(filtered);
}

// ── BID MODAL ─────────────────────────────────────────────────
async function openBidModal(itemId, title, currentPrice) {
  activeBidItemId = itemId;
  activeBidCurrentPrice = parseFloat(currentPrice);
  document.getElementById('modalCurrentPrice').textContent = formatCurrency(currentPrice);
  document.getElementById('modalItemTitle').textContent = title;
  document.getElementById('bidAmountInput').value = '';
  document.getElementById('bidAmountInput').min = activeBidCurrentPrice + 1;
  document.getElementById('bidHint').textContent = `Must be higher than ${formatCurrency(currentPrice)}`;
  document.getElementById('bidModal').classList.remove('hidden');

  // Load bid history
  try {
    const res = await fetch(`${API}/bids/${itemId}`);
    const bids = await res.json();
    const tbody = document.getElementById('bidHistoryBody');
    if (!bids.length) {
      tbody.innerHTML = '<tr><td colspan="3" style="text-align:center;color:var(--gray-400);">No bids yet — be the first!</td></tr>';
    } else {
      tbody.innerHTML = bids.slice(0, 8).map((b, i) =>
        `<tr><td>${i === 0 ? '🏆 ' : ''}${b.bidder_name}</td><td style="color:var(--mahogany);font-weight:600;">${formatCurrency(b.bid_amount)}</td><td>${formatDate(b.bid_time)}</td></tr>`
      ).join('');
    }
  } catch (err) { console.error(err); }
}

function closeBidModal() { document.getElementById('bidModal').classList.add('hidden'); }

async function submitBid(e) {
  e.preventDefault();
  const amount = parseFloat(document.getElementById('bidAmountInput').value);
  if (amount <= activeBidCurrentPrice) {
    return showToast(`Bid must exceed ${formatCurrency(activeBidCurrentPrice)}`, 'warning');
  }
  try {
    const res = await fetch(`${API}/bids`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ item_id: activeBidItemId, bidder_id: currentUser.user_id, bid_amount: amount })
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    showToast(`🏆 Bid of ${formatCurrency(amount)} placed successfully!`, 'success');
    closeBidModal();
    loadItems();
  } catch (err) { showToast(err.message, 'error'); }
}

// ── ANNOUNCEMENTS ─────────────────────────────────────────────
async function loadAnnouncements() {
  const container = document.getElementById('announcementsList');
  try {
    const res = await fetch(`${API}/announcements`);
    const announcements = await res.json();
    if (!announcements.length) {
      container.innerHTML = '<div class="empty-state"><div class="empty-icon">📢</div><h3>No Announcements</h3><p>Check back later.</p></div>';
      return;
    }
    container.innerHTML = announcements.map(a => `
      <div class="announcement-card priority-${a.priority}">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:8px;">
          <h3>${a.title}</h3>
          <span class="badge badge-${a.priority}">${a.priority.toUpperCase()}</span>
        </div>
        <p>${a.content}</p>
        <div class="announcement-meta">
          <span>👤 ${a.author_name}</span>
          <span>📅 ${formatDate(a.created_at)}</span>
        </div>
      </div>`).join('');
  } catch (err) {
    container.innerHTML = '<div class="empty-state"><div class="empty-icon">⚠️</div><h3>Failed to load</h3></div>';
  }
}

// ── PAYMENTS ──────────────────────────────────────────────────
function openAddPaymentModal() { document.getElementById('paymentModal').classList.remove('hidden'); }

async function loadPayments() {
  const container = document.getElementById('paymentsList');
  try {
    const res = await fetch(`${API}/payments/${currentUser.user_id}`);
    const payments = await res.json();
    if (!payments.length) {
      container.innerHTML = '<div class="empty-state"><div class="empty-icon">💳</div><h3>No Payment Methods</h3><p>Add a card to start bidding.</p></div>';
      return;
    }
    const cardIcons = { visa: '💳 Visa', mastercard: '💳 Mastercard', amex: '💳 Amex', discover: '💳 Discover' };
    container.innerHTML = payments.map(p => `
      <div class="payment-card ${p.is_default ? 'is-default' : ''}">
        <div style="display:flex;justify-content:space-between;align-items:center;">
          <span style="font-weight:600;font-size:0.9rem;opacity:0.8;">${cardIcons[p.card_type] || '💳'}</span>
          ${p.is_default ? '<span class="badge" style="background:rgba(201,168,76,0.2);color:var(--gold-lt);">DEFAULT</span>' : ''}
        </div>
        <div class="card-number">•••• •••• •••• ${p.card_last_four}</div>
        <div class="card-meta">
          <span>${p.card_holder}</span>
          <span>Exp: ${p.expiry_month}/${p.expiry_year}</span>
        </div>
        <button class="btn btn-danger btn-sm" style="margin-top:12px;" onclick="deletePayment(${p.payment_id})">Remove</button>
      </div>`).join('');
  } catch (err) {
    container.innerHTML = '<div class="empty-state"><div class="empty-icon">⚠️</div><h3>Failed to load</h3></div>';
  }
}

async function addPaymentMethod(e) {
  e.preventDefault();
  const body = {
    user_id: currentUser.user_id,
    card_type: document.getElementById('cardType').value,
    card_last_four: document.getElementById('cardLast4').value,
    card_holder: document.getElementById('cardHolder').value,
    expiry_month: parseInt(document.getElementById('expiryMonth').value),
    expiry_year: parseInt(document.getElementById('expiryYear').value),
    is_default: document.getElementById('isDefault').checked
  };
  try {
    const res = await fetch(`${API}/payments`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    showToast('Payment method added!', 'success');
    document.getElementById('paymentModal').classList.add('hidden');
    document.getElementById('paymentForm').reset();
    loadPayments();
  } catch (err) { showToast(err.message, 'error'); }
}

async function deletePayment(id) {
  if (!confirm('Remove this payment method?')) return;
  try {
    await fetch(`${API}/payments/${id}`, { method: 'DELETE' });
    showToast('Payment method removed.', 'success');
    loadPayments();
  } catch (err) { showToast('Failed to remove.', 'error'); }
}

// ── FEEDBACK ──────────────────────────────────────────────────
async function loadFeedback() {
  const container = document.getElementById('feedbackList');
  try {
    const res = await fetch(`${API}/feedback`);
    const feedbacks = await res.json();
    if (!feedbacks.length) {
      container.innerHTML = '<div class="empty-state"><div class="empty-icon">⭐</div><h3>No Reviews Yet</h3></div>';
      return;
    }
    container.innerHTML = feedbacks.slice(0, 6).map(f => `
      <div class="feedback-card">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
          <span class="reviewer">${f.user_name}</span>
          <span class="stars">${'★'.repeat(f.rating)}${'☆'.repeat(5 - f.rating)}</span>
        </div>
        ${f.title ? `<div style="font-weight:600;color:var(--mahogany);margin-bottom:4px;">${f.title}</div>` : ''}
        <p style="font-size:0.88rem;color:var(--gray-600);line-height:1.5;">${f.comment}</p>
        <div style="font-size:0.78rem;color:var(--gray-400);margin-top:8px;">${formatDate(f.created_at)}</div>
      </div>`).join('');
  } catch (err) {
    container.innerHTML = '<div class="empty-state"><div class="empty-icon">⚠️</div><h3>Failed to load</h3></div>';
  }
}

async function submitFeedback(e) {
  e.preventDefault();
  const ratingInput = document.querySelector('input[name="rating"]:checked');
  if (!ratingInput) return showToast('Please select a rating.', 'warning');
  const body = {
    user_id: currentUser.user_id,
    rating: parseInt(ratingInput.value),
    title: document.getElementById('fbTitle').value,
    comment: document.getElementById('fbComment').value
  };
  try {
    const res = await fetch(`${API}/feedback`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    showToast('Review submitted! Thank you 🙏', 'success');
    document.getElementById('feedbackForm').reset();
    loadFeedback();
  } catch (err) { showToast(err.message, 'error'); }
}

// ── Logout ────────────────────────────────────────────────────
function logout() {
  sessionStorage.removeItem('user');
  window.location.href = '/';
}

// Close modals on overlay click
document.getElementById('bidModal').addEventListener('click', e => { if (e.target === e.currentTarget) closeBidModal(); });
document.getElementById('paymentModal').addEventListener('click', e => { if (e.target === e.currentTarget) document.getElementById('paymentModal').classList.add('hidden'); });
