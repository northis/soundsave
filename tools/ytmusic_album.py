"""Download every track of a YouTube Music album into a folder.

Usage:

    python tools/ytmusic_album.py "https://music.youtube.com/browse/MPREb_..."

The album URL may also be the album's playlist
(``https://music.youtube.com/playlist?list=OLAK5uy_...``) or any YouTube
playlist. Tracks keep the source stream without re-encoding. ``--format m4a``
(default) takes AAC (256 kbps with Premium); ``--format opus`` takes the
webm/opus stream (251, ~140 kbps) and remuxes it to ``.opus``. Files are
written as ``NN. Artist - Title.ext`` into ``<out>/<Album Artist> - <Album>``
with cover art and tags; a stream with no taggable container is kept as is.

Requires a recent ``yt-dlp`` on PATH: an outdated build fails with
``403 Forbidden`` on the media request. Cookies come from ``--cookies`` (a
Netscape ``cookies.txt``), ``--cookies-from-browser``, or the ``YTDLP_COOKIES``
and ``YTDLP_COOKIES_FROM_BROWSER`` environment variables (also read from
``.env``); the file wins over the browser. On Windows browser extraction often
fails (DPAPI, locked database), so exporting ``cookies.txt`` is the reliable
route. YouTube serves the cookie (Premium) formats only when its JS challenges
are solved, so the script enables a JS runtime it finds (deno, node or bun)
plus yt-dlp's EJS solver; without one it gets only the anonymous bitrates.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from mutagen.id3 import ID3, TRCK
from mutagen.mp4 import MP4
from mutagen.oggopus import OggOpus

from soundsave.archive import TagData, sanitize_component, update_tag_data

TAGGABLE = {'.m4a', '.mp3', '.flac'}
FORMATS = {
    'm4a': 'bestaudio[ext=m4a]/bestaudio',
    'opus': 'bestaudio[ext=webm]/bestaudio',
}


def _write_opus_tags(path: Path, data: TagData, number: int, total: int) -> None:
    """Write Vorbis comments; the cover was already embedded by yt-dlp."""
    audio = OggOpus(path)
    if audio.tags is None:
        audio.add_tags()
    tags = audio.tags
    assert tags is not None
    tags['title'] = [data.title]
    tags['artist'] = list(data.artists)
    tags['tracknumber'] = [f'{number}/{total}']
    if data.album:
        tags['album'] = [data.album]
    if data.album_artist:
        tags['albumartist'] = [data.album_artist]
    if data.date:
        tags['date'] = [data.date]
    if data.url:
        tags['url'] = [data.url]
    audio.save()


def _write_track_number(path: Path, number: int, total: int) -> None:
    """Set the track number, which ``update_tag_data`` never writes: there it is the library file id."""
    if path.suffix.lower() == '.mp3':
        tags = ID3(path)
        tags.delall('TRCK')
        tags.add(TRCK(encoding=3, text=str(number)))
        tags.save(path)
        return
    audio = MP4(path)
    audio['trkn'] = [(number, total)]
    audio.save()


def _audio_file(work: Path, stem: str) -> Path | None:
    """Return the downloaded audio file for *stem*; the extension depends on the codec."""
    suffixes = TAGGABLE | {'.webm', '.opus'}
    for path in work.iterdir():
        if path.name.startswith(f'{stem}.') and path.suffix.lower() in suffixes:
            return path
    return None


def _date(value: object) -> str | None:
    """Return ``YYYYMMDD`` as an ISO date, anything else as is."""
    if not isinstance(value, str) or not value:
        return None
    if len(value) == 8 and value.isdigit():
        return f'{value[:4]}-{value[4:6]}-{value[6:]}'
    return value


def _tag_data(info: dict, track_number: int) -> TagData:
    artist = info.get('artist') or info.get('uploader') or ''
    return TagData(
        title=info.get('title') or '',
        artists=info.get('artists') or ([artist] if artist else []),
        album=info.get('album'),
        album_artist=info.get('album_artist') or info.get('channel'),
        date=_date(info.get('release_date')),
        track_number=str(track_number),
        url=info.get('webpage_url'),
    )


def _album_dir(info: dict) -> str:
    album = info.get('album')
    artist = info.get('album_artist') or info.get('channel') or info.get('artist')
    if not album:
        return sanitize_component(info.get('playlist_title') or 'YouTube Music')
    return sanitize_component(f'{artist} - {album}' if artist else album)


def _cookie_options(args: argparse.Namespace) -> list[str]:
    """Return yt-dlp cookie arguments; an explicit cookies file wins over a browser."""
    file = args.cookies or os.getenv('YTDLP_COOKIES', '').strip()
    if file:
        path = Path(file).expanduser()
        if not path.is_file():
            raise SystemExit(f'cookies file not found: {path}')
        return ['--cookies', str(path)]
    browser = args.cookies_from_browser or os.getenv('YTDLP_COOKIES_FROM_BROWSER', '').strip()
    return ['--cookies-from-browser', browser] if browser else []


def _js_options() -> list[str]:
    """yt-dlp serves cookie (Premium) formats only with a JS runtime and its solver script."""
    runtime = next((name for name in ('deno', 'node', 'bun') if shutil.which(name)), None)
    return ['--js-runtimes', runtime, '--remote-components', 'ejs:github'] if runtime else []


def _download(url: str, out_dir: Path, cookie_options: list[str], target_format: str) -> int:
    executable = shutil.which('yt-dlp')
    if executable is None:
        raise SystemExit('yt-dlp is not on PATH')
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        command = [
            executable,
            '--ignore-errors',
            '--format',
            FORMATS[target_format],
            '--embed-thumbnail',
            '--write-info-json',
            '--output',
            str(work / '%(playlist_index|0)03d. %(title)s.%(ext)s'),
            *cookie_options,
            *_js_options(),
            url,
        ]
        if target_format == 'opus':
            command += ['--extract-audio', '--audio-format', 'opus']
        subprocess.run(command, check=False)

        infos = []
        for path in sorted(work.glob('*.info.json')):
            info = json.loads(path.read_text(encoding='utf-8'))
            if info.get('_type') != 'playlist':
                infos.append((path, info))

        failed = 0
        for position, (info_path, info) in enumerate(infos, start=1):
            number = info.get('track_number') or info.get('playlist_index') or position
            audio = _audio_file(work, info_path.name[: -len('.info.json')])
            if audio is None:
                print(f'  skipped (no audio): {info.get("title")}', file=sys.stderr)
                failed += 1
                continue
            data = _tag_data(info, number)
            suffix = audio.suffix.lower()
            if suffix == '.opus':
                _write_opus_tags(audio, data, number, len(infos))
            elif suffix in TAGGABLE:
                update_tag_data(audio, data)
                _write_track_number(audio, number, len(infos))
            else:
                print(f'  no tags for {suffix}: {info.get("title")}', file=sys.stderr)
            target_dir = out_dir / _album_dir(info)
            target_dir.mkdir(parents=True, exist_ok=True)
            artist = info.get('artist') or info.get('uploader') or 'Unknown'
            name = f'{number:02d}. {sanitize_component(artist)} - {sanitize_component(info["title"])}{audio.suffix}'
            shutil.move(str(audio), str(target_dir / name))
            quality = f' ({info["abr"]:.0f} kbps)' if info.get('abr') else ''
            print(f'  [{position}/{len(infos)}] {target_dir.name}/{name}{quality}')
        return failed


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('url', help='YouTube Music album, playlist or video URL')
    parser.add_argument('--out', type=Path, default=Path(), help='target folder (default: current)')
    parser.add_argument(
        '--format',
        choices=list(FORMATS),
        default='m4a',
        help='source stream to keep: m4a (AAC) or opus (default: m4a)',
    )
    parser.add_argument('--cookies', help='Netscape cookies.txt for yt-dlp')
    parser.add_argument('--cookies-from-browser', help='let yt-dlp read cookies from this browser')
    args = parser.parse_args(argv)
    failed = _download(args.url, args.out, _cookie_options(args), args.format)
    if failed:
        print(f'{failed} track(s) failed', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
