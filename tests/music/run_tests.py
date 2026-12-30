#!/usr/bin/env python3
"""Dev-only self-checks for music cleanup (run: python3 tests/music/run_tests.py)."""
import hashlib
import os
import sys
import time
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "music" / "cleanup"))
import cleanup  # noqa: E402  # pyright: ignore[reportMissingImports] - script dir added above

FAILS = []


def check(name, cond):
    if cond:
        print(f"  ok {name}")
    else:
        FAILS.append(name)
        print(f"  FAIL {name}")


def _one_favorite(endpoint, params):
    if endpoint == "getStarred2":
        return {"starred2": {"song": [{"id": "f1"}]}}
    if endpoint == "getPlaylists":
        return {"playlists": {"playlist": []}}
    raise AssertionError(endpoint)


def _one_path():
    return {"f1": "streamed/deezer/fav.mp3"}


def _empty_favorites(endpoint, params):
    if endpoint == "getStarred2":
        return {"starred2": {"song": []}}
    if endpoint == "getPlaylists":
        return {"playlists": {"playlist": []}}
    raise AssertionError(endpoint)


def test_auth_params_shape():
    salt = "123"
    def _md5(pw_salt: bytes) -> str:
        return hashlib.new("md5", pw_salt, usedforsecurity=False).hexdigest()  # noqa: S324
    token = _md5(("pw" + salt).encode())
    check("auth token 32 hex", len(token) == 32)
    q = {"u": "u", "t": token, "s": salt, "v": "1.16.1", "c": "x", "f": "json"}
    check("auth urlencode has t=", "t=" in urllib.parse.urlencode(q))


class FakeSubsonic:
    @staticmethod
    def call(endpoint, params):
        if endpoint == "getStarred2":
            return {"starred2": {"song": [{"id": "100"}]}}
        if endpoint == "getPlaylists":
            return {"playlists": {"playlist": [{"id": "pl1"}]}}
        if endpoint == "getPlaylist":
            return {"playlist": {"entry": [{"id": "200"}, {"id": "100"}]}}
        raise AssertionError(endpoint)


def test_keep_set():
    old = cleanup.subsonic_call
    cleanup.subsonic_call = FakeSubsonic.call
    try:
        check("keep_set favorites+playlists", cleanup.keep_set() == {"100", "200"})
    finally:
        cleanup.subsonic_call = old


class FakePaged:
    pages = [
        [{"id": "a", "path": "imported/x.mp3"}, {"id": "b", "path": "streamed/deezer/y.mp3"}],
        [],
    ]
    idx = 0

    @staticmethod
    def call(endpoint, params):
        assert endpoint == "search3"
        p = FakePaged.pages[FakePaged.idx]
        FakePaged.idx += 1
        return {"searchResult3": {"song": p}}


def test_id_map_paginates():
    old = cleanup.subsonic_call
    cleanup.subsonic_call = FakePaged.call
    FakePaged.idx = 0
    try:
        check("id map paginated", cleanup.id_to_path_map() == {"a": "imported/x.mp3", "b": "streamed/deezer/y.mp3"})
    finally:
        cleanup.subsonic_call = old


def test_reap_dry_keeps_fav_playlist_fresh():
    root = Path(os.environ.get("CLEANUP_TESTDIR", str(Path(__file__).resolve().parent.parent / ".tmp"))) / f"music-reap-{os.getpid()}"
    streamed = root / "streamed" / "deezer"
    streamed.mkdir(parents=True, exist_ok=True)
    fresh = streamed / "fresh.mp3"
    fav = streamed / "fav.mp3"
    dead = streamed / "old-unkept.mp3"
    for f in (fresh, fav, dead):
        f.write_bytes(b"x")
    old_stat = time.time() - 10 * 3600
    os.utime(fav, (old_stat, old_stat))
    os.utime(dead, (old_stat, old_stat))

    old_root = cleanup.STREAMED_ROOT
    old_call = cleanup.subsonic_call
    old_idmap = cleanup.id_to_path_map
    try:
        cleanup.STREAMED_ROOT = root / "streamed"
        cleanup.subsonic_call = _one_favorite
        cleanup.id_to_path_map = _one_path
        deleted = cleanup.reap(dry_run=True)
        check("dry run 1 candidate", deleted == 1)
        check("dry run nothing removed", all(f.exists() for f in (fresh, fav, dead)))
    finally:
        cleanup.STREAMED_ROOT = old_root
        cleanup.subsonic_call = old_call
        cleanup.id_to_path_map = old_idmap
        import shutil

        shutil.rmtree(root)


def test_reap_deletes_unkept_old():
    root = Path(os.environ.get("CLEANUP_TESTDIR", str(Path(__file__).resolve().parent.parent / ".tmp"))) / f"music-reap2-{os.getpid()}"
    streamed = root / "streamed" / "yt"
    streamed.mkdir(parents=True, exist_ok=True)
    dead = streamed / "gone.mp3"
    dead.write_bytes(b"x")
    old_stat = time.time() - 10 * 3600
    os.utime(dead, (old_stat, old_stat))

    old_root = cleanup.STREAMED_ROOT
    old_call = cleanup.subsonic_call
    old_idmap = cleanup.id_to_path_map
    old_scan = cleanup.trigger_start_scan
    try:
        cleanup.STREAMED_ROOT = root / "streamed"
        cleanup.subsonic_call = _empty_favorites
        cleanup.id_to_path_map = lambda: {}  # noqa: PIE807 - 1-line stub reads clearest here
        cleanup.trigger_start_scan = lambda: None
        deleted = cleanup.reap(dry_run=False)
        check("real delete 1", deleted == 1)
        check("unkept old removed", not dead.exists())
    finally:
        cleanup.STREAMED_ROOT = old_root
        cleanup.subsonic_call = old_call
        cleanup.id_to_path_map = old_idmap
        cleanup.trigger_start_scan = old_scan
        import shutil

        shutil.rmtree(root)


