
import re
import html
import tempfile
from pathlib import Path

import yt_dlp


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

CHANNEL_URL = "https://www.youtube.com/@aliabdaal/videos"

MAX_VIDEOS = 100
OUTPUT_FILE = Path("ali_abdaal_transcripts.txt")

# English captions, including auto-generated captions.
SUBTITLE_LANGUAGES = ["en.*"]

# Set to True if YouTube requires your logged-in browser session.
# This uses Chrome cookies on your Mac.
USE_CHROME_COOKIES = False


# --------------------------------------------------
# CAPTION CLEANING
# --------------------------------------------------

TIMESTAMP_PATTERN = re.compile(
    r"^\s*(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3}\s*-->"
)

HTML_TAG_PATTERN = re.compile(r"<[^>]+>")


def clean_caption_file(file_path: Path) -> str:
    """Extract readable text from a VTT or SRT caption file."""

    raw_text = file_path.read_text(encoding="utf-8", errors="ignore")
    lines = raw_text.splitlines()

    cleaned_lines = []
    previous_line = None

    for line in lines:
        line = line.strip()

        # Skip empty lines, timestamps, and subtitle metadata.
        if not line:
            continue

        if line.startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue

        if TIMESTAMP_PATTERN.match(line):
            continue

        if "-->" in line:
            continue

        if re.fullmatch(r"\d+", line):
            continue

        # Remove HTML formatting and decode entities.
        line = HTML_TAG_PATTERN.sub("", line)
        line = html.unescape(line)

        # Normalize whitespace.
        line = re.sub(r"\s+", " ", line).strip()

        if not line:
            continue

        # Remove consecutive duplicate caption lines.
        if line == previous_line:
            continue

        cleaned_lines.append(line)
        previous_line = line

    return " ".join(cleaned_lines)


def find_caption_file(temp_dir: Path, video_id: str):
    """Find the best available English caption file for a video."""

    candidates = (
        list(temp_dir.glob(f"{video_id}*.vtt"))
        + list(temp_dir.glob(f"{video_id}*.srt"))
    )

    if not candidates:
        return None

    def language_priority(path):
        name = path.stem.lower()

        # Prefer a plain English track, then regional variants.
        if ".en." in name or name.endswith(".en"):
            return 0
        if ".en-" in name or ".en_" in name:
            return 1
        return 2

    candidates.sort(key=language_priority)
    return candidates[0]


# --------------------------------------------------
# GET LATEST VIDEOS
# --------------------------------------------------

def get_latest_videos():
    print("Fetching the latest videos from Ali Abdaal's channel...")

    options = {
        "extract_flat": "in_playlist",
        "playlistend": MAX_VIDEOS,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
    }

    with yt_dlp.YoutubeDL(options) as ydl:
        channel_info = ydl.extract_info(CHANNEL_URL, download=False)

    if not channel_info:
        raise RuntimeError("Could not retrieve the channel's video list.")

    entries = channel_info.get("entries") or []

    videos = []
    seen_ids = set()

    for entry in entries:
        if not entry:
            continue

        video_id = entry.get("id")

        if not video_id or video_id in seen_ids:
            continue

        seen_ids.add(video_id)

        videos.append({
            "id": video_id,
            "url": f"https://www.youtube.com/watch?v={video_id}",
            "title": entry.get("title") or "Untitled",
        })

    print(f"Found {len(videos)} videos.")
    return videos


# --------------------------------------------------
# DOWNLOAD CAPTIONS
# --------------------------------------------------

def download_captions(video, temp_dir: Path):
    video_id = video["id"]

    options = {
        "skip_download": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitleslangs": SUBTITLE_LANGUAGES,
        "subtitlesformat": "vtt/best",
        "outtmpl": str(temp_dir / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "ignoreerrors": True,
        "retries": 3,
        "extractor_retries": 3,
    }

    if USE_CHROME_COOKIES:
        options["cookiesfrombrowser"] = ("chrome",)

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(video["url"], download=True)

        if not info:
            return None, "Video metadata unavailable"

        caption_file = find_caption_file(temp_dir, video_id)

        if not caption_file:
            return None, "No English captions available"

        transcript = clean_caption_file(caption_file)

        if not transcript:
            return None, "Caption file was empty"

        return {
            "title": info.get("title") or video["title"],
            "url": video["url"],
            "transcript": transcript,
        }, None

    except Exception as error:
        return None, str(error)


# --------------------------------------------------
# MAIN
# --------------------------------------------------

def main():
    videos = get_latest_videos()

    if not videos:
        print("No videos found. Check the channel URL or yt-dlp installation.")
        return

    successful = 0
    skipped = 0

    with tempfile.TemporaryDirectory(prefix="ali_abdaal_") as temp:
        temp_dir = Path(temp)

        with OUTPUT_FILE.open("w", encoding="utf-8") as output:

            output.write("ALI ABDAAL — YOUTUBE TRANSCRIPTS\n")
            output.write("=" * 70 + "\n\n")

            for index, video in enumerate(videos, start=1):
                print(
                    f"[{index}/{len(videos)}] "
                    f"Processing: {video['title']}"
                )

                result, error = download_captions(video, temp_dir)

                if not result:
                    skipped += 1
                    print(f"  Skipped: {error}")
                    continue

                output.write(result["transcript"])
                output.write("\n\n")

                successful += 1
                print("  Transcript saved.")

    print("\n" + "=" * 50)
    print("PROCESSING COMPLETE")
    print("=" * 50)
    print(f"Videos found:       {len(videos)}")
    print(f"Transcripts saved:  {successful}")
    print(f"Videos skipped:     {skipped}")
    print(f"Output file:        {OUTPUT_FILE.resolve()}")


if __name__ == "__main__":
    main()
