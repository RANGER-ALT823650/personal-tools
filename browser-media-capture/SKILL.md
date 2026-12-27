---
name: browser-media-capture
description: Capture and save playable audio or video from browser pages, then optionally import local audio files into macOS Music/Apple Music favorites with correct metadata. Use when the user asks to download, save, extract, or inspect currently playing media from a web page, or asks to take a song name from NetEase Cloud Music or another browser-playable source and add the resulting local audio file to Music.app's library and "喜爱歌曲" / Favorites. Prefer browser/CDP/network automation and Music AppleScript over manual DevTools or Music UI replay.
---

# Browser Media Capture

## Overview

Use this skill to turn "I can play this in my browser" into a verified local media file, then into a Music.app library track with correct metadata and `favorited=true` when requested. Infer that the user's real intent is usually to preserve or inspect the playable media and make it searchable/favorited locally, not to reproduce every DevTools or Music UI click.

Only help with media the user is allowed to access. Do not bypass DRM, paywalls, account restrictions, or site security. Treat captured media URLs as sensitive because they often contain short-lived tokens, cookies, or CSRF parameters.

## Capture Workflow

1. Identify the target page, browser, and desired output.
   - If the user gives a direct media URL, skip to "Save the media URL".
   - If the user references the current browser tab, preserve the existing login/session context when possible.
   - Ask only for missing essentials such as the target tab or output folder.

2. **MANDATORY Authenticated Browser Session Capture (Mandatory Rule)**:
   - For NetEase Cloud Music and platforms with VIP/trial limitations: **NEVER** rely on unauthenticated public REST API calls (`/api/song/enhance/player/url`), as they return truncated 30-second trial snippets for VIP songs.
   - **MUST** attach to the user's active, logged-in browser session (via CDP, Playwright, browser automation, or Network listener) on the target NetEase page (`https://music.163.com/song?id=...` or `# /song?id=...`).
   - Listen for and capture the authentic network media stream requests (`music.126.net` audio stream) generated when the song is played within the user's logged-in browser context.
   - If direct browser CDP stream listening is unavailable, extract the user's authenticated session Cookie (`MUSIC_U`) from the logged-in browser and attach it (`--header "Cookie: MUSIC_U=...; os=pc;"`) to obtain the full VIP audio stream.
   - Filter for responses whose URL path or content type indicates media: `audio/*`, `video/*`, `.m4a`, `.mp3`, `.aac`, `.flac`, `.mp4`, `.webm`, `.m3u8`.
   - For NetEase Cloud Music, likely media hosts include `music.126.net`; ignore cover images, JavaScript, XHR metadata, favicon, and analytics unless the response body is the actual playable media.
   - Also capture metadata assets when the final target is Music.app: album art image URLs, song detail JSON, and lyric JSON/text responses.

3. Capture NetEase metadata assets when available.
   - Prefer response bodies already visible to the browser session instead of reimplementing NetEase encrypted request signing.
   - Song detail responses commonly contain title, artist list, album name, and album image URL (`picUrl` or similar).
   - Lyric responses commonly contain plain lyric or LRC text fields (`lyric`, translated lyric, or similar). Store lyrics to a local text file; do not print full lyrics in chat.
   - Page DOM fallbacks: inspect `meta[property="og:image"]`, title text, visible artist/album fields, and image elements near the player.
   - For cover art, prefer the largest stable image URL from the song/album metadata. Download it with a normal browser referer when required.

4. Validate candidate media.
   - Prefer the most recent playable media response associated with the current playback.
   - Check content type, extension, byte size, and whether opening the URL plays audio/video.
   - **CRITICAL - Verify Full Track Duration vs Trial Snippet**:
     - Always compare the captured audio file's duration (in seconds) or size with the song metadata's expected duration (`duration` or `playTime`).
     - Detect VIP / preview trial fragments: if `freeTrialInfo` is returned or the file duration is only ~30 seconds while metadata expects ~3 minutes (e.g., NetEase unauthenticated VIP song previews), **DO NOT** claim or import the trial snippet as the full song.
     - If only a 30-second trial URL is available from unauthenticated API endpoints, notify the user, attempt capturing from their logged-in browser playback session (or DevTools / browser cache), or ask for the full track file before proceeding with Music.app import.
   - If a URL expires or returns 403/404, recapture it from the active browser session rather than reusing an old link.
   - If a specific NetEase song/version returns no playable URL, do not silently substitute a different version. Report the blocked version and ask before using another playable recording.
   - Never paste or log full tokenized URLs in final answers; redact query values such as `authSecret`, `csrf_token`, `vuutv`, `token`, `sig`, and similar.

