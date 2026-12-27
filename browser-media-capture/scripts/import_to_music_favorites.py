#!/usr/bin/env python3
"""Import a local audio file into Music.app and mark the library track favorited."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


APPLESCRIPT = r'''
on run argv
  set audioPath to item 1 of argv
  set trackTitle to item 2 of argv
  set artistName to item 3 of argv
  set albumName to item 4 of argv
  set albumArtistName to item 5 of argv
  set favoriteFlag to item 6 of argv
  set lyricsPath to item 7 of argv
  set artworkPath to item 8 of argv

  tell application "Music"
    set targetTrack to missing value

    repeat with candidate in file tracks of library playlist 1
      try
        set locText to POSIX path of (location of candidate as alias)
        if locText is audioPath then
          set targetTrack to candidate
          exit repeat
        end if
      end try
    end repeat

    if targetTrack is missing value and trackTitle is not "" and artistName is not "" then
      repeat with candidate in file tracks of library playlist 1
        try
          if (name of candidate is trackTitle) and (artist of candidate is artistName) then
            if albumName is "" or album of candidate is albumName then
              set targetTrack to candidate
              exit repeat
            end if
          end if
        end try
      end repeat
    end if

    if targetTrack is missing value then
      set addedTracks to add (audioPath as POSIX file) to library playlist 1
      if class of addedTracks is list then
        set targetTrack to item 1 of addedTracks
      else
        set targetTrack to addedTracks
      end if
    end if

    try
      refresh targetTrack
    end try

    -- Music can briefly reject metadata writes while it copies a new file into
    -- its managed Media folder. The import file is already tagged, so these
    -- assignments are best-effort corrections rather than a single point of
    -- failure.
    try
      if trackTitle is not "" then set name of targetTrack to trackTitle
    end try
    try
      if artistName is not "" then set artist of targetTrack to artistName
    end try
    try
      if albumName is not "" then set album of targetTrack to albumName
    end try
    try
      if albumArtistName is not "" then set album artist of targetTrack to albumArtistName
    end try
    try
      set media kind of targetTrack to song
    end try
    if favoriteFlag is "true" then set favorited of targetTrack to true

    set lyricsSet to false
    if lyricsPath is not "" then
      try
        set lyricText to read (lyricsPath as POSIX file) as «class utf8»
        set lyrics of targetTrack to lyricText
        set lyricsSet to true
      end try
    end if

    set artworkSet to false
    if artworkPath is not "" then
      try
        set artData to (read (artworkPath as POSIX file) as picture)
        if (count of artworks of targetTrack) is greater than 0 then
          set data of artwork 1 of targetTrack to artData
          set artworkSet to true
        else
          try
            make new artwork at targetTrack with properties {data:artData}
            set artworkSet to true
          end try
        end if
      end try
    end if

    delay 0.2
    set locText to ""
    try
      set locText to POSIX path of (location of targetTrack as alias)
    end try

    set inFavorites to false
    try
      repeat with favTrack in tracks of playlist "喜爱歌曲"
        try
          if database ID of favTrack is database ID of targetTrack then
            set inFavorites to true
            exit repeat
          end if
        end try
      end repeat
    end try

    return (database ID of targetTrack as text) & tab & ¬
      (name of targetTrack as text) & tab & ¬
      (artist of targetTrack as text) & tab & ¬
      (album of targetTrack as text) & tab & ¬
      (favorited of targetTrack as text) & tab & ¬
      (inFavorites as text) & tab & ¬
      (lyricsSet as text) & tab & ¬
      (artworkSet as text) & tab & ¬
      ((count of artworks of targetTrack) as text) & tab & ¬
      locText
  end tell
end run
'''


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import a local audio file into Music.app and favorite it."
    )
    parser.add_argument("--file", required=True, help="Local audio file path")
    parser.add_argument("--title", required=True, help="Track title to set in Music")
    parser.add_argument("--artist", required=True, help="Track artist to set in Music")
    parser.add_argument("--album", default="", help="Album name to set in Music")
    parser.add_argument(
        "--album-artist",
        default="",
        help="Album artist to set in Music; defaults to --artist",
    )
    parser.add_argument(
        "--no-favorite",
        action="store_true",
        help="Import and set metadata without marking the track favorited",
    )
    parser.add_argument("--artwork-file", help="Cover image file to attach")
    parser.add_argument("--artwork-url", help="Cover image URL to download and attach")
    parser.add_argument(
        "--lyrics-file",
        help="Lyrics text/LRC file to write into Music's lyrics field",
    )
    parser.add_argument("--lyrics", help="Lyrics text to write into Music")
    parser.add_argument("--lyrics-url", help="Lyrics text/LRC URL to download and write")
    parser.add_argument(
        "--strip-lrc-timestamps",
        action="store_true",
        help="Remove [mm:ss.xx] style timestamps before writing lyrics. This is now the default for Music.app lyrics.",
    )
    parser.add_argument(
        "--keep-lrc-timestamps",
        action="store_true",
        help="Preserve [mm:ss.xx] style timestamps in the Music lyrics field",
    )
    parser.add_argument("--referer", help="Referer header for artwork/lyrics URLs")
    parser.add_argument(
        "--user-agent",
        default=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
        ),
        help="User-Agent header for artwork/lyrics URLs",
    )
    return parser.parse_args()


def download_url(url: str, destination: Path, args: argparse.Namespace) -> Path:
    headers = {"User-Agent": args.user_agent}
    if args.referer:
        headers["Referer"] = args.referer
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        destination.write_bytes(response.read())
    return destination


def strip_lrc_timestamps(text: str) -> str:
    lines: list[str] = []
    for line in text.splitlines():
        line = re.sub(r"^(?:\[[0-9:.]+\])+", "", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


def prepare_lyrics(args: argparse.Namespace, temp_dir: Path) -> Path | None:
    sources = [args.lyrics is not None, args.lyrics_file is not None, args.lyrics_url is not None]
    if sum(sources) > 1:
        raise ValueError("provide only one of --lyrics, --lyrics-file, or --lyrics-url")
    if args.lyrics is not None:
        text = args.lyrics
    elif args.lyrics_file:
        text = Path(args.lyrics_file).expanduser().read_text(encoding="utf-8")
    elif args.lyrics_url:
        lyrics_path = temp_dir / "lyrics.txt"
        download_url(args.lyrics_url, lyrics_path, args)
        text = lyrics_path.read_text(encoding="utf-8")
    else:
        return None

    if args.strip_lrc_timestamps or not args.keep_lrc_timestamps:
        text = strip_lrc_timestamps(text)
    output = temp_dir / "lyrics-prepared.txt"
    output.write_text(text, encoding="utf-8")
    return output


def prepare_artwork(args: argparse.Namespace, temp_dir: Path) -> Path | None:
    if args.artwork_file and args.artwork_url:
        raise ValueError("provide only one of --artwork-file or --artwork-url")
    if args.artwork_file:
        path = Path(args.artwork_file).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"artwork file not found: {path}")
        return path
    if args.artwork_url:
        suffix = Path(urllib.parse.urlparse(args.artwork_url).path).suffix or ".jpg"
        artwork_path = temp_dir / f"artwork{suffix}"
        return download_url(args.artwork_url, artwork_path, args)
    return None


def safe_filename(value: str) -> str:
    value = value.strip()
    value = re.sub(r"[\x00-\x1f]+", " ", value)
    value = re.sub(r'[<>:"|?*/\\]+', "-", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip(" .") or "audio"


def cleanup_partial_import(raw_stem: str) -> None:
    script = r'''
on run argv
  set rawName to item 1 of argv
  tell application "Music"
    set removedPaths to {}
    repeat with candidate in file tracks of library playlist 1
      try
        if (name of candidate is rawName) and (artist of candidate is "") and (album of candidate is "") then
          set locText to ""
          try
            set locText to POSIX path of (location of candidate as alias)
          end try
          delete candidate
          if locText is not "" then set end of removedPaths to locText
        end if
      end try
    end repeat
    return removedPaths
  end tell
end run
'''
    result = subprocess.run(
        ["osascript", "-e", script, raw_stem],
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        return
    for line in result.stdout.replace(", ", "\n").splitlines():
        path = Path(line.strip())
        if path.name == f"{raw_stem}{path.suffix}":
            try:
                path.unlink()
            except OSError:
                pass


def music_has_file_track(path: Path) -> bool:
    script = r'''
on run argv
  set audioPath to item 1 of argv
  tell application "Music"
    repeat with candidate in file tracks of library playlist 1
      try
        if (POSIX path of (location of candidate as alias)) is audioPath then
          return "true"
        end if
      end try
    end repeat
  end tell
  return "false"
end run
'''
    result = subprocess.run(
        ["osascript", "-e", script, str(path)],
        text=True,
        capture_output=True,
        check=False,
    )
    return result.returncode == 0 and result.stdout.strip() == "true"


def embed_artwork_with_ffmpeg(
    audio_path: Path,
    artwork_path: Path,
    temp_dir: Path,
    output_stem: str,
    *,
    title: str = "",
    artist: str = "",
    album: str = "",
    album_artist: str = "",
) -> Path:
    """Return a tagged temp audio file with embedded cover art."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return audio_path

    suffix = audio_path.suffix.lower()
    output = temp_dir / f"{safe_filename(output_stem)}{suffix or '.mp3'}"
    metadata_args: list[str] = []
    for key, value in (
        ("title", title),
        ("artist", artist),
        ("album", album),
        ("album_artist", album_artist),
    ):
        if value:
            metadata_args.extend(["-metadata", f"{key}={value}"])

    if suffix == ".mp3":
        command = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(audio_path),
            "-i",
            str(artwork_path),
            "-map",
            "0:a",
            "-map",
            "1:v",
            "-c",
            "copy",
            "-id3v2_version",
            "3",
            *metadata_args,
            "-metadata:s:v",
            "title=Album cover",
            "-metadata:s:v",
            "comment=Cover (front)",
            str(output),
        ]
    else:
        command = [
            ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            str(audio_path),
            "-i",
            str(artwork_path),
            "-map",
            "0:a",
            "-map",
            "1:v",
            "-c",
            "copy",
            *metadata_args,
            "-disposition:v",
            "attached_pic",
            str(output),
        ]

    result = subprocess.run(command, text=True, capture_output=True, check=False)
    if result.returncode != 0 or not output.exists():
        return audio_path
    return output


