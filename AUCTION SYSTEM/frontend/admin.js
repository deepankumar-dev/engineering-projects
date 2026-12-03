// ============================================================
// admin.js — Admin Dashboard Logic
// ============================================================

const API = 'http://localhost:3000/api';
let currentAdmin = null;
let allAdminItems = [];
let allUsers = [];
let selectedPriority = 'medium';

// ── Init ─────────────────────────────────────────────────────
(function init() {
  const stored = sessionStorage.getItem('user');
  if (!stored) return (window.location.href = '/');
  currentAdmin = JSON.parse(stored);
  if (currentAdmin.role !== 'admin') return (window.location.href = '/dashboard');

  const initials = currentAdmin.full_name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
  document.getElementById('avatarInitials').textContent = initials;
  document.getElementById('adminName').textContent = currentAdmin.full_name;

  // Set default datetimes
  const now = new Date();
  const fmt = d => d.toISOString().slice(0, 16);
  const later = new Date(now.getTime() + 7 * 24 * 3600000);
  document.getElementById('itemStartTime').value = fmt(now);
  document.getElementById('itemEndTime').value = fmt(later);

  loadStats();
  loadRecentItems();
  loadCategoriesForForm();
})();

// ── Toast ─────────────────────────────────────────────────────
function showToast(msg, type = 'info') {
  const icons = { success: '✅', error: '❌', warning: '⚠️', info: '💡' };
  const c = document.getElementById('toastContainer');
  const t = document.createElement('div');
  t.className = `toast ${type}`;
  t.innerHTML = `<span>${icons[type]}</span><span>${msg}</span>`;
  c.appendChild(t);
  setTimeout(() => { t.style.animation = 'slideOut 0.3s ease forwards'; setTimeout(() => t.remove(), 300); }, 3500);
}

