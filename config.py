"""Configuration and credentials loader for BibSort v3."""

from __future__ import annotations

import configparser
import os
import sys
import threading
from pathlib import Path

IS_FROZEN = bool(getattr(sys, "frozen", False))
BASE_DIR = Path(__file__).resolve().parent
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", BASE_DIR)).resolve()


def _default_data_dir() -> Path:
    """Returns the repository dir in dev mode, or the OS user-data dir when packaged."""
    if not IS_FROZEN:
        return BASE_DIR
    if sys.platform == "win32":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return root / "BibSort"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "BibSort"
    xdg = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return xdg / "bibsort"


DATA_DIR = Path(os.environ.get("BIBSORT_DATA_DIR", str(_default_data_dir()))).expanduser().resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
CREDENTIALS_PATH = Path(
    os.environ.get("BIBSORT_CREDENTIALS_PATH", str(DATA_DIR / "credentials.txt"))
).expanduser().resolve()
DB_PATH = Path(
    os.environ.get("BIBSORT_DB_PATH", str(DATA_DIR / "bibsort.db"))
).expanduser().resolve()
STATIC_DIR = BUNDLE_DIR / "static"

HOST = os.environ.get("BIBSORT_HOST", "127.0.0.1")
PORT = int(os.environ.get("BIBSORT_PORT", "8000"))

_cred_lock = threading.Lock()


class Credentials:
    def __init__(self, path: Path = CREDENTIALS_PATH) -> None:
        self.path = path
        self._cfg = configparser.ConfigParser()
        self.reload()

    def reload(self) -> None:
        with _cred_lock:
            self._cfg = configparser.ConfigParser()
            if self.path.exists():
                self._cfg.read(self.path, encoding="utf-8")

    @property
    def mb_email(self) -> str:
        return self._cfg.get("MusicBrainz", "email", fallback="user@example.com").strip()

    @property
    def mb_user_agent(self) -> str:
        return f"BibSort/3.0 ({self.mb_email})"

    @property
    def discogs_token(self) -> str:
        return self._cfg.get("Discogs", "token", fallback="").strip()

    @property
    def spotify_client_id(self) -> str:
        return self._cfg.get("Spotify", "client_id", fallback="").strip()

    @property
    def spotify_access_token(self) -> str:
        return self._cfg.get("Spotify", "access_token", fallback="").strip()

    @property
    def spotify_refresh_token(self) -> str:
        return self._cfg.get("Spotify", "refresh_token", fallback="").strip()

    @property
    def spotify_expires_at(self) -> int:
        try:
            return int(self._cfg.get("Spotify", "expires_at", fallback="0").strip())
        except ValueError:
            return 0

    def update_spotify_tokens(
        self,
        access_token: str,
        expires_at: int,
        refresh_token: str | None = None,
    ) -> None:
        with _cred_lock:
            if not self._cfg.has_section("Spotify"):
                self._cfg.add_section("Spotify")
            self._cfg.set("Spotify", "access_token", access_token)
            self._cfg.set("Spotify", "expires_at", str(int(expires_at)))
            if refresh_token:
                self._cfg.set("Spotify", "refresh_token", refresh_token)
            self._write_locked()

    def save_user_credentials(
        self,
        spotify_client_id: str | None = None,
        discogs_token: str | None = None,
        mb_email: str | None = None,
    ) -> None:
        """Creates or updates credentials.txt cleanly while preserving existing Spotify tokens."""
        with _cred_lock:
            if not self._cfg.has_section("MusicBrainz"):
                self._cfg.add_section("MusicBrainz")
            if not self._cfg.has_section("Discogs"):
                self._cfg.add_section("Discogs")
            if not self._cfg.has_section("Spotify"):
                self._cfg.add_section("Spotify")

            if mb_email is not None and mb_email.strip():
                self._cfg.set("MusicBrainz", "email", mb_email.strip())
            if discogs_token is not None and discogs_token.strip():
                self._cfg.set("Discogs", "token", discogs_token.strip())
            if spotify_client_id is not None and spotify_client_id.strip():
                self._cfg.set("Spotify", "client_id", spotify_client_id.strip())
            self._write_locked()

    def _write_locked(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".txt.tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            self._cfg.write(f)
        os.replace(tmp_path, self.path)

    def get_public_status(self) -> dict[str, object]:
        dg = self.discogs_token
        masked_dg = f"{dg[:4]}...{dg[-4:]}" if len(dg) > 10 else ("***" if dg else "")
        sp = self.spotify_client_id
        masked_sp = f"{sp[:4]}...{sp[-4:]}" if len(sp) > 10 else ("***" if sp else "")
        return {
            "file_exists": self.path.exists(),
            "file_path": str(self.path),
            "data_dir": str(DATA_DIR),
            "is_frozen": IS_FROZEN,
            "spotify_configured": bool(sp),
            "spotify_masked": masked_sp,
            "spotify_has_tokens": bool(self.spotify_refresh_token or self.spotify_access_token),
            "discogs_configured": bool(dg),
            "discogs_masked": masked_dg,
            "mb_email": self._cfg.get("MusicBrainz", "email", fallback="").strip(),
            "mb_configured": bool(self._cfg.get("MusicBrainz", "email", fallback="").strip()),
        }
