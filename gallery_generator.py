import json
import html
import os
import re
from pathlib import Path
from string import Template

from models import MemeMetadata


def clean_slack_text(text: str) -> str:
    """Strip Slack markup from message text."""
    # <url> → url
    text = re.sub(r'<(https?://[^|>]+)(?:\|([^>]+))?>', lambda m: m.group(2) or m.group(1), text)
    # <@U12345|name> → @name, <@U12345> → @user
    text = re.sub(r'<@\w+\|([^>]+)>', r'@\1', text)
    text = re.sub(r'<@\w+>', '@user', text)
    # <#C12345|channel> → #channel
    text = re.sub(r'<#\w+\|([^>]+)>', r'#\1', text)
    # :emoji_code: → remove
    text = re.sub(r':\w+:', '', text)
    return text.strip()

MEMES_DIR = Path("memes")
METADATA_FILE = MEMES_DIR / "metadata.json"

HTML_TEMPLATE = Template("""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Koo Lab Slack Meme Gallery</title>
<style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    background: #1a1a2e;
    color: #e0e0e0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    padding: 2rem;
  }
  h1 {
    text-align: center;
    margin-bottom: 0.5rem;
    font-size: 2rem;
    color: #fff;
  }
  .subtitle {
    text-align: center;
    color: #888;
    margin-bottom: 2rem;
    font-size: 0.9rem;
  }
  .gallery {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
    gap: 1.2rem;
    max-width: 1400px;
    margin: 0 auto;
  }
  .card {
    background: #16213e;
    border-radius: 12px;
    overflow: hidden;
    border: 1px solid #0f3460;
    transition: transform 0.2s;
  }
  .card:hover {
    transform: translateY(-2px);
    border-color: #533483;
  }
  .card img {
    width: 100%;
    display: block;
  }
  .card-info {
    padding: 0.8rem 1rem;
  }
  .card-meta {
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 0.8rem;
    color: #888;
    margin-bottom: 0.3rem;
  }
  .card-user {
    color: #e94560;
    font-weight: 600;
  }
  .card-text {
    font-size: 0.85rem;
    color: #aaa;
    line-height: 1.4;
    overflow: hidden;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
  }
  .card-actions {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin-top: 0.5rem;
  }
  .card-download {
    display: inline-block;
    padding: 0.3rem 0.7rem;
    border-radius: 6px;
    text-decoration: none;
    font-size: 0.75rem;
    cursor: pointer;
    border: none;
    background: #0f3460;
    color: #e0e0e0;
    transition: background 0.2s;
  }
  .card-download:hover { background: #533483; }
  .delete-btn {
    display: none;
    padding: 0.3rem 0.5rem;
    border-radius: 6px;
    font-size: 0.75rem;
    cursor: pointer;
    border: 1px solid #e94560;
    background: transparent;
    color: #e94560;
    transition: background 0.2s;
  }
  .delete-btn:hover { background: #461220; }
  body.admin-mode .delete-btn { display: inline-block; }
  .vote-group {
    display: flex;
    align-items: center;
    gap: 0.6rem;
    margin-left: auto;
  }
  .vote-item {
    display: flex;
    align-items: center;
    gap: 0.25rem;
  }
  .vote-btn {
    background: #0f3460;
    border: 1px solid #1a4a8a;
    border-radius: 6px;
    color: #e0e0e0;
    cursor: pointer;
    font-size: 1.1rem;
    padding: 0.3rem 0.5rem;
    transition: all 0.15s;
    line-height: 1;
  }
  .vote-btn:hover { border-color: #533483; }
  .vote-btn.active-up {
    background: #1b4332;
    border-color: #52b788;
    color: #52b788;
  }
  .vote-btn.active-down {
    background: #461220;
    border-color: #e94560;
    color: #e94560;
  }
  .vote-count {
    font-size: 0.8rem;
    font-weight: 700;
    min-width: 1rem;
    color: #888;
  }
  .vote-count.pos { color: #52b788; }
  .vote-count.neg { color: #e94560; }
  @media (max-width: 768px) {
    body { padding: 1rem; }
    .gallery { grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 0.8rem; }
  }
  @media (max-width: 480px) {
    .gallery { grid-template-columns: 1fr; }
  }
</style>
</head>
<body>
<h1>Koo Lab Slack Meme Gallery</h1>
<p class="subtitle">$count memes collected
  <select id="sort-select" style="background:#533483;color:#fff;border:none;border-radius:6px;padding:0.3rem 0.6rem;cursor:pointer;font-size:0.85rem;margin-left:0.5rem;">
    <option value="newest">Newest first</option>
    <option value="popular">Most popular</option>
    <option value="upvotes">Most upvotes</option>
    <option value="downvotes">Most downvotes</option>
  </select>
</p>
<div class="gallery" id="gallery">
$cards
</div>
<div id="toast-box" style="position:fixed;top:10px;right:10px;z-index:9999;"></div>
<script src="https://www.gstatic.com/firebasejs/9.23.0/firebase-app-compat.js"></script>
<script src="https://www.gstatic.com/firebasejs/9.23.0/firebase-database-compat.js"></script>
<script>
// Firebase setup
firebase.initializeApp($firebase_config);
var db = firebase.database();

// Visitor ID (persisted in localStorage)
var visitorId = localStorage.getItem('koolab_vid');
if (!visitorId) {
  visitorId = Math.random().toString(36).substr(2, 8);
  localStorage.setItem('koolab_vid', visitorId);
}

// Admin & hidden
var hidden = JSON.parse(localStorage.getItem('koolab_hidden') || '[]');
var isAdmin = new URLSearchParams(window.location.search).get('admin') === 'koolab';
if (isAdmin) document.body.classList.add('admin-mode');

// All votes: { memeId: { visitorId: "up"|"down", ... }, ... }
var allVotes = {};

// Firebase keys can't contain . $$ # [ ] /
function toKey(id) { return id.replace(/[.$$#\[\]\/]/g, '_'); }

function toast(msg, bg) {
  var t = document.createElement('div');
  t.textContent = msg;
  t.style.cssText = 'background:'+(bg||'#333')+';color:#fff;padding:8px 16px;border-radius:8px;margin-bottom:4px;font-size:14px;opacity:1;transition:opacity 0.5s;';
  document.getElementById('toast-box').appendChild(t);
  setTimeout(function(){ t.style.opacity='0'; }, 2000);
  setTimeout(function(){ t.remove(); }, 2500);
}

function countVotes(memeId) {
  var key = toKey(memeId);
  var memeVotes = allVotes[key] || {};
  var up = 0, down = 0, my = null;
  for (var vid in memeVotes) {
    if (memeVotes[vid] === 'up') up++;
    else if (memeVotes[vid] === 'down') down++;
    if (vid === visitorId) my = memeVotes[vid];
  }
  return { up: up, down: down, my: my };
}

function updateCard(card) {
  var id = card.dataset.fileId;
  var v = countVotes(id);

  var upCount = card.querySelector('.up-count');
  var downCount = card.querySelector('.down-count');
  var upBtn = card.querySelector('.vote-up');
  var downBtn = card.querySelector('.vote-down');

  if (upCount) {
    upCount.textContent = v.up;
    upCount.className = 'vote-count up-count' + (v.up > 0 ? ' pos' : '');
  }
  if (downCount) {
    downCount.textContent = v.down;
    downCount.className = 'vote-count down-count' + (v.down > 0 ? ' neg' : '');
  }
  if (upBtn) upBtn.className = 'vote-btn vote-up' + (v.my === 'up' ? ' active-up' : '');
  if (downBtn) downBtn.className = 'vote-btn vote-down' + (v.my === 'down' ? ' active-down' : '');
}

function updateAllCards() {
  document.querySelectorAll('.card').forEach(updateCard);
}

function doVote(memeId, dir, btn) {
  var card = btn.closest('.card');
  if (!card) return;

  var key = toKey(memeId);
  var current = countVotes(memeId).my;
  var newDir = (current === dir) ? null : dir;

  // Optimistic local update
  if (!allVotes[key]) allVotes[key] = {};
  if (newDir) {
    allVotes[key][visitorId] = newDir;
  } else {
    delete allVotes[key][visitorId];
  }
  updateCard(card);

  var ref = db.ref('votes/' + key + '/' + visitorId);
  var op = newDir ? ref.set(newDir) : ref.remove();
  op.then(function() {
    toast(newDir ? (newDir === 'up' ? 'Upvoted!' : 'Downvoted!') : 'Vote removed',
      newDir === 'up' ? '#1b4332' : newDir === 'down' ? '#461220' : '#333');
  }).catch(function(e) {
    toast('Vote failed: ' + e.message, '#900');
  });
}

function doDelete(memeId, btn) {
  if (!isAdmin) return;
  if (!confirm('Hide this meme from your view?')) return;
  var card = btn.closest('.card');
  hidden.push(memeId);
  localStorage.setItem('koolab_hidden', JSON.stringify(hidden));
  card.remove();
  toast('Hidden!', '#461220');
}

// Hide hidden cards
document.querySelectorAll('.card').forEach(function(card) {
  if (hidden.indexOf(card.dataset.fileId) !== -1) card.remove();
});

// Listen for real-time vote updates from Firebase
db.ref('votes').on('value', function(snapshot) {
  allVotes = snapshot.val() || {};
  updateAllCards();
});

// Sort
document.getElementById('sort-select').addEventListener('change', function() {
  var mode = this.value;
  var gallery = document.getElementById('gallery');
  var cards = Array.from(gallery.querySelectorAll('.card'));
  cards.sort(function(a, b) {
    var va = countVotes(a.dataset.fileId);
    var vb = countVotes(b.dataset.fileId);
    var diff = 0;
    if (mode === 'popular') diff = (vb.up - vb.down) - (va.up - va.down);
    else if (mode === 'upvotes') diff = vb.up - va.up;
    else if (mode === 'downvotes') diff = vb.down - va.down;
    else if (mode === 'newest') diff = parseInt(a.dataset.order) - parseInt(b.dataset.order);
    return diff || parseInt(a.dataset.order) - parseInt(b.dataset.order);
  });
  cards.forEach(function(c) { gallery.appendChild(c); });
});
</script>
</body>
</html>""")

