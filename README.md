# Podcast transcripts in Python: by show name, Apple Podcasts, Spotify or RSS

`podcast_transcripts.py` gets the transcript of the newest episodes of any public podcast. Give it a show
name, an Apple Podcasts link, a Spotify link or an RSS feed. It saves one text file per episode, can save
SRT subtitles, and tells you where your keywords are said, with timestamps. With `--only-new` it is a
podcast monitor for cron: each episode is transcribed one time.

## The free options first

- **Check if a transcript already exists.** Apple Podcasts shows transcripts in its app for many shows, and
  some shows publish them on their website. That is free, but there is no bulk export and no API.
- **Run Whisper yourself.** A podcast is an RSS feed with an MP3 link in it, so this works on your own
  machine:

```python
import feedparser
import requests
from faster_whisper import WhisperModel

feed = feedparser.parse("https://feeds.npr.org/500005/podcast.xml")
audio_url = feed.entries[0].enclosures[0].href
with open("episode.mp3", "wb") as f:
    f.write(requests.get(audio_url, timeout=120).content)

model = WhisperModel("small", device="cpu", compute_type="int8")
segments, info = model.transcribe("episode.mp3", vad_filter=True)
print(" ".join(segment.text.strip() for segment in segments))
```

  It costs nothing but your compute. On a CPU a long episode takes a while, the larger models need a GPU to
  be quick, and you write the rest yourself: finding the feed from a show name or a Spotify link, picking
  episodes, remembering which ones are done, retries.

## The hosted option this repo uses

`podcast_transcripts.py` calls the
[Podcast Transcript Scraper](https://apify.com/sauliusautomatesit/podcast-transcript-scraper) on Apify. It
finds the show, downloads the episode audio and transcribes it with Whisper large-v3-turbo. Disclosure: I
build and maintain that Actor. It is pay per audio minute (prices below), and every run has a spending cap.

### Setup

```bash
git clone https://github.com/saulius876-lgtm/podcast-transcripts-python
cd podcast-transcripts-python
pip install -r requirements.txt
export APIFY_TOKEN=your_token   # Windows PowerShell: $env:APIFY_TOKEN="your_token"
```

The token is in [Apify Console](https://console.apify.com/settings/integrations) under
Settings > API & Integrations. A free Apify account works.

### A show by name, with keywords

```bash
python podcast_transcripts.py "NPR News Now" --keywords NPR "Supreme Court"
```

Output from a real run on 26 Nov 2026:

```text
2026-11-26    5.06 min     723 words  NPR News Now | 4pm ET, November 26 | The latest headlines from NPR
    "NPR" x9, first at 00:00:00: This is NPR News Now.
    "Supreme Court" x2, first at 00:00:11: The Supreme Court is preparing to hear arguments over the Trump administration's use of

1 transcripts saved to transcripts/
```

The transcript is in `transcripts/2026-11-26-npr-news-now-4pm-et-november-26-the-latest-headlines-from-npr.txt`.
Every row, with the show notes, the audio link, the segments with timestamps and all keyword mentions, is
in `transcripts/episodes.jsonl`.

A show that cannot be found is reported and costs no audio minutes:

```text
skipped zzqx no such podcast 91827: No podcast named "zzqx no such podcast 91827" with a public RSS feed was found in the Apple Podcasts directory. ...
```

### More examples

```bash
# The 3 newest episodes of two shows, from an Apple Podcasts link and a Spotify link
python podcast_transcripts.py https://podcasts.apple.com/us/podcast/the-daily/id1200361736 \
    https://open.spotify.com/show/6BRSvIBNQnB68GuoXJRCnQ --episodes 3

# Episodes since a date, with SRT subtitles
python podcast_transcripts.py "Planet Money" --since 2026-11-01 --episodes 10 --srt

# A list of shows from a file, one per line
python podcast_transcripts.py --file shows.txt
```

### Monitor shows with cron

`--only-new` remembers the delivered episodes in your Apify account, so a daily job transcribes each new
episode one time. A run that finds nothing new costs no audio minutes.

```bash
# every day at 07:00: new episodes of my shows, and where my brand is mentioned
0 7 * * * cd /home/me/podcast-transcripts-python && APIFY_TOKEN=... python podcast_transcripts.py \
    --file shows.txt --only-new --monitor-name my-shows --keywords "Acme" "Acme Corp" >> monitor.log
```

In the real test of 26 Nov 2026, the second run of the same command printed `no new episode`.

## Calling it from your own code

```python
from apify_client import ApifyClient

client = ApifyClient("YOUR_APIFY_TOKEN")
run = client.actor("sauliusautomatesit/podcast-transcript-scraper").call(
    run_input={
        "podcasts": ["Planet Money", "https://feeds.npr.org/500005/podcast.xml"],
        "maxEpisodesPerPodcast": 1,
        "keywords": ["inflation"],
    },
    max_total_charge_usd=1,      # the run stops charging at $1
)
for item in client.dataset(run.default_dataset_id).iterate_items():
    if not item.get("errorCode"):
        print(item["podcastTitle"], "|", item["title"], "|", item["wordCount"], "words")
```

This is `apify-client` 3.x, where `call()` returns a `Run` object. On 1.x and 2.x use
`run["defaultDatasetId"]`. From any other language, POST the same input to
`https://api.apify.com/v2/acts/sauliusautomatesit~podcast-transcript-scraper/runs` with an
`Authorization: Bearer <token>` header, then read the dataset of the run when it finishes. A 60-minute
episode takes about 5 to 8 minutes.

## What it costs

Prices on 26 Nov 2026: **$0.005 per audio minute** ($0.30 per hour of audio) on Apify's free plan, 5% to
15% less on paid plans, plus $0.0001 per run at the default 2 GB of memory. Episodes that fail or have no
speech cost no audio minutes. Apify's free plan includes $5 of usage a month, about 16 hours of audio.

| Job | Roughly |
|---|---:|
| One 5-minute news episode | $0.03 |
| One 60-minute episode | $0.30 |
| A weekly 60-minute show for a month | $1.20 |
| 10 shows monitored, 40 hours of new audio a month | $12 |

If you transcribe hundreds of hours a month and have a GPU, your own Whisper costs less per hour and more of
your time.

## Limits

- Public podcasts only. Private, paid and Spotify-exclusive shows have no public audio.
- Up to 25 newest episodes per show in one run. The script sends 10 shows per run and starts more runs for
  a longer list.
- The transcript does not say who speaks.
- A show name is matched in the Apple Podcasts directory. If the wrong show comes back, use its link.

## License

MIT
