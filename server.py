import json
import os
import uuid
from pathlib import Path

from flask import Flask, Response, jsonify, make_response, request, send_from_directory

app = Flask(__name__)

VOTES_FILE = Path("votes.json")
MEMES_DIR = Path("memes")
METADATA_FILE = MEMES_DIR / "metadata.json"
ADMIN_KEY = os.environ.get("ADMIN_KEY", "koolab")


def load_votes() -> dict:
    if VOTES_FILE.exists():
        try:
            return json.loads(VOTES_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return {}


def save_votes(votes: dict) -> None:
    VOTES_FILE.write_text(json.dumps(votes, indent=2))


def get_voter_id() -> tuple[str, bool]:
    """Get or create a voter ID from cookie. Returns (id, is_new)."""
    vid = request.cookies.get("voter_id")
    if vid:
        return vid, False
    return str(uuid.uuid4())[:8], True


@app.after_request
def add_no_cache(response):
    if response.content_type and "text/html" in response.content_type:
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return response


@app.route("/")
def index():
    return send_from_directory("output", "gallery.html")


@app.route("/memes/<path:filename>")
def serve_meme(filename):
    return send_from_directory("memes", filename)


@app.route("/api/votes", methods=["GET"])
def get_votes():
    vid, is_new = get_voter_id()
    votes = load_votes()

    # Build response: for each meme, total ups, total downs, and this user's vote
    result = {}
    for meme_id, meme_votes in votes.items():
        ups = sum(1 for v in meme_votes.values() if v == "up")
        downs = sum(1 for v in meme_votes.values() if v == "down")
        my_vote = meme_votes.get(vid)
        result[meme_id] = {"up": ups, "down": downs, "my": my_vote}

    resp = make_response(jsonify(result))
    if is_new:
        resp.set_cookie("voter_id", vid, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


@app.route("/api/vote", methods=["POST"])
def cast_vote():
    vid, is_new = get_voter_id()
    data = request.get_json()
    meme_id = data.get("meme_id", "")
    direction = data.get("direction", "")  # "up", "down", or "none"

    if not meme_id or direction not in ("up", "down", "none"):
        return jsonify({"error": "bad request"}), 400

    votes = load_votes()
    if meme_id not in votes:
        votes[meme_id] = {}

    if direction == "none":
        votes[meme_id].pop(vid, None)
    else:
        votes[meme_id][vid] = direction

    save_votes(votes)

    # Return updated totals
    ups = sum(1 for v in votes[meme_id].values() if v == "up")
    downs = sum(1 for v in votes[meme_id].values() if v == "down")
    my_vote = votes[meme_id].get(vid)

    resp = make_response(jsonify({"up": ups, "down": downs, "my": my_vote}))
    if is_new:
        resp.set_cookie("voter_id", vid, max_age=60 * 60 * 24 * 365, samesite="Lax")
    return resp


def load_metadata() -> list:
    if METADATA_FILE.exists():
        try:
            return json.loads(METADATA_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return []


def save_metadata(memes: list) -> None:
    METADATA_FILE.write_text(json.dumps(memes, indent=2))


@app.route("/api/delete", methods=["POST"])
def delete_meme():
    data = request.get_json()
    key = data.get("admin_key", "")
    meme_id = data.get("meme_id", "")

    if key != ADMIN_KEY:
        return jsonify({"error": "unauthorized"}), 403
    if not meme_id:
        return jsonify({"error": "bad request"}), 400

    # Remove from metadata
    memes = load_metadata()
    removed = None
    remaining = []
    for m in memes:
        if m["file_id"] == meme_id and removed is None:
            removed = m
        else:
            remaining.append(m)

    if not removed:
        return jsonify({"error": "not found"}), 404

    save_metadata(remaining)

    # Delete the image file
    img_path = MEMES_DIR / removed["local_filename"]
    if img_path.exists():
        img_path.unlink()

    # Remove votes for this meme
    votes = load_votes()
    votes.pop(meme_id, None)
    save_votes(votes)

    # Regenerate gallery
    from gallery_generator import GalleryGenerator
    GalleryGenerator().generate()

    return jsonify({"ok": True, "remaining": len(remaining)})


if __name__ == "__main__":
    print("Serving gallery at http://localhost:5050")
    print(f"Admin URL: http://localhost:5050/?admin={ADMIN_KEY}")
    app.run(host="0.0.0.0", port=5050, debug=False)
