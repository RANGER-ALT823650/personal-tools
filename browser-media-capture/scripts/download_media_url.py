#!/usr/bin/env python3
"""Download a captured browser media URL without printing sensitive tokens."""

from __future__ import annotations

import argparse
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from email.message import Message
from pathlib import Path


SENSITIVE_KEY_PARTS = (
    "auth",
    "csrf",
    "token",
    "secret",
    "sig",
    "signature",
    "session",
    "cookie",
    "expire",
    "vuutv",
)


def redact_url(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    if not parts.query:
        return url
    redacted_pairs: list[str] = []
    for key, value in urllib.parse.parse_qsl(parts.query, keep_blank_values=True):
        lower = key.lower()
        if any(part in lower for part in SENSITIVE_KEY_PARTS):
            value_text = "<redacted>"
        else:
            value_text = urllib.parse.quote_plus(value)
        redacted_pairs.append(
            f"{urllib.parse.quote_plus(key)}={value_text}"
        )
    query = "&".join(redacted_pairs)
    return urllib.parse.urlunsplit(
        (parts.scheme, parts.netloc, parts.path, query, parts.fragment)
    )


def sanitize_filename(name: str) -> str:
    name = name.strip().replace(os.sep, "-")
    if os.altsep:
        name = name.replace(os.altsep, "-")
    name = re.sub(r"[\x00-\x1f]+", " ", name)
    name = re.sub(r"\s+", " ", name)
    name = re.sub(r'[<>:"|?*]+', "-", name)
    return name.strip(" .") or "media"


def filename_from_url(url: str) -> str | None:
    path = urllib.parse.urlsplit(url).path
    name = Path(urllib.parse.unquote(path)).name
    return sanitize_filename(name) if name else None


def filename_from_content_disposition(headers: Message) -> str | None:
    value = headers.get("Content-Disposition")
    if not value:
        return None
    match = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', value, re.I)
    if not match:
        return None
    return sanitize_filename(urllib.parse.unquote(match.group(1)))


def extension_for_content_type(content_type: str) -> str:
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type == "audio/mp4":
        return ".m4a"
    if media_type == "application/vnd.apple.mpegurl":
        return ".m3u8"
    return mimetypes.guess_extension(media_type) or ""


def ensure_extension(filename: str, content_type: str) -> str:
    if Path(filename).suffix:
        return filename
    extension = extension_for_content_type(content_type)
    return f"{filename}{extension}" if extension else filename


def target_path(
    output_dir: Path, filename: str, overwrite: bool, create_dir: bool = True
) -> Path:
    if create_dir:
        output_dir.mkdir(parents=True, exist_ok=True)
    base = output_dir / sanitize_filename(filename)
    if overwrite or not base.exists():
        return base
    stem = base.stem
    suffix = base.suffix
    for index in range(2, 1000):
        candidate = output_dir / f"{stem}-{index}{suffix}"
        if not candidate.exists():
            return candidate
    raise RuntimeError(f"too many existing files named like {base.name}")


def parse_header(raw: str) -> tuple[str, str]:
    if ":" not in raw:
        raise argparse.ArgumentTypeError("headers must use 'Name: value' format")
    name, value = raw.split(":", 1)
    name = name.strip()
    if not name:
        raise argparse.ArgumentTypeError("header name cannot be empty")
    return name, value.strip()


def read_url(args: argparse.Namespace) -> str:
    url = args.url_opt or args.url
    if url:
        return url.strip()
    if not sys.stdin.isatty():
        return sys.stdin.read().strip()
    raise SystemExit("provide a media URL as an argument, --url, or stdin")


def build_request(url: str, args: argparse.Namespace) -> urllib.request.Request:
    headers = {
        "User-Agent": args.user_agent,
        "Accept": "audio/*,video/*,*/*;q=0.8",
    }
    if args.referer:
        headers["Referer"] = args.referer
    for name, value in args.header:
        headers[name] = value
    return urllib.request.Request(url, headers=headers)


def download(url: str, args: argparse.Namespace) -> Path:
    request = build_request(url, args)
    print(f"URL: {redact_url(url)}")
    with urllib.request.urlopen(request, timeout=args.timeout) as response:
        content_type = response.headers.get("Content-Type", "")
        disposition_name = filename_from_content_disposition(response.headers)
        url_name = filename_from_url(url)
        filename = args.filename or disposition_name or url_name or "media"
        filename = ensure_extension(filename, content_type)
        path = target_path(Path(args.output_dir).expanduser(), filename, args.overwrite)
        print(f"Content-Type: {content_type or 'unknown'}")
        print(f"Saving: {path}")
        mode = "wb" if args.overwrite else "xb"
        total = 0
        with path.open(mode) as handle:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
                total += len(chunk)
        if total == 0:
            raise RuntimeError(f"downloaded zero bytes to {path}")
        print(f"Bytes: {total}")
        return path


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download a direct media URL captured from browser network tools."
    )
    parser.add_argument("url", nargs="?", help="Direct media URL")
    parser.add_argument("--url", dest="url_opt", help="Direct media URL")
    parser.add_argument("--output-dir", default=".", help="Directory for the file")
    parser.add_argument("--filename", help="Output filename")
    parser.add_argument("--referer", help="Referer header to send")
    parser.add_argument(
        "--user-agent",
        default=(
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"
        ),
        help="User-Agent header to send",
    )
    parser.add_argument(
        "--header",
        action="append",
        default=[],
        type=parse_header,
        help="Extra request header, e.g. 'Cookie: ...'. Avoid exposing secrets.",
    )
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show the redacted URL and inferred output path without downloading",
    )
    args = parser.parse_args()

    url = read_url(args)
    if not urllib.parse.urlsplit(url).scheme.startswith("http"):
        raise SystemExit("media URL must start with http or https")

    if args.dry_run:
        filename = args.filename or filename_from_url(url) or "media"
        path = target_path(
            Path(args.output_dir).expanduser(),
            filename,
            args.overwrite,
            create_dir=False,
        )
        print(f"URL: {redact_url(url)}")
        print(f"Would save: {path}")
        return 0

    try:
        download(url, args)
        return 0
    except urllib.error.HTTPError as exc:
        print(f"HTTP error: {exc.code} {exc.reason}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"URL error: {exc.reason}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
