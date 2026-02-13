# Koo Lab Slack Meme Gallery

A multi-agent Python system that scrapes a Slack channel, uses AI vision to identify memes (filtering out reaction GIFs, code screenshots, etc.), downloads them, and generates a static HTML gallery with real-time voting via Firebase.

## Architecture

```
Slack #random
      |
      v
SlackScraper         -- Fetches messages & extracts image references
      |
      v
MemeClassifier       -- GPT-4o-mini Vision classifies meme vs not-meme
      |
      v
MemeDownloader       -- Downloads approved memes to disk
      |
      v
GalleryGenerator     -- Produces index.html with Firebase voting
```

### Agents

| File | Role |
|------|------|
| `slack_scraper.py` | Fetches images from Slack via `conversations.history`, resolves usernames, handles pagination and rate limits |
| `meme_classifier.py` | Sends thumbnails to GPT-4o-mini Vision with a classification prompt. Returns `meme` or `not_meme` with confidence score |
| `downloader.py` | Downloads full-res images to `memes/`, maintains `memes/metadata.json`, skips duplicates |
| `gallery_generator.py` | Generates a self-contained `index.html` with dark theme, voting (Firebase), sorting, and admin delete |

### Shared

| File | Purpose |
|------|---------|
| `models.py` | `SlackImage` and `MemeMetadata` dataclasses |
| `main.py` | CLI orchestrator that runs the 4-agent pipeline |
| `server.py` | Optional Flask server for local development (not needed for production) |

## Setup

### 1. Environment variables

Create a `.env` file:

```
SLACK_BOT_TOKEN=xoxb-...
OPENAI_API_KEY=sk-...
```

### 2. Slack App

Create a Slack App at https://api.slack.com/apps with these Bot Token Scopes:

- `channels:read` — list channels
- `channels:history` — read messages
- `files:read` — download files
- `users:read` — resolve user names

Install to your workspace and invite the bot to the target channel.

### 3. Install dependencies

```bash
pip install slack_sdk openai requests python-dotenv Pillow flask
```

### 4. Firebase (for shared voting)

1. Go to https://console.firebase.google.com
2. Create a project
3. Create a Realtime Database in test mode
4. Update security rules to allow read/write
5. Firebase config is embedded in `gallery_generator.py`

## Usage

```bash
# Full pipeline: scrape, classify, download, generate gallery
python main.py --days 30

# Scan all history
python main.py --days 99999

# Different channel or confidence threshold
python main.py --channel memes --confidence 0.8

# Regenerate gallery from existing metadata (no Slack/API calls)
python main.py --gallery-only

# Scrape and classify only, skip gallery
python main.py --skip-gallery
```

## CLI Options

| Flag | Default | Description |
|------|---------|-------------|
| `--days N` | 30 | How far back to look |
| `--channel NAME` | random | Which Slack channel |
| `--confidence N` | 0.6 | Meme detection threshold (0-1) |
| `--gallery-only` | — | Regenerate HTML from existing metadata |
| `--skip-gallery` | — | Scrape/classify only, no HTML |

## Deployment (GitHub Pages)

Copy to your GitHub Pages repo:

```
your-repo/
  index.html    ← generated gallery
  memes/        ← image files
```

Push and it's live. Voting works via Firebase — no server needed.

### Admin mode

Append `?admin=koolab` to the URL to see delete buttons on each card.

## Cost

~$0.004 per image classification with GPT-4o-mini. 100 images ~ $0.40, 500 images ~ $2.00.

## File Structure

```
slackbot/
  .env                     # API tokens
  requirements.txt         # Python dependencies
  main.py                  # CLI orchestrator
  models.py                # Shared dataclasses
  slack_scraper.py         # Agent 1: Slack channel scraper
  meme_classifier.py       # Agent 2: GPT-4o-mini vision classifier
  downloader.py            # Agent 3: Image downloader
  gallery_generator.py     # Agent 4: HTML gallery generator
  server.py                # Optional Flask dev server
  index.html               # Generated gallery (deploy this)
  memes/                   # Downloaded meme images (deploy this)
    metadata.json           # Meme metadata
  votes.json               # Local vote storage (Flask only)
```