5. Save the media URL.
   - Use `scripts/download_media_url.py` when a direct media URL is available.
   - Pass an output directory and a useful filename when the page title or track metadata is known.
   - Use a referer or user-agent header only when needed for a normal browser-accessible response.
   - If browser cookies are required, prefer recapturing an already authorized temporary URL. Do not dump or expose cookies in chat.

Example:

```bash
python3 /path/to/browser-media-capture/scripts/download_media_url.py \
  'https://media.example/path/song.m4a?authSecret=...' \
  --output-dir ~/Downloads \
  --filename 'Artist - Track.m4a' \
  --referer 'https://music.example/song?id=...'
```

6. Verify the output.
   - Confirm the local file exists, is non-empty, and has a plausible media extension.
   - If practical, run `file` or inspect duration with a local media tool.
   - Report the saved path and high-level capture method, not the sensitive media URL.

## Music Favorites Workflow

Use this when the desired final state is "this song is visible in my Music library and appears in 喜爱歌曲/Favorites".

1. Determine stable metadata before import.
   - Use the page title, song page metadata, or user's input for `title`, `artist`, and `album`.
   - Do not trust downloaded cache filenames such as `obj_...m4a`; the recorded failure showed such files import as `Unknown Artist/Unknown Album` and are hard to find.

2. Import with `scripts/import_to_music_favorites.py`.
   - This uses Music.app's AppleScript `add` command, then sets the returned library `file track` properties directly.
   - When artwork is supplied and `ffmpeg` is available, the script must embed the cover plus `title`, `artist`, `album`, and `album artist` into the audio file before Music sees it. Do not rely on adding artwork after import: Music may retain a generic-note thumbnail even when AppleScript reports one artwork object.
   - Before adding, locate any existing local `file track` by exact file `location`; update that track in place instead of importing a temporary copy.
   - Never import generic temporary filenames such as `with-artwork.*`; temporary files must use the target `Artist - Title` name and be cleaned up on failure.
   - Always pass `--title` and `--artist`; pass `--album` when known.
   - The script sets `favorited=true` by default.
   - Pass `--artwork-file` or `--artwork-url` to attach album art.
   - Pass `--lyrics-file`, `--lyrics`, or `--lyrics-url` to write lyrics into Music's lyrics field. Music's ordinary lyrics field is unsynced, so strip LRC timestamps by default; preserve timestamps only when explicitly requested.

Example:

```bash
python3 /path/to/browser-media-capture/scripts/import_to_music_favorites.py \
  --file ~/Downloads/'Afterfab - Uncover (Afterfab Remix).m4a' \
  --title 'Uncover (Afterfab Remix)' \
  --artist 'Afterfab / Zara Larsson' \
  --album 'Uncover (Afterfab Remix)' \
  --artwork-file ~/Downloads/'Afterfab - Uncover cover.jpg' \
  --lyrics-file ~/Downloads/'Afterfab - Uncover lyrics.lrc' \
  --strip-lrc-timestamps
```

3. Verify through Music's library object and the visible UI.
   - Search `library playlist 1` by title/artist and confirm the track has a local `location`.
   - Check `favorited` is `true`.
   - Check playlist `喜爱歌曲` / Favorites contains the same `database ID`.
   - Check the script output shows `lyrics_set=true` when lyrics were requested.
   - Check `artwork_set=true` or `artwork_count > 0` when artwork was requested, but do not treat that as proof that the cover is visible.
   - Open Music's Favorites or song view and visually confirm that the song row or mini-player shows the expected cover instead of the generic music-note placeholder. Use Computer Use when available.
   - Restart Music once before the visual check when the item was newly imported or cloud status is still changing.

4. If the track is not visible where expected:
   - Query Music by `database ID`, `name`, `artist`, and `location`.
   - If it appears under `Unknown Artist/Unknown Album`, set `artist`, `album artist`, `album`, and `name` on the file track; Music will move/rename the media file inside the Media folder.
   - If a mini-player or queue item was favorited but the library file track remains `favorited=false`, set `favorited` directly on the library file track instead of using the context menu.