CARD_TEMPLATE = Template("""<div class="card" data-file-id="$file_id" data-order="$order">
  <img src="memes/$local_filename" alt="$alt" loading="lazy">
  <div class="card-info">
    <div class="card-meta">
      <span class="card-user">$user</span>
      <span>$date</span>
    </div>
    $text_html
    <div class="card-actions">
      <a class="card-download" href="memes/$local_filename" download="$local_filename">Download</a>
      <button class="delete-btn" type="button" onclick="doDelete('$file_id',this)">Delete</button>
      <div class="vote-group">
        <div class="vote-item">
          <button class="vote-btn vote-up" type="button" onclick="doVote('$file_id','up',this)">&#128077;</button>
          <span class="vote-count up-count">0</span>
        </div>
        <div class="vote-item">
          <button class="vote-btn vote-down" type="button" onclick="doVote('$file_id','down',this)">&#128078;</button>
          <span class="vote-count down-count">0</span>
        </div>
      </div>
    </div>
  </div>
</div>""")


class GalleryGenerator:
    def generate(self, memes: list[MemeMetadata] | None = None) -> str:
        if memes is None:
            memes = self._load_metadata()

        if not memes:
            print("[Gallery] No memes to display")
            return ""

        # Sort by date descending
        memes.sort(key=lambda m: m.posted_date, reverse=True)

        cards = []
        for i, m in enumerate(memes):
            text_html = ""
            if m.message_text:
                cleaned = clean_slack_text(m.message_text[:200])
                if cleaned:
                    escaped = html.escape(cleaned)
                    text_html = f'<p class="card-text">{escaped}</p>'

            card = CARD_TEMPLATE.substitute(
                local_filename=m.local_filename,
                alt=html.escape(m.original_filename),
                user=html.escape(m.user_name),
                date=html.escape(m.posted_date),
                text_html=text_html,
                download_name=html.escape(m.original_filename),
                file_id=html.escape(m.file_id),
                order=i,
            )
            cards.append(card)

        firebase_config = json.dumps({
            "apiKey": os.environ.get("FIREBASE_API_KEY", ""),
            "authDomain": os.environ.get("FIREBASE_AUTH_DOMAIN", ""),
            "databaseURL": os.environ.get("FIREBASE_DATABASE_URL", ""),
            "projectId": os.environ.get("FIREBASE_PROJECT_ID", ""),
            "storageBucket": os.environ.get("FIREBASE_STORAGE_BUCKET", ""),
            "messagingSenderId": os.environ.get("FIREBASE_MESSAGING_SENDER_ID", ""),
            "appId": os.environ.get("FIREBASE_APP_ID", ""),
        })

        page = HTML_TEMPLATE.substitute(
            count=len(memes),
            cards="\n".join(cards),
            firebase_config=firebase_config,
        )

        output_path = Path("index.html")
        with open(output_path, "w") as f:
            f.write(page)

        print(f"[Gallery] Generated {output_path} with {len(memes)} memes")
        return str(output_path)

    def _load_metadata(self) -> list[MemeMetadata]:
        if not METADATA_FILE.exists():
            return []
        try:
            with open(METADATA_FILE) as f:
                items = json.load(f)
            return [MemeMetadata(**m) for m in items]
        except (json.JSONDecodeError, KeyError):
            return []
