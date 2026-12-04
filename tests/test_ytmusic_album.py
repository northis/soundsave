from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from tools.ytmusic_album import _album_dir, _audio_file, _cookie_options, _date, _tag_data


def _args(*, cookies: str | None = None, browser: str | None = None) -> argparse.Namespace:
    return argparse.Namespace(cookies=cookies, cookies_from_browser=browser)


def test_cookie_options_are_empty_without_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv('YTDLP_COOKIES', raising=False)
    monkeypatch.delenv('YTDLP_COOKIES_FROM_BROWSER', raising=False)
    assert _cookie_options(_args()) == []


def test_cookie_options_prefer_the_file_over_the_browser(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    cookies = tmp_path / 'cookies.txt'
    cookies.write_text('# Netscape HTTP Cookie File\n', encoding='utf-8')
    monkeypatch.setenv('YTDLP_COOKIES_FROM_BROWSER', 'edge')
    assert _cookie_options(_args(cookies=str(cookies), browser='chrome')) == [
        '--cookies',
        str(cookies),
    ]


def test_cookie_options_read_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('YTDLP_COOKIES', '')
    monkeypatch.setenv('YTDLP_COOKIES_FROM_BROWSER', 'firefox')
    assert _cookie_options(_args()) == ['--cookies-from-browser', 'firefox']


def test_cookie_options_reject_a_missing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv('YTDLP_COOKIES', raising=False)
    with pytest.raises(SystemExit, match='cookies file not found'):
        _cookie_options(_args(cookies=str(tmp_path / 'absent.txt')))


def test_audio_file_ignores_sidecars(tmp_path: Path) -> None:
    (tmp_path / '001. Song.m4a').write_bytes(b'')
    (tmp_path / '001. Song.info.json').write_text('{}', encoding='utf-8')
    (tmp_path / '001. Song.webp').write_bytes(b'')
    found = _audio_file(tmp_path, '001. Song')
    assert found is not None
    assert found.name == '001. Song.m4a'


def test_audio_file_accepts_an_untaggable_container(tmp_path: Path) -> None:
    (tmp_path / '001. Song.webm').write_bytes(b'')
    found = _audio_file(tmp_path, '001. Song')
    assert found is not None
    assert found.suffix == '.webm'


def test_audio_file_returns_none_without_audio(tmp_path: Path) -> None:
    (tmp_path / '001. Song.info.json').write_text('{}', encoding='utf-8')
    assert _audio_file(tmp_path, '001. Song') is None


def test_date_expands_compact_release_date() -> None:
    assert _date('20231117') == '2023-11-17'
    assert _date('2023') == '2023'
    assert _date(None) is None


def test_tag_data_uses_music_metadata() -> None:
    data = _tag_data(
        {
            'title': 'Get Lucky',
            'artists': ['Daft Punk', 'Pharrell Williams'],
            'album': 'Random Access Memories',
            'channel': 'Daft Punk',
            'release_date': '20130517',
            'webpage_url': 'https://music.youtube.com/watch?v=5NV6Rdv1a3I',
        },
        track_number=8,
    )
    assert data.title == 'Get Lucky'
    assert data.artists == ['Daft Punk', 'Pharrell Williams']
    assert data.album == 'Random Access Memories'
    assert data.album_artist == 'Daft Punk'
    assert data.date == '2013-05-17'
    assert data.track_number == '8'
    assert data.url == 'https://music.youtube.com/watch?v=5NV6Rdv1a3I'


def test_tag_data_falls_back_to_uploader() -> None:
    data = _tag_data({'title': 'Live set', 'uploader': 'Someone'}, track_number=1)
    assert data.artists == ['Someone']


def test_album_dir_uses_album_artist_and_falls_back_to_playlist() -> None:
    assert _album_dir({'album': 'Random Access Memories', 'channel': 'Daft Punk'}) == (
        'Daft Punk - Random Access Memories'
    )
    assert _album_dir({'playlist_title': 'Mix'}) == 'Mix'
