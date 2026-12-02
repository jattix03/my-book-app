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
    .pending { font-size: 12px; color: #d97706; font-weight: 600; }
    .msg { margin-top: 10px; font-weight: 600; font-size: 14px; }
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

  <!-- FULL LIST -->
  <div class="card">
    <strong>📖 All My Books (<span id="bookCount">0</span>)</strong>
    <div id="allBooksList" style="margin-top: 8px;"></div>
  </div>

  <script>
    if ('serviceWorker' in navigator) {
      navigator.serviceWorker.register('/sw.js');
    }

    let books = JSON.parse(localStorage.getItem('my_books') || '[]');
    let queue = JSON.parse(localStorage.getItem('sync_queue') || '[]');
    let html5QrCode = null;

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
          const author = (bookData.authors && bookData.authors.length > 0) ? bookData.authors[0].name : 'Unknown Author';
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

    function renderBooks() {
      const query = document.getElementById('searchInput').value.trim().toLowerCase();
      const searchDiv = document.getElementById('searchResults');
      const allDiv = document.getElementById('allBooksList');
      document.getElementById('bookCount').textContent = books.length;

      if (query) {
        const matches = books.filter(b =>
          b.Title.toLowerCase().includes(query) ||
          b.Author.toLowerCase().includes(query) ||
          String(b.ISBN || '').includes(query)
        );
        if (matches.length > 0) {
          searchDiv.innerHTML = `<div style="color:#059669;font-weight:600;">✅ Yes! Found ${matches.length}:</div>` +
            matches.map(b => `<div class="book-item"><strong>${b.Title}</strong> — ${b.Author} (${b.Status})</div>`).join('');
        } else {
          searchDiv.innerHTML = `<div style="color:#dc2626;font-weight:600;">❌ Not in your library yet.</div>`;
        }
      } else {
        searchDiv.innerHTML = '';
      }

      allDiv.innerHTML = books.length === 0
        ? '<p style="color:#6e6e73;">No books saved yet.</p>'
        : books.map(b => `
            <div class="book-item">
              <strong>${b.Title}</strong><br/>
              <span style="color:#6e6e73;font-size:14px;">${b.Author} • ${b.Status}${b.ISBN ? ' • ISBN: ' + b.ISBN : ''}</span>
              ${b.pending ? '<span class="pending"> • Waiting to sync</span>' : ''}
            </div>
          `).join('');
    }

    renderBooks();
    updateConnectionUI();
  </script>
</body>
</html>
"""

SW_JS = """
const CACHE_NAME = 'book-app-v2';
const ASSETS = [
  '/',
  'https://cdn.jsdelivr.net/npm/html5-qrcode@2.3.8/html5-qrcode.min.js'
];
self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS)));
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
