import os
import json
from flask import Flask, request, jsonify, render_template_string
import gspread
from google.oauth2.service_account import Credentials

app = Flask(__name__)

SHEET_NAME = "My Book Inventory"


def get_sheet():
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds_json = os.environ.get("GOOGLE_CREDS_JSON")
    creds_dict = json.loads(creds_json)
    creds = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    return client.open(SHEET_NAME).sheet1


HTML_PAGE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="default" />
  <title>My Books</title>
  <script src="https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; margin: 0; padding: 16px; background: #f5f5f7; color: #1d1d1f; }
    h1 { font-size: 24px; margin-bottom: 4px; }
    .badge { display: inline-block; padding: 4px 10px; border-radius: 12px; font-size: 13px; font-weight: 600; margin-bottom: 16px; }
    .online { background: #d1fae5; color: #065f46; }
    .offline { background: #fee2e2; color: #991b1b; }
    .card { background: white; border-radius: 14px; padding: 16px; margin-bottom: 16px; box-shadow: 0 2px 8px rgba(0,0,0,0.06); }
    input, select, button { width: 100%; box-sizing: border-box; font-size: 16px; padding: 12px; margin-top: 8px; border-radius: 10px; border: 1px solid #d2d2d7; }
    button { background: #0071e3; color: white; border: none; font-weight: 600; cursor: pointer; margin-top: 12px; }
    button.scan-btn { background: #10b981; }
    button.stop-btn { background: #ef4444; display: none; }
    button:active { opacity: 0.8; }
    #reader { width: 100%; margin-top: 12px; border-radius: 10px; overflow: hidden; }
    .book-item { padding: 10px 0; border-bottom: 1px solid #eee; }
    .book-item:last-child { border-bottom: none; }
    .pending { font-size: 11px; color: #d97706; font-weight: 600; margin-left: 4px; }
    .msg { margin-top: 10px; font-weight: 600; font-size: 14px; }

    /* Compact A-Z Collapsible Accordion Layout */
    .az-group {
      border: 1px solid #e5e5ea;
      border-radius: 10px;
      margin-bottom: 8px;
      background: #ffffff;
      overflow: hidden;
    }
    .az-header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      padding: 10px 14px;
      background: #f9f9fb;
      font-weight: 600;
      font-size: 15px;
      cursor: pointer;
      user-select: none;
    }
    .az-header:active { background: #efeff4; }
    .az-chevron {
      display: inline-block;
      margin-right: 8px;
      font-size: 11px;
      color: #6e6e73;
      transition: transform 0.15s ease;
    }
    .az-group.open .az-chevron { transform: rotate(90deg); }
    .az-badge {
      background: #e5e5ea;
      color: #1d1d1f;
      font-size: 12px;
      font-weight: 600;
      padding: 2px 8px;
      border-radius: 999px;
    }
    .az-list {
      display: none;
      padding: 2px 12px;
    }
    .az-group.open .az-list { display: block; }

    /* Tap-to-Expand Book Row & Details Drawer */
    .book-entry {
      border-bottom: 1px solid #f2f2f7;
    }
    .book-entry:last-child { border-bottom: none; }
    .book-row {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      padding: 10px 0;
      font-size: 14px;
      cursor: pointer;
      user-select: none;
    }
    .book-row:active { opacity: 0.7; }
    .book-main {
      overflow: hidden;
      text-overflow: ellipsis;
      white-space: nowrap;
    }
    .book-title { font-weight: 600; color: #1d1d1f; }
    .book-author { color: #6e6e73; font-size: 13px; }
    .book-status {
      flex-shrink: 0;
      font-size: 11px;
      font-weight: 600;
      padding: 2px 7px;
      border-radius: 6px;
      background: #f2f2f7;
      color: #48484a;
    }
    .book-details {
      display: none;
      background: #f9f9fb;
      border-radius: 8px;
      padding: 10px 12px;
      margin-bottom: 10px;
      font-size: 13px;
      line-height: 1.5;
      color: #1d1d1f;
      border: 1px solid #efeff4;
    }
    .book-entry.expanded .book-details { display: block; }
    .book-entry.expanded .book-main {
      white-space: normal;
      overflow: visible;
    }
    .detail-label {
      font-weight: 600;
      color: #6e6e73;
      display: inline-block;
      min-width: 62px;
    }
  </style>
</head>
<body>
  <h1>📚 My Book Inventory</h1>
  <div id="statusBadge" class="badge online">Checking connection...</div>

  <!-- CAMERA SCANNER -->
  <div class="card">
    <strong>📷 Scan Book Barcode (ISBN)</strong>
    <button id="startScanBtn" class="scan-btn" onclick="startScanner()">Open Camera Scanner</button>
    <button id="stopScanBtn" class="stop-btn" onclick="stopScanner()">Close Camera</button>
    <div id="reader"></div>
    <div id="scanStatus" class="msg"></div>
  </div>

  <!-- SEARCH SECTION -->
  <div class="card">
    <strong>🔍 Do I already own this?</strong>
    <input type="text" id="searchInput" placeholder="Type title, author, or ISBN..." oninput="renderBooks()" />
    <div id="searchResults" style="margin-top: 10px;"></div>
  </div>

  <!-- ADD SECTION -->
  <div class="card">
    <strong>➕ Add a New Book</strong>
    <input type="text" id="isbnInput" placeholder="ISBN (auto-filled when scanned)" />
    <input type="text" id="titleInput" placeholder="Book Title" />
    <input type="text" id="authorInput" placeholder="Author" />
    <select id="statusInput">
      <option value="Physical">Physical Book</option>
      <option value="E-book">E-book / Kindle</option>
      <option value="Audiobook">Audiobook</option>
    </select>
    <button onclick="addBook()">Save Book</button>
    <div id="addMessage" class="msg"></div>
  </div>

  <!-- FULL LIST (COLLAPSIBLE A-Z) -->
  <div class="card">
    <strong>📖 All My Books (<span id="bookCount">0</span>)</strong>
    <div style="font-size: 12px; color: #6e6e73; margin-top: 2px;">Tap a letter to browse • Tap a book for full details</div>
    <div id="allBooksList" style="margin-top: 10px;"></div>
  </div>

  <script>
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js');
    }

    let books = JSON.parse(localStorage.getItem('my_books') || '[]');
    let queue = JSON.parse(localStorage.getItem('sync_queue') || '[]');
    let html5QrCode = null;
    const openLetters = new Set();
    const expandedBooks = new Set();

    function escapeHtml(str) {
      return String(str ?? '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;');
    }

    function getBookKey(b) {
      return `${(b.Title || '').trim()}::${(b.Author || '').trim()}::${String(b.ISBN || '').trim()}`;
    }

    function updateConnectionUI() {
      const badge = document.getElementById('statusBadge');
      if (navigator.onLine) {
        badge.textContent = queue.length > 0 ? `🟢 Online (Syncing ${queue.length}...)` : '🟢 Online & Synced';
        badge.className = 'badge online';
        syncWithServer();
      } else {
        badge.textContent = `🔴 Offline Mode (${queue.length} waiting to sync)`;
        badge.className = 'badge offline';
      }
    }

    window.addEventListener('online', updateConnectionUI);
    window.addEventListener('offline', updateConnectionUI);

    // --- BARCODE SCANNER LOGIC ---
    function startScanner() {
      const status = document.getElementById('scanStatus');
      if (typeof Html5Qrcode === 'undefined') {
        status.textContent = '⚠️ Scanner script not cached yet. Connect to internet once first.';
        status.style.color = '#dc2626';
        return;
      }

      document.getElementById('startScanBtn').style.display = 'none';
      document.getElementById('stopScanBtn').style.display = 'block';
      status.textContent = 'Point your back camera at the barcode on the book...';
      status.style.color = '#1d1d1f';

      html5QrCode = new Html5Qrcode("reader");
      html5QrCode.start(
        { facingMode: "environment" },
        { fps: 10, qrbox: { width: 250, height: 120 } },
        (decodedText) => {
          stopScanner();
          handleScannedISBN(decodedText.trim());
        },
        () => {}
      ).catch(err => {
        status.textContent = '⚠️ Camera permission denied or unavailable. Check Safari camera settings.';
        status.style.color = '#dc2626';
        document.getElementById('startScanBtn').style.display = 'block';
        document.getElementById('stopScanBtn').style.display = 'none';
      });
    }

    function stopScanner() {
      if (html5QrCode) {
        html5QrCode.stop().then(() => {
          html5QrCode.clear();
          html5QrCode = null;
        }).catch(() => {});
      }
      document.getElementById('startScanBtn').style.display = 'block';
      document.getElementById('stopScanBtn').style.display = 'none';
    }

    async function handleScannedISBN(isbn) {
      const status = document.getElementById('scanStatus');
      document.getElementById('isbnInput').value = isbn;

      // 1. Check if ISBN already exists in local library
      const owned = books.find(b => String(b.ISBN || '').trim() === isbn);
      if (owned) {
        status.textContent = `✅ You ALREADY OWN this book: "${owned.Title}" by ${owned.Author}`;
        status.style.color = '#059669';
        return;
      }

      // 2. If offline, prompt manual title/author
      if (!navigator.onLine) {
        status.textContent = `📴 Scanned ISBN ${isbn} (Not in library). Offline: please type Title & Author below.`;
        status.style.color = '#d97706';
        return;
      }

      // 3. If online, fetch Title and Author from Open Library
      status.textContent = `🔎 Scanned ${isbn}! Looking up book details...`;
      status.style.color = '#0071e3';

      try {
        const res = await fetch(`https://openlibrary.org/api/books?bibkeys=ISBN:${isbn}&jscmd=data&format=json`);
        const data = await res.json();
        const bookData = data[`ISBN:${isbn}`];

        if (bookData) {
          const title = bookData.title || '';
          const author = (bookData.authors && bookData.authors.length > 0)
            ? bookData.authors.map(a => a.name).join(', ')
            : 'Unknown Author';
          document.getElementById('titleInput').value = title;
          document.getElementById('authorInput').value = author;
          status.textContent = `✨ Found "${title}" by ${author}! Tap "Save Book" below to add it.`;
          status.style.color = '#059669';
        } else {
          status.textContent = `ISBN ${isbn} scanned, but not found online. Please type Title & Author below.`;
          status.style.color = '#d97706';
        }
      } catch (e) {
        status.textContent = `ISBN ${isbn} scanned. Could not reach book lookup—please type Title & Author below.`;
        status.style.color = '#d97706';
      }
    }

    // --- ADD & SYNC LOGIC ---
    function addBook() {
      const isbn = document.getElementById('isbnInput').value.trim();
      const title = document.getElementById('titleInput').value.trim();
      const author = document.getElementById('authorInput').value.trim();
      const status = document.getElementById('statusInput').value;
      const msg = document.getElementById('addMessage');

      if (!title || !author) {
        msg.textContent = '⚠️ Please enter both title and author.';
        msg.style.color = '#dc2626';
        return;
      }

      const exists = books.some(b =>
        b.Title.toLowerCase() === title.toLowerCase() ||
        (isbn && String(b.ISBN || '').trim() === isbn)
      );
      if (exists) {
        msg.textContent = '⚠️ You already own this book!';
        msg.style.color = '#d97706';
        return;
      }

      const newBook = { Title: title, Author: author, Status: status, ISBN: isbn, pending: true };
      books.push(newBook);
      queue.push(newBook);

      localStorage.setItem('my_books', JSON.stringify(books));
      localStorage.setItem('sync_queue', JSON.stringify(queue));

      document.getElementById('isbnInput').value = '';
      document.getElementById('titleInput').value = '';
      document.getElementById('authorInput').value = '';
      msg.textContent = navigator.onLine ? '✅ Saved! Syncing to Google Sheets...' : '📴 Saved offline! Will upload when internet returns.';
      msg.style.color = '#059669';

      renderBooks();
      updateConnectionUI();
    }

    async function syncWithServer() {
      if (!navigator.onLine) return;
      try {
        const response = await fetch('/sync', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ queue: queue })
        });
        if (response.ok) {
          const data = await response.json();
          books = data.books;
          queue = [];
          localStorage.setItem('my_books', JSON.stringify(books));
          localStorage.setItem('sync_queue', JSON.stringify(queue));
          const badge = document.getElementById('statusBadge');
          badge.textContent = '🟢 Online & Synced with Google Sheets';
          renderBooks();
        }
      } catch (err) {
        console.log('Server waking up or unreachable, will retry.');
      }
    }

    function toggleLetter(letter) {
      if (openLetters.has(letter)) {
        openLetters.delete(letter);
      } else {
        openLetters.add(letter);
      }
      renderBooks();
    }

    function toggleBookDetails(key) {
      if (expandedBooks.has(key)) {
        expandedBooks.delete(key);
      } else {
        expandedBooks.add(key);
      }
      renderBooks();
    }

    function renderBooks() {
      const query = document.getElementById('searchInput').value.trim().toLowerCase();
      const searchDiv = document.getElementById('searchResults');
      const allDiv = document.getElementById('allBooksList');
      document.getElementById('bookCount').textContent = books.length;

      const filtered = query
        ? books.filter(b =>
            (b.Title || '').toLowerCase().includes(query) ||
            (b.Author || '').toLowerCase().includes(query) ||
            String(b.ISBN || '').toLowerCase().includes(query)
          )
        : books;

      if (query) {
        if (filtered.length > 0) {
          searchDiv.innerHTML = `<div style="color:#059669;font-weight:600;">✅ Yes! Found ${filtered.length}:</div>` +
            filtered.map(b => `
              <div class="book-item">
                <strong>${escapeHtml(b.Title)}</strong><br/>
                <span style="color:#6e6e73;font-size:13px;">${escapeHtml(b.Author)} • ${escapeHtml(b.Status)}${b.ISBN ? ' • ISBN: ' + escapeHtml(b.ISBN) : ''}</span>
              </div>
            `).join('');
        } else {
          searchDiv.innerHTML = `<div style="color:#dc2626;font-weight:600;">❌ Not in your library yet.</div>`;
        }
      } else {
        searchDiv.innerHTML = '';
      }

      if (filtered.length === 0) {
        allDiv.innerHTML = query
          ? '<p style="color:#6e6e73;font-size:14px;">No matching books.</p>'
          : '<p style="color:#6e6e73;font-size:14px;">No books saved yet.</p>';
        return;
      }

      // Group books alphabetically by first character of Title
      const groups = {};
      filtered.forEach(b => {
        const firstChar = (b.Title || '').trim().charAt(0).toUpperCase();
        const letter = /[A-Z]/.test(firstChar) ? firstChar : '#';
        if (!groups[letter]) groups[letter] = [];
        groups[letter].push(b);
      });

      const letters = Object.keys(groups).sort((a, b) => {
        if (a === '#') return -1;
        if (b === '#') return 1;
        return a.localeCompare(b);
      });

      allDiv.innerHTML = letters.map(letter => {
        const items = groups[letter];
        const isOpen = query.length > 0 || openLetters.has(letter);

        const rowsHtml = items.map(b => {
          const bookKey = getBookKey(b);
          const encodedKey = encodeURIComponent(bookKey);
          const isExpanded = expandedBooks.has(bookKey);
          const isbnDisplay = String(b.ISBN || '').trim() ? escapeHtml(b.ISBN) : 'Not recorded';
          const syncDisplay = b.pending ? '⏳ Waiting to sync' : '✅ Synced with Google Sheets';

          return `
            <div class="book-entry ${isExpanded ? 'expanded' : ''}">
              <div class="book-row" onclick="toggleBookDetails(decodeURIComponent('${encodedKey}'))">
                <div class="book-main">
                  <span class="book-title">${escapeHtml(b.Title)}</span>
                  <span class="book-author"> — ${escapeHtml(b.Author || 'Unknown')}</span>
                  ${b.pending ? '<span class="pending">• Syncing</span>' : ''}
                </div>
                <span class="book-status">${escapeHtml(b.Status || 'Physical')}</span>
              </div>
              <div class="book-details">
                <div><span class="detail-label">Title:</span> ${escapeHtml(b.Title)}</div>
                <div><span class="detail-label">Author:</span> ${escapeHtml(b.Author || 'Unknown')}</div>
                <div><span class="detail-label">Format:</span> ${escapeHtml(b.Status || 'Physical')}</div>
                <div><span class="detail-label">ISBN:</span> ${isbnDisplay}</div>
                <div><span class="detail-label">Sync:</span> ${syncDisplay}</div>
              </div>
            </div>
          `;
        }).join('');

        return `
          <div class="az-group ${isOpen ? 'open' : ''}">
            <div class="az-header" onclick="toggleLetter('${letter}')">
              <span><span class="az-chevron">▶</span>${letter}</span>
              <span class="az-badge">${items.length}</span>
            </div>
            <div class="az-list">${rowsHtml}</div>
          </div>
        `;
      }).join('');
    }

    renderBooks();
    updateConnectionUI();
  </script>
</body>
</html>
"""

SW_JS = """
const CACHE_NAME = 'book-app-v4';
const ASSETS = [
  '/',
  'https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js'
];
self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS)));
});
self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE_NAME).map(k => caches.delete(k)))
    )
  );
});
self.addEventListener('fetch', e => {
  if (e.request.method === 'GET' && !e.request.url.includes('openlibrary.org')) {
    e.respondWith(caches.match(e.request).then(res => res || fetch(e.request)));
  }
});
"""


@app.route("/")
def index():
    return render_template_string(HTML_PAGE)


@app.route("/sw.js")
def service_worker():
    return app.response_class(SW_JS, mimetype="application/javascript")


@app.route("/sync", methods=["POST"])
def sync():
    data = request.get_json()
    queue = data.get("queue", [])
    sheet = get_sheet()

    for item in queue:
        sheet.append_row([
            item["Title"],
            item["Author"],
            item["Status"],
            item.get("ISBN", "")
        ])

    records = sheet.get_all_records()
    return jsonify({"books": records})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
