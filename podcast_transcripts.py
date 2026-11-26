"""Download podcast transcripts by show name, Apple Podcasts link, Spotify link or RSS feed.

    python podcast_transcripts.py "Planet Money" --episodes 2
    python podcast_transcripts.py https://podcasts.apple.com/us/podcast/the-daily/id1200361736 --keywords tariffs "interest rates"
    python podcast_transcripts.py --file shows.txt --only-new      # for cron: each episode is transcribed one time

Writes one .txt file per episode to transcripts/ and every row to transcripts/episodes.jsonl.
"""
import argparse
import json
import os
import re
import sys

from apify_client import ApifyClient

ACTOR = "sauliusautomatesit/podcast-transcript-scraper"
PODCASTS_PER_RUN = 10


def slug(text, limit=60):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:limit] or "untitled"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("podcasts", nargs="*", help="show names, Apple Podcasts links, Spotify links or RSS feeds")
    parser.add_argument("--file", help="text file with one podcast per line")
    parser.add_argument("--episodes", type=int, default=1, help="newest episodes per show, 1 to 25 (default 1)")
    parser.add_argument("--since", help="only episodes published on or after this date, for example 2026-11-01")
    parser.add_argument("--title-contains", help="only episodes with this phrase in the title")
    parser.add_argument("--keywords", nargs="+", help="words or phrases to find in each transcript, with timestamps")
    parser.add_argument("--only-new", action="store_true", help="skip episodes that an earlier run already delivered")
    parser.add_argument("--monitor-name", default="podcast-monitor", help="name of the memory used by --only-new")
    parser.add_argument("--lang", help="language code of the audio, for example en or es (default: detect)")
    parser.add_argument("--srt", action="store_true", help="also save SRT subtitles")
    parser.add_argument("--out-dir", default="transcripts")
    parser.add_argument("--max-spend", type=float, default=1.0, help="hard spending cap per run in USD (default 1)")
    args = parser.parse_args()

    token = os.environ.get("APIFY_TOKEN")
    if not token:
        sys.exit("Set APIFY_TOKEN first (Apify Console > Settings > API & Integrations).")

    podcasts = list(args.podcasts)
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            podcasts += [line.strip() for line in f if line.strip() and not line.startswith("#")]
    if not podcasts:
        sys.exit("Give at least one show name, Apple Podcasts link, Spotify link or RSS feed.")

    run_input = {
        "maxEpisodesPerPodcast": args.episodes,
        "outputFormats": ["text", "segments"] + (["srt"] if args.srt else []),
    }
    if args.since:
        run_input["publishedAfter"] = args.since
    if args.title_contains:
        run_input["episodeTitleContains"] = args.title_contains
    if args.keywords:
        run_input["keywords"] = args.keywords
    if args.only_new:
        run_input["onlyNewEpisodes"] = True
        run_input["monitorName"] = args.monitor_name
    if args.lang:
        run_input["language"] = args.lang

    client = ApifyClient(token)
    os.makedirs(args.out_dir, exist_ok=True)
    saved = 0
    with open(os.path.join(args.out_dir, "episodes.jsonl"), "a", encoding="utf-8") as jsonl:
        # The Actor takes up to 10 podcasts per run.
        for start in range(0, len(podcasts), PODCASTS_PER_RUN):
            batch = podcasts[start:start + PODCASTS_PER_RUN]
            run = client.actor(ACTOR).call(run_input={**run_input, "podcasts": batch},
                                           max_total_charge_usd=args.max_spend, logger=None)
            if run is None or run.status != "SUCCEEDED":
                sys.exit(f"Run did not succeed: {run.status if run else 'not found'}")
            rows = 0
            for item in client.dataset(run.default_dataset_id).iterate_items():
                rows += 1
                jsonl.write(json.dumps(item, ensure_ascii=False) + "\n")
                if item.get("errorCode"):
                    # Unknown show, feed that does not open, episode with no speech: these rows cost no audio minutes.
                    print(f"skipped {item.get('podcast') or item.get('url')}: {item.get('error')}")
                    continue
                date = (item.get("publishedAt") or "")[:10] or "undated"
                name = f"{date}-{slug(item.get('podcastTitle'), 30)}-{slug(item.get('title'))}"
                with open(os.path.join(args.out_dir, name + ".txt"), "w", encoding="utf-8") as f:
                    f.write(item["text"])
                if item.get("srt"):
                    with open(os.path.join(args.out_dir, name + ".srt"), "w", encoding="utf-8") as f:
                        f.write(item["srt"])
                saved += 1
                print(f"{date}  {item.get('durationMinutes', 0):>6} min  {item.get('wordCount', 0):>6} words  "
                      f"{item.get('podcastTitle')} | {(item.get('title') or '')[:60]}")
                for hit in item.get("keywordMentions") or []:
                    if hit["count"]:
                        first = hit["mentions"][0]
                        print(f"    \"{hit['keyword']}\" x{hit['count']}, first at {first['timestamp']}: {first['text'][:90]}")
            if not rows:
                print("no new episode")

    print(f"\n{saved} transcripts saved to {args.out_dir}/")


if __name__ == "__main__":
    main()