function formatCurrency(n) { return '$' + parseFloat(n).toLocaleString('en-US', { minimumFractionDigits: 2 }); }
function formatDate(d) { return new Date(d).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' }); }

// ── Section Navigation ─────────────────────────────────────────
function showSection(name) {
  document.querySelectorAll('.section-content').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('.sidebar-link').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('.nav-link').forEach(l => l.classList.remove('active'));
  document.getElementById(`sec-${name}`).classList.add('active');
  const sl = document.getElementById(`sl-${name}`);
  if (sl) sl.classList.add('active');

  if (name === 'overview')       { loadStats(); loadRecentItems(); }
  if (name === 'items')          { loadAdminItems(); }
  if (name === 'users')          { loadUsers(); }
  if (name === 'categories')     { loadCategories(); }
  if (name === 'announcements')  { loadAdminAnnouncements(); }
  if (name === 'feedback')       { loadAdminFeedback(); }
}

// ── OVERVIEW STATS ────────────────────────────────────────────
async function loadStats() {
  try {
    const res = await fetch(`${API}/stats`);
    const s = await res.json();
    document.getElementById('statsGrid').innerHTML = `
      <div class="stat-card"><div class="stat-icon">👥</div><div class="stat-info"><h3>${s.totalUsers}</h3><p>Registered Users</p></div></div>
      <div class="stat-card gold"><div class="stat-icon">🏺</div><div class="stat-info"><h3>${s.totalItems}</h3><p>Total Items</p></div></div>
      <div class="stat-card"><div class="stat-icon">⚡</div><div class="stat-info"><h3>${s.activeAuctions}</h3><p>Active Auctions</p></div></div>
      <div class="stat-card gold"><div class="stat-icon">🔨</div><div class="stat-info"><h3>${s.totalBids}</h3><p>Total Bids</p></div></div>
      <div class="stat-card"><div class="stat-icon">💰</div><div class="stat-info"><h3>${formatCurrency(s.totalRevenue)}</h3><p>Revenue (Sold)</p></div></div>
      <div class="stat-card gold"><div class="stat-icon">⭐</div><div class="stat-info"><h3>${s.avgRating}/5</h3><p>Avg. Rating</p></div></div>`;
  } catch (err) {
    document.getElementById('statsGrid').innerHTML = '<p style="color:var(--error);padding:20px;">Failed to load stats. Is the server running?</p>';
  }
}

async function loadRecentItems() {
  try {
    const res = await fetch(`${API}/items`);
    const items = await res.json();
    const tbody = document.getElementById('recentItemsBody');
    if (!items.length) { tbody.innerHTML = '<tr><td colspan="5" style="text-align:center;padding:20px;color:var(--gray-400);">No items yet.</td></tr>'; return; }
    tbody.innerHTML = items.slice(0, 8).map(item => `
      <tr>
        <td><strong>${item.title}</strong></td>
        <td>${item.category_icon} ${item.category_name}</td>
        <td style="color:var(--mahogany);font-weight:600;">${formatCurrency(item.current_price)}</td>
        <td><span class="badge badge-${item.status}">${item.status.toUpperCase()}</span></td>
        <td>${formatDate(item.end_time)}</td>
      </tr>`).join('');
  } catch (err) { console.error(err); }
}

// ── CATEGORIES (for item form) ─────────────────────────────────
async function loadCategoriesForForm() {
  try {
    const res = await fetch(`${API}/categories`);
    const cats = await res.json();
    const sel = document.getElementById('itemCategory');
    sel.innerHTML = '<option value="">Select Category</option>';
    cats.forEach(c => {
      const opt = document.createElement('option');
      opt.value = c.category_id;
      opt.textContent = `${c.icon} ${c.name}`;
      sel.appendChild(opt);
    });
  } catch (err) { console.error(err); }
}

// ── ADD ITEM ──────────────────────────────────────────────────
async function addItem(e) {
  e.preventDefault();
  const btn = document.getElementById('addItemBtn');
  const body = {
    title: document.getElementById('itemTitle').value.trim(),
    description: document.getElementById('itemDesc').value.trim(),
    category_id: parseInt(document.getElementById('itemCategory').value),
    starting_price: parseFloat(document.getElementById('itemPrice').value),
    image_url: document.getElementById('itemImageUrl').value.trim() || null,
    seller_id: currentAdmin.user_id,
    status: document.getElementById('itemStatus').value,
    start_time: document.getElementById('itemStartTime').value.replace('T', ' ') + ':00',
    end_time: document.getElementById('itemEndTime').value.replace('T', ' ') + ':00'
  };
  if (!body.title || !body.category_id || !body.starting_price || !body.start_time || !body.end_time) {
    return showToast('Please fill all required fields.', 'warning');
  }
  btn.disabled = true; btn.textContent = 'Creating…';
  try {
    const res = await fetch(`${API}/items`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    showToast(`✅ "${body.title}" created successfully!`, 'success');
    document.getElementById('addItemForm').reset();
    document.getElementById('imagePreview').style.display = 'none';
    loadStats();
    loadAdminItems();
  } catch (err) { showToast(err.message, 'error'); }
  finally { btn.disabled = false; btn.textContent = '🔨 Create Auction Item'; }
}

function previewImage(url) {
  const img = document.getElementById('imagePreview');
  if (url && url.startsWith('http')) { img.src = url; img.style.display = 'block'; }
  else { img.style.display = 'none'; }
}

// ── ADMIN ITEMS TABLE ─────────────────────────────────────────
async function loadAdminItems() {
  try {
    const res = await fetch(`${API}/items`);
    allAdminItems = await res.json();
    renderAdminItems(allAdminItems);
  } catch (err) { showToast('Failed to load items', 'error'); }
}

function renderAdminItems(items) {
  const tbody = document.getElementById('adminItemsBody');
  if (!items.length) { tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;padding:30px;color:var(--gray-400);">No items found.</td></tr>'; return; }
  tbody.innerHTML = items.map(item => `
    <tr>
      <td style="color:var(--gray-400);font-size:0.82rem;">#${item.item_id}</td>
      <td><strong>${item.title}</strong></td>
      <td>${item.category_icon} ${item.category_name}</td>
      <td>${formatCurrency(item.starting_price)}</td>
      <td style="color:var(--mahogany);font-weight:700;">${formatCurrency(item.current_price)}</td>
      <td><span class="badge badge-${item.status}">${item.status.toUpperCase()}</span></td>
      <td>${formatDate(item.end_time)}</td>
      <td><button class="btn btn-danger btn-sm" onclick="deleteItem(${item.item_id}, '${item.title.replace(/'/g, "\\'")}')">Delete</button></td>
    </tr>`).join('');
}

function filterAdminItems() {
  const q = document.getElementById('adminItemSearch').value.toLowerCase();
  const s = document.getElementById('adminStatusFilter').value;
  renderAdminItems(allAdminItems.filter(i =>
    (!q || i.title.toLowerCase().includes(q)) && (!s || i.status === s)
  ));
}

async function deleteItem(id, name) {
  if (!confirm(`Delete "${name}"?\n\nThis will also remove all bids for this item.`)) return;
  try {
    await fetch(`${API}/items/${id}`, { method: 'DELETE' });
    showToast('Item deleted.', 'success');
    loadAdminItems(); loadStats(); loadRecentItems();
  } catch (err) { showToast('Failed to delete.', 'error'); }
}

// ── USERS ─────────────────────────────────────────────────────
async function loadUsers() {
  const container = document.getElementById('usersList');
  try {
    const res = await fetch(`${API}/users`);
    allUsers = await res.json();
    renderUsers(allUsers);
  } catch (err) { container.innerHTML = '<p style="color:var(--error);">Failed to load users.</p>'; }
}

function renderUsers(users) {
  const container = document.getElementById('usersList');
  if (!users.length) { container.innerHTML = '<div class="empty-state"><div class="empty-icon">👥</div><h3>No users found.</h3></div>'; return; }
  container.innerHTML = users.map(u => {
    const initials = u.full_name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
    return `<div class="user-row">
      <div class="user-info">
        <div class="user-avatar">${initials}</div>
        <div class="user-details">
          <h4>${u.full_name} ${u.role === 'admin' ? '<span class="admin-badge">ADMIN</span>' : ''}</h4>
          <span>${u.email} • ${u.phone}</span>
        </div>
      </div>
      <div style="display:flex;align-items:center;gap:12px;">
        <span style="font-size:0.8rem;color:var(--gray-400);">Joined ${formatDate(u.created_at)}</span>
        ${u.role !== 'admin' ? `<button class="btn btn-danger btn-sm" onclick="deleteUser(${u.user_id}, '${u.full_name.replace(/'/g,"\\'")}')">Remove</button>` : '<span style="font-size:0.8rem;color:var(--gold-dk);">Protected</span>'}
      </div>
    </div>`;
  }).join('');
}

function filterUsers() {
  const q = document.getElementById('userSearch').value.toLowerCase();
  renderUsers(allUsers.filter(u => u.full_name.toLowerCase().includes(q) || u.email.toLowerCase().includes(q)));
}

async function deleteUser(id, name) {
  if (!confirm(`Remove user "${name}"?\n\nThis action cannot be undone.`)) return;
  try {
    const res = await fetch(`${API}/users/${id}`, { method: 'DELETE' });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    showToast('User removed.', 'success');
    loadUsers(); loadStats();
  } catch (err) { showToast(err.message, 'error'); }
}

// ── CATEGORIES ────────────────────────────────────────────────
async function loadCategories() {
  const container = document.getElementById('categoriesList');
  try {
    const res = await fetch(`${API}/categories`);
    const cats = await res.json();
    if (!cats.length) { container.innerHTML = '<p style="color:var(--gray-400);">No categories yet.</p>'; return; }
    container.innerHTML = '<div class="categories-wrap">' + cats.map(c => `
      <div class="cat-chip">
        <span>${c.icon}</span>
        <span><strong>${c.name}</strong></span>
        <button class="btn btn-danger btn-sm" style="padding:4px 10px;margin-left:4px;" onclick="deleteCategory(${c.category_id}, '${c.name.replace(/'/g,"\\'")}')">✕</button>
      </div>`).join('') + '</div>';
    loadCategoriesForForm();
  } catch (err) { container.innerHTML = '<p style="color:var(--error);">Failed to load.</p>'; }
}

async function addCategory(e) {
  e.preventDefault();
  const body = {
    name: document.getElementById('catName').value.trim(),
    icon: document.getElementById('catIcon').value.trim() || '📦',
    description: document.getElementById('catDesc').value.trim()
  };
  try {
    const res = await fetch(`${API}/categories`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    showToast('Category added!', 'success');
    document.getElementById('addCategoryForm').reset();
    loadCategories();
  } catch (err) { showToast(err.message, 'error'); }
}

async function deleteCategory(id, name) {
  if (!confirm(`Delete category "${name}"?`)) return;
  try {
    await fetch(`${API}/categories/${id}`, { method: 'DELETE' });
    showToast('Category deleted.', 'success');
    loadCategories();
  } catch (err) { showToast('Failed.', 'error'); }
}

// ── ANNOUNCEMENTS ─────────────────────────────────────────────
function setPriority(p) {
  selectedPriority = p;
  document.getElementById('annPriority').value = p;
  document.querySelectorAll('.priority-btn').forEach(btn => btn.classList.remove('selected'));
  document.getElementById(`pb-${p}`).classList.add('selected');
}

async function addAnnouncement(e) {
  e.preventDefault();
  const body = {
    title: document.getElementById('annTitle').value.trim(),
    content: document.getElementById('annContent').value.trim(),
    author_id: currentAdmin.user_id,
    priority: selectedPriority
  };
  try {
    const res = await fetch(`${API}/announcements`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.error);
    showToast('Announcement published!', 'success');
    document.getElementById('addAnnouncementForm').reset();
    setPriority('medium');
    loadAdminAnnouncements();
  } catch (err) { showToast(err.message, 'error'); }
}

async function loadAdminAnnouncements() {
  const container = document.getElementById('announcementsAdminList');
  try {
    const res = await fetch(`${API}/announcements`);
    const ann = await res.json();
    if (!ann.length) { container.innerHTML = '<p style="color:var(--gray-400);">No announcements.</p>'; return; }
    container.innerHTML = ann.map(a => `
      <div class="announcement-card priority-${a.priority}" style="margin-bottom:12px;">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;">
          <h3 style="font-size:1rem;">${a.title}</h3>
          <button class="btn btn-danger btn-sm" onclick="deleteAnnouncement(${a.announcement_id})">✕</button>
        </div>
        <p style="font-size:0.85rem;margin-top:6px;">${a.content.slice(0, 120)}${a.content.length > 120 ? '…' : ''}</p>
        <div class="announcement-meta"><span class="badge badge-${a.priority}">${a.priority}</span><span>${formatDate(a.created_at)}</span></div>
      </div>`).join('');
  } catch (err) { container.innerHTML = '<p style="color:var(--error);">Failed to load.</p>'; }
}

async function deleteAnnouncement(id) {
  if (!confirm('Delete this announcement?')) return;
  try {
    await fetch(`${API}/announcements/${id}`, { method: 'DELETE' });
    showToast('Announcement deleted.', 'success');
    loadAdminAnnouncements();
  } catch (err) { showToast('Failed.', 'error'); }
}

// ── FEEDBACK ──────────────────────────────────────────────────
async function loadAdminFeedback() {
  const tbody = document.getElementById('feedbackAdminBody');
  try {
    const res = await fetch(`${API}/feedback`);
    const feedback = await res.json();
    if (!feedback.length) { tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:30px;color:var(--gray-400);">No feedback yet.</td></tr>'; return; }
    tbody.innerHTML = feedback.map(f => `
      <tr>
        <td><strong>${f.user_name}</strong></td>
        <td style="color:var(--amber);">${'★'.repeat(f.rating)}${'☆'.repeat(5 - f.rating)}</td>
        <td>${f.title || '—'}</td>
        <td style="max-width:220px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${f.comment}">${f.comment}</td>
        <td>${f.item_title || '<span style="color:var(--gray-400)">General</span>'}</td>
        <td>${formatDate(f.created_at)}</td>
      </tr>`).join('');
  } catch (err) { tbody.innerHTML = '<tr><td colspan="6" style="color:var(--error);padding:20px;">Failed to load.</td></tr>'; }
}

// ── Logout ─────────────────────────────────────────────────────
function logout() {
  sessionStorage.removeItem('user');
  window.location.href = '/';
}
