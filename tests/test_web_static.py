from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / 'src' / 'soundsave' / 'web' / 'static'


def test_manifest_is_valid_and_has_icons() -> None:
    manifest = json.loads((STATIC / 'manifest.webmanifest').read_text(encoding='utf-8'))

    assert manifest['display'] == 'standalone'
    assert manifest['start_url'] == '/'
    assert manifest['theme_color']
    assert {icon['sizes'] for icon in manifest['icons']} >= {'192x192', '512x512'}


def test_committed_icons_exist() -> None:
    for name in (
        'icon-192.png',
        'icon-512.png',
        'maskable-512.png',
        'apple-touch-icon-180.png',
    ):
        path = STATIC / 'icons' / name
        assert path.is_file()
        assert path.stat().st_size > 1000


def test_icons_use_the_purple_and_yellow_palette() -> None:
    manifest = json.loads((STATIC / 'manifest.webmanifest').read_text(encoding='utf-8'))
    favicon = (STATIC / 'favicon.svg').read_text(encoding='utf-8')
    index = (STATIC / 'index.html').read_text(encoding='utf-8')

    assert manifest['background_color'] == '#2e1065'
    assert manifest['theme_color'] == '#2e1065'
    assert all('?v=' not in icon['src'] for icon in manifest['icons'])
    assert '#facc15' in favicon
    assert '#2e1065' in favicon
    assert 'href="/favicon.svg"' in index
    assert '/static/icons/apple-touch-icon-180.png' in index
    assert 'href="/manifest.webmanifest"' in index
    assert 'icon-bass-clef' in index
    assert 'brand-clef' in index
    assert 'build-badge' in index
    assert 'settings-version' in index
    assert 'settings-commit' in index


def test_index_has_theme_boot_script_and_pwa_links() -> None:
    index = (STATIC / 'index.html').read_text(encoding='utf-8')

    assert 'soundsave:theme' in index
    assert 'prefers-color-scheme' in index
    assert '/manifest.webmanifest' in index
    assert '/static/app.js' in index


def test_player_has_full_width_seek_shuffle_and_tooltips() -> None:
    index = (STATIC / 'index.html').read_text(encoding='utf-8')
    style = (STATIC / 'style.css').read_text(encoding='utf-8')
    app = (STATIC / 'app.js').read_text(encoding='utf-8')

    assert 'aria-orientation' not in index
    assert 'seek-played' not in index
    assert 'seek-played' not in style
    assert 'shuffle-btn' in index
    assert 'icon-shuffle' in index
    assert 'function toggleShuffle' in app
    assert 'function buildQueue' in app
    assert 'setupTooltips' in app
    assert 'data-tooltip' in app
    assert 'function setupTooltips' in app
    assert 'box-shadow: 0 0 0 2px var(--panel)' not in style
    assert '-webkit-line-clamp: 2' in style
    assert '.tooltip' in style
    assert 'event.clientX' in app
    assert "status.status === 'cached'" in app
    assert "style.width = '100%'" in app
    assert 'grid-template-areas:\n    "track controls extra"\n    "seek seek seek"' in style


def test_theme_button_does_not_skip_the_first_click() -> None:
    app = (STATIC / 'app.js').read_text(encoding='utf-8')

    assert "if (current === 'system')" in app
    assert "resolvedTheme('system') === 'dark' ? 'light' : 'dark'" in app


def test_track_grid_keeps_ten_tracks_at_every_width() -> None:
    style = (STATIC / 'style.css').read_text(encoding='utf-8')
    templates = re.findall(r'\.list-head, \.track-row \{\s*grid-template-columns:\s*([^;]+);', style)
    # Base plus the 1100px and 900px breakpoints; a dropped track shifts every
    # cell after a hidden column one to the left.
    assert len(templates) == 3
    for template in templates:
        tracks = template.replace('minmax(0, 1fr)', 'X').split()
        assert len(tracks) == 10, template


def test_track_grid_reserves_the_same_scrollbar_gutter_in_head_and_rows() -> None:
    style = (STATIC / 'style.css').read_text(encoding='utf-8')
    head = re.search(r'\.list-head \{[^}]+\}', style).group(0)
    scroll = re.search(r'\.list-scroll \{[^}]+\}', style).group(0)
    # The rows scroll and the head does not, so a classic scrollbar narrows only
    # the rows unless both reserve the same gutter.
    for block in (head, scroll):
        assert 'scrollbar-gutter: stable' in block
        assert 'scrollbar-width: thin' in block


def test_track_list_header_has_release_year() -> None:
    index = (STATIC / 'index.html').read_text(encoding='utf-8')
    app = (STATIC / 'app.js').read_text(encoding='utf-8')

    assert 'year-col' in index
    assert 'row-cell year' in app
    assert 'track.year' in app