class FakeEmpty:
    @staticmethod
    def call(endpoint, params):
        if endpoint == "getStarred2":
            return {"starred2": {"song": []}}
        if endpoint == "getPlaylists":
            return {"playlists": {"playlist": []}}
        raise AssertionError(endpoint)


def test_reap_reaps_nested_yt_files():
    # direct/ skip removed (yt = dz): legacy direct/<Artist>/<Album>/ files are reaped like any yt file
    root = Path(os.environ.get("CLEANUP_TESTDIR", str(Path(__file__).resolve().parent.parent / ".tmp"))) / f"music-reap3-{os.getpid()}"
    album_dir = root / "streamed" / "yt" / "direct" / "Mikito-P" / "Roki"
    album_dir.mkdir(parents=True, exist_ok=True)
    dead = album_dir / "01 - Roki.m4a"
    dead.write_bytes(b"x")
    old_stat = time.time() - 10 * 3600
    os.utime(dead, (old_stat, old_stat))

    old_root = cleanup.STREAMED_ROOT
    old_call = cleanup.subsonic_call
    old_idmap = cleanup.id_to_path_map
    old_scan = cleanup.trigger_start_scan
    try:
        cleanup.STREAMED_ROOT = root / "streamed"
        cleanup.subsonic_call = FakeEmpty.call
        cleanup.id_to_path_map = dict
        cleanup.trigger_start_scan = lambda: None
        deleted = cleanup.reap(dry_run=False)
        check("nested yt file reaped", deleted == 1 and not dead.exists())
    finally:
        cleanup.STREAMED_ROOT = old_root
        cleanup.subsonic_call = old_call
        cleanup.id_to_path_map = old_idmap
        cleanup.trigger_start_scan = old_scan
        import shutil

        shutil.rmtree(root)


def test_reap_triggers_scan_after_delete():
    # startScan fires exactly once after a real deleting pass; never when nothing deleted
    root = Path(os.environ.get("CLEANUP_TESTDIR", str(Path(__file__).resolve().parent.parent / ".tmp"))) / f"music-reap4-{os.getpid()}"
    (root / "streamed" / "yt").mkdir(parents=True, exist_ok=True)
    dead = root / "streamed" / "yt" / "gone.mp3"
    dead.write_bytes(b"x")
    old_stat = time.time() - 10 * 3600
    os.utime(dead, (old_stat, old_stat))

    scans = []

    def fake_scan():
        scans.append("startScan")

    old_root = cleanup.STREAMED_ROOT
    old_call = cleanup.subsonic_call
    old_idmap = cleanup.id_to_path_map
    old_scan = cleanup.trigger_start_scan
    try:
        cleanup.STREAMED_ROOT = root / "streamed"
        cleanup.subsonic_call = _empty_favorites
        cleanup.id_to_path_map = lambda: {}  # noqa: PIE807 - 1-line stub reads clearest here
        cleanup.trigger_start_scan = fake_scan
        deleted = cleanup.reap(dry_run=False)
        check("scan fired after delete", deleted == 1 and len(scans) == 1)
    finally:
        cleanup.STREAMED_ROOT = old_root
        cleanup.subsonic_call = old_call
        cleanup.id_to_path_map = old_idmap
        cleanup.trigger_start_scan = old_scan
        import shutil

        shutil.rmtree(root)

    # dry-run / no-delete pass: zero scans
    root2 = Path(os.environ.get("CLEANUP_TESTDIR", str(Path(__file__).resolve().parent.parent / ".tmp"))) / f"music-reap5-{os.getpid()}"
    (root2 / "streamed" / "dz").mkdir(parents=True, exist_ok=True)
    old_root = cleanup.STREAMED_ROOT
    old_call = cleanup.subsonic_call
    old_idmap = cleanup.id_to_path_map
    old_scan = cleanup.trigger_start_scan
    try:
        cleanup.STREAMED_ROOT = root2 / "streamed"
        cleanup.subsonic_call = _empty_favorites
        cleanup.id_to_path_map = lambda: {}  # noqa: PIE807 - 1-line stub reads clearest here
        cleanup.trigger_start_scan = fake_scan
        cleanup.reap(dry_run=True)
        (root2 / "streamed" / "dz" / "a").mkdir(parents=True, exist_ok=True)
        (root2 / "streamed" / "dz" / "a" / "fresh.mp3").touch()  # fresh mtime: not old enough to delete
        cleanup.reap(dry_run=False)  # real pass, file exists, nothing old enough to delete
        check("no scan when nothing deleted", len(scans) == 1)  # still only the part-1 delete scan
    finally:
        cleanup.STREAMED_ROOT = old_root
        cleanup.subsonic_call = old_call
        cleanup.id_to_path_map = old_idmap
        cleanup.trigger_start_scan = old_scan
        shutil.rmtree(root2)


if __name__ == "__main__":
    print("music cleanup self-checks:")
    test_auth_params_shape()
    test_keep_set()
    test_id_map_paginates()
    test_reap_dry_keeps_fav_playlist_fresh()
    test_reap_deletes_unkept_old()
    test_reap_reaps_nested_yt_files()
    test_reap_triggers_scan_after_delete()
    if FAILS:
        print(f"FAILED: {FAILS}")
        sys.exit(1)
    print("all green")
