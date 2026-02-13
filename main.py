import argparse
import os
import sys

from dotenv import load_dotenv


def main():
    load_dotenv()

    parser = argparse.ArgumentParser(description="Slack Meme Scraper - Multi-Agent System")
    parser.add_argument("--days", type=int, default=30, help="How many days back to look (default: 30)")
    parser.add_argument("--channel", type=str, default="random", help="Slack channel name (default: random)")
    parser.add_argument("--confidence", type=float, default=0.6, help="Meme detection confidence threshold (default: 0.6)")
    parser.add_argument("--gallery-only", action="store_true", help="Regenerate gallery from existing metadata")
    parser.add_argument("--skip-gallery", action="store_true", help="Scrape and classify only, skip gallery generation")
    args = parser.parse_args()

    # Validate env vars
    slack_token = os.getenv("SLACK_BOT_TOKEN", "")
    openai_key = os.getenv("OPENAI_API_KEY", "")

    if not args.gallery_only:
        if not slack_token:
            print("Error: SLACK_BOT_TOKEN not set in .env")
            print("Create a Slack App at https://api.slack.com/apps with scopes:")
            print("  channels:read, channels:history, files:read, users:read")
            sys.exit(1)
        if not openai_key:
            print("Error: OPENAI_API_KEY not set in .env")
            print("Get your API key at https://platform.openai.com/api-keys")
            sys.exit(1)

    # Gallery-only mode
    if args.gallery_only:
        from gallery_generator import GalleryGenerator

        print("=== Regenerating gallery from existing metadata ===")
        gallery = GalleryGenerator()
        path = gallery.generate()
        if path:
            print(f"\nDone! Open {path} in your browser.")
        return

    # Full pipeline
    from slack_scraper import SlackScraper
    from meme_classifier import MemeClassifier
    from downloader import MemeDownloader
    from gallery_generator import GalleryGenerator

    # Step 1: Scrape
    print(f"=== Step 1/4: Scraping #{args.channel} (last {args.days} days) ===")
    scraper = SlackScraper(slack_token)
    images = scraper.fetch_images(args.channel, args.days)

    if not images:
        print("No images found. Make sure the bot is invited to the channel.")
        return

    # Step 2: Classify
    print(f"\n=== Step 2/4: Classifying {len(images)} images with GPT-4o Vision ===")
    classifier = MemeClassifier(openai_key, slack_token, args.confidence)
    classified = classifier.classify_batch(images)

    if not classified:
        print("No memes detected in this batch.")
        return

    print(f"\n  Found {len(classified)} memes out of {len(images)} images")

    # Step 3: Download
    print(f"\n=== Step 3/4: Downloading {len(classified)} memes ===")
    downloader = MemeDownloader(slack_token)
    memes = downloader.download_memes(classified)

    # Step 4: Gallery
    if not args.skip_gallery:
        print("\n=== Step 4/4: Generating gallery ===")
        gallery = GalleryGenerator()
        path = gallery.generate(memes)
        if path:
            print(f"\nDone! Open {path} in your browser.")
    else:
        print("\n=== Skipping gallery (--skip-gallery) ===")
        print(f"\nDone! {len(memes)} memes saved to memes/")


if __name__ == "__main__":
    main()