5. Repair a cover that exists in AppleScript but is not visible in Music.
   - Treat `artwork_count > 0` plus a generic-note thumbnail as a failed import, not a UI-only success.
   - Preserve the downloaded source file outside Music's managed Media folder.
   - Use `ffmpeg` to write the correct title, artist, album, album artist, and attached JPEG/PNG cover into that source file before re-importing it.
   - Delete only the invalid matching library entry, then import the fully tagged source again. Do not import a generic temporary filename.
   - Reapply `favorited=true` and lyrics after import, because cloud processing can clear local lyrics.
   - Remove any blank-artist/blank-album duplicate created by an earlier partial import.
   - Restart Music and visually verify the real cover. Also verify exactly one title/artist match remains in `library playlist 1`.

## Repairing Existing External Imports

Use this when the user asks to scan or fix songs they previously imported from outside Apple Music.

1. Scan the whole Music library, not only local `file track` objects or the Favorites playlist.
   - Many manually imported or cloud-uploaded tracks appear as `shared track` with `cloud status` such as `uploaded` or `matched`.
   - Treat `uploaded` / `matched` tracks with missing artist, album, artwork, or lyrics as likely external-import repair candidates.
   - Do not assume Apple Music catalog search can identify these songs; the user's reason for external import may be that Apple Music does not have that version.

2. Match cautiously.
   - Prefer user-provided NetEase song/share links over fuzzy title search.
   - When using search, require exact or near-exact normalized title plus close duration before applying metadata automatically.
   - If two library tracks have swapped durations compared with NetEase metadata, swap the title/artist/album/artwork/lyrics metadata so each existing audio track has the correct identity.
   - If a track has no reliable match, report it instead of inventing metadata.

3. Write repairs directly to the existing Music track by `database ID`.
   - Set `name`, `artist`, `album artist`, `album`, `favorited`, `lyrics`, and artwork on the existing track.
   - Do not re-import audio for metadata-only repairs.
   - Verify each repaired track by reading Music back for `database ID`, title, artist, album, artwork count, lyrics presence, and cloud status.
   - On cloud `shared track` objects, Music may clear the local `lyrics` field after "Update Cloud Library"; if lyrics must remain visible locally, write lyrics after the cloud update. For durable cross-device lyrics, prefer repairing or replacing a local `file track` with embedded metadata when the source audio is available.

## DevTools Fallback

Use Computer Use or browser UI control only when network automation is unavailable or the task explicitly requires the visible DevTools workflow. Replay intent by targeting stable controls and labels, not coordinates.

1. Open DevTools for the current Edge/Chrome tab with `Option+Command+I` or the browser menu item for Developer Tools.
2. Open the Network tab (`Network` / `网络`).
3. Optionally enable preserve log, clear the log, then reload the page.
4. Click the page's play control.
5. Filter or scan for media requests. In the recorded workflow, the useful row was an `.m4a` request on a `music.126.net` host while the NetEase Cloud Music song page was playing.
6. Open the request in a new tab or copy the request URL from the context menu.
7. Save with the browser download button or with `scripts/download_media_url.py`.
8. Open the containing folder only as verification; it is not the core task.

## Music UI Fallback

Prefer `scripts/import_to_music_favorites.py`. Use the Music UI only when AppleScript is unavailable.

1. File > Import can add the file, but it may import as the raw cache filename under `Unknown Artist/Unknown Album`.
2. After a UI import, do not assume the selected/playing item is the library file track.
3. Use AppleScript to find the recently added local file track and set metadata plus `favorited=true`.

## Failure Modes

- No media request appears: start listening before playback, reload, clear filters, and try again.
- Only manifests appear (`.m3u8`, DASH): inspect the manifest and use an appropriate downloader only if the content is normally accessible and not DRM-protected.
- Downloaded file is tiny, HTML, or a 30s VIP trial snippet: the URL expired, required session context, or was an unauthenticated VIP free trial snippet. Compare file duration with metadata duration (`song.duration`), warn the user, and capture from active browser playback session instead.
- Multiple candidates appear: choose the one whose request time aligns with playback and whose size/type matches the expected song/video.
- Imported song is not visible in Music: it probably lacks metadata; find the local file track and set `name`, `artist`, `album`, and `favorited` directly.
- Lyrics were captured but look noisy: strip LRC timestamps before writing plain Music lyrics, or preserve the LRC text only if the user wants timestamp markers.
- Artwork count is nonzero but Music shows a generic note: post-import artwork assignment did not refresh Music's cached thumbnail. Embed complete metadata and artwork into the source audio, remove the invalid library item, re-import, restart Music, and verify visually.
- Extra `with-artwork` or raw filename track appears: delete the partial local file track and its copied media file, then update the script before retrying. This indicates a temporary cover-embedding file was imported instead of the intended target track.