def embed_artwork_in_place(
    audio_path: Path,
    artwork_path: Path,
    temp_dir: Path,
    *,
    title: str = "",
    artist: str = "",
    album: str = "",
    album_artist: str = "",
) -> Path:
    tagged = embed_artwork_with_ffmpeg(
        audio_path,
        artwork_path,
        temp_dir,
        audio_path.stem,
        title=title,
        artist=artist,
        album=album,
        album_artist=album_artist,
    )
    if tagged == audio_path:
        return audio_path
    shutil.copy2(tagged, audio_path)
    return audio_path


def main() -> int:
    args = parse_args()
    path = Path(args.file).expanduser().resolve()
    if not path.exists():
        print(f"file not found: {path}", file=sys.stderr)
        return 1
    if not path.is_file():
        print(f"not a file: {path}", file=sys.stderr)
        return 1

    album_artist = args.album_artist or args.artist
    favorite_flag = "false" if args.no_favorite else "true"

    try:
        with tempfile.TemporaryDirectory(prefix="music-import-assets-") as temp:
            temp_dir = Path(temp)
            lyrics_path = prepare_lyrics(args, temp_dir)
            artwork_path = prepare_artwork(args, temp_dir)
            import_path = path
            apple_artwork_path = artwork_path
            if artwork_path:
                if music_has_file_track(path):
                    import_path = embed_artwork_in_place(
                        path,
                        artwork_path,
                        temp_dir,
                        title=args.title,
                        artist=args.artist,
                        album=args.album,
                        album_artist=album_artist,
                    )
                else:
                    import_stem = safe_filename(f"{args.artist} - {args.title}")
                    import_path = embed_artwork_with_ffmpeg(
                        path,
                        artwork_path,
                        temp_dir,
                        import_stem,
                        title=args.title,
                        artist=args.artist,
                        album=args.album,
                        album_artist=album_artist,
                    )
                # Keep passing artwork_path to Music as well. Embedding gets the
                # cover into the local file; setting artwork 1 nudges Music's
                # library metadata and iCloud Music Library more reliably.

            result = subprocess.run(
                [
                    "osascript",
                    "-e",
                    APPLESCRIPT,
                    str(import_path),
                    args.title,
                    args.artist,
                    args.album,
                    album_artist,
                    favorite_flag,
                    str(lyrics_path or ""),
                    str(apple_artwork_path or ""),
                ],
                text=True,
                capture_output=True,
                check=False,
            )
    except (OSError, ValueError, urllib.error.URLError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    if result.returncode != 0:
        if "import_path" in locals():
            cleanup_partial_import(Path(import_path).stem)
        print(result.stderr.strip() or result.stdout.strip(), file=sys.stderr)
        return result.returncode

    fields = result.stdout.rstrip("\n").split("\t")
    if len(fields) != 10:
        print(result.stdout.strip())
        return 0

    (
        database_id,
        title,
        artist,
        album,
        favorited,
        in_favorites,
        lyrics_set,
        artwork_set,
        artwork_count,
        location,
    ) = fields
    print(
        json.dumps(
            {
                "database_id": int(database_id),
                "title": title,
                "artist": artist,
                "album": album,
                "favorited": favorited == "true",
                "in_favorites_playlist": in_favorites == "true",
                "lyrics_set": lyrics_set == "true",
                "artwork_set": artwork_set == "true",
                "artwork_count": int(artwork_count),
                "location": location,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