def test_service_worker_caches_shell_and_audio() -> None:
    worker = (STATIC / 'sw.js').read_text(encoding='utf-8')
    player = (STATIC / 'player.js').read_text(encoding='utf-8')
    cache = (STATIC / 'cache.js').read_text(encoding='utf-8')

    assert 'soundsave-shell-v25' in worker
    assert 'soundsave-audio-v1' in worker
    assert "download') === '1'" in worker
    assert "stream') === '1'" in worker
    assert 'parseRange' in worker
    assert "preload = 'auto'" in player
    assert 'document.body.appendChild(this.audio)' in player
    assert "position: 'fixed'" in player
    assert "opacity: '0'" in player
    assert "display = 'none'" not in player
    assert 'this.audio.controls = true' in player
    assert "diag('session:pause')" in player
    assert '/static/diag.js?v=' in (STATIC / 'sw.js').read_text(encoding='utf-8')
    assert 'diag-send' in (STATIC / 'index.html').read_text(encoding='utf-8')
    assert 'cover-preview' in (STATIC / 'index.html').read_text(encoding='utf-8')
    app = (STATIC / 'app.js').read_text(encoding='utf-8')
    assert 'function openPreview' in app
    assert 'renderPreview(track)' in app
    assert 'activateTrack(track)' in app
    assert 'URL.createObjectURL(blob)' in player
    assert '_prefetchNext' in player
    assert 'loadBlob: loadTrackBlob' in (STATIC / 'app.js').read_text(encoding='utf-8')
    assert 'cancelActive' in cache
    assert "visibilityState !== 'visible'" in cache


def test_update_serves_the_shell_from_the_network_and_reloads_the_page() -> None:
    worker = (STATIC / 'sw.js').read_text(encoding='utf-8')
    app = (STATIC / 'app.js').read_text(encoding='utf-8')

    # A reload after a deploy must not be answered from the cached shell.
    assert 'function networkFirstShell' in worker
    assert "event.respondWith(networkFirstShell(new Request('/')))" in worker
    assert 'event.respondWith(networkFirstShell(request))' in worker
    assert 'function cacheFirst' not in worker
    assert 'updateViaCache' in app
    assert "addEventListener('controllerchange'" in app


def test_version_comes_from_pyproject() -> None:
    init = (REPO / 'src' / 'soundsave' / '__init__.py').read_text(encoding='utf-8')
    pyproject = (REPO / 'pyproject.toml').read_text(encoding='utf-8')

    assert 'pyproject.toml' in init
    assert '__version__' in init
    assert '3.2.1' not in (STATIC / 'app.js').read_text(encoding='utf-8')
    assert 'version =' in pyproject


def test_expired_access_session_opens_the_login_page() -> None:
    app = (STATIC / 'app.js').read_text(encoding='utf-8')
    cache = (STATIC / 'cache.js').read_text(encoding='utf-8')
    worker = (STATIC / 'sw.js').read_text(encoding='utf-8')

    # Access answers 401 only to AJAX requests; the page then opens `/login`,
    # which the service worker leaves to the network.
    assert app.count("'X-Requested-With': 'XMLHttpRequest'") == 2
    assert "'X-Requested-With': 'XMLHttpRequest'" in cache
    assert "location.assign('/login')" in app
    assert "location.assign('/login')" in cache
    assert "url.pathname === '/login'" in worker


def test_user_pause_wins_over_resume_when_the_page_becomes_visible() -> None:
    app = (STATIC / 'app.js').read_text(encoding='utf-8')
    player = (STATIC / 'player.js').read_text(encoding='utf-8')

    assert "this.intent = 'paused'" in player
    assert "this.intent = 'playing'" in player
    assert 'this.pause({ explicit: true })' in player
    assert 'onUserPause' in player
    assert 'onUserPause,' in app
    assert 'function onUserPause' in app
    assert "player.playing && player.intent === 'playing'" in app
    assert "player.intent === 'playing' && player.audio.paused && !document.hidden" in app
    assert 'state.resumeTimer = setTimeout' in app
    assert 'clearTimeout(state.resumeTimer)' in app


def test_docker_files_mount_music_and_data() -> None:
    compose = (REPO / 'docker-compose.yml').read_text(encoding='utf-8')
    dockerfile = (REPO / 'Dockerfile').read_text(encoding='utf-8')

    assert '${MUSIC_DIR:?set MUSIC_DIR in .env to the host music folder}:/music' in compose
    assert '${DATA_DIR:-./data}:/app/data' in compose
    assert 'MUSIC_DIR: /music' in compose
    assert 'MUSIC_HOST_DIR' not in compose
    assert 'DATA_HOST_DIR' not in compose
    assert 'MAIN_PLAYLIST' in compose
    assert 'soundsave", "serve' in dockerfile
    assert 'EXPOSE 8765' in dockerfile
    assert 'ffmpeg' not in dockerfile
    for name in ('SOUNDSAVE_COMMIT', 'SOUNDSAVE_COMMIT_DATE', 'SOUNDSAVE_VERSION', 'SOUNDSAVE_CREATED'):
        assert f'ARG {name}=' in dockerfile
        assert f'{name}: "${{{name}:-}}"' in compose
    for label in (
        'org.opencontainers.image.source',
        'org.opencontainers.image.revision',
        'org.opencontainers.image.version',
        'org.opencontainers.image.created',
    ):
        assert label in dockerfile
