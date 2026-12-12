from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re

DEFAULT_PROFILES_DIR = Path(__file__).resolve().parent.parent / "profiles"
DEFAULT_PROFILE_SLUG = "podcast-comedia-br"
_VALID_SLUG_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$")


@dataclass(frozen=True)
class EditorialProfile:
    slug: str
    title: str
    content: str
    path: Path

    def to_summary_dict(self) -> dict[str, str]:
        return {
            "slug": self.slug,
            "title": self.title,
        }


def _extract_title(content: str, fallback_slug: str) -> str:
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            if title:
                return title
    return fallback_slug.replace("-", " ").replace("_", " ").title()


def _validate_slug(slug: str) -> str:
    clean = slug.strip()
    if not clean or not _VALID_SLUG_RE.match(clean):
        raise ValueError(f"Invalid editorial profile slug: '{slug}'")
    return clean


def list_editorial_profiles(
    profiles_dir: Path | None = None,
) -> list[EditorialProfile]:
    root = profiles_dir or DEFAULT_PROFILES_DIR
    if not root.exists():
        return []
    profiles: list[EditorialProfile] = []
    for md_path in sorted(root.glob("*.md")):
        if not md_path.is_file():
            continue
        slug = md_path.stem
        if not _VALID_SLUG_RE.match(slug):
            continue
        content = md_path.read_text(encoding="utf-8").strip()
        profiles.append(
            EditorialProfile(
                slug=slug,
                title=_extract_title(content, slug),
                content=content,
                path=md_path,
            )
        )
    return profiles


def load_editorial_profile(
    slug: str,
    profiles_dir: Path | None = None,
) -> EditorialProfile:
    clean_slug = _validate_slug(slug)
    root = (profiles_dir or DEFAULT_PROFILES_DIR).resolve()
    md_path = (root / f"{clean_slug}.md").resolve()
    if not md_path.is_relative_to(root):
        raise ValueError(f"Invalid editorial profile slug: '{slug}'")
    if not md_path.is_file():
        raise FileNotFoundError(f"Editorial profile '{clean_slug}' not found")
    content = md_path.read_text(encoding="utf-8").strip()
    return EditorialProfile(
        slug=clean_slug,
        title=_extract_title(content, clean_slug),
        content=content,
        path=md_path,
    )
