"""Filesystem locations for the project."""

from pathlib import Path


def project_root() -> Path:
    """Return the repository root."""
    return Path(__file__).resolve().parents[3]


def data_dir() -> Path:
    """Return the directory holding downloaded and derived data."""
    return project_root() / "data"


def raw_dir() -> Path:
    """Return the directory holding unmodified source downloads."""
    return data_dir() / "raw"


def runs_dir() -> Path:
    """Return the directory holding one subdirectory per study run."""
    return project_root() / "runs"


def database_path() -> Path:
    """Return the path of the SQLite corpus database."""
    return data_dir() / "study.sqlite"


def ensure_directory(path: Path) -> Path:
    """Create ``path`` if needed and return it."""
    path.mkdir(parents=True, exist_ok=True)
    return path
