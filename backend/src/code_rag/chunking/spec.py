"""Language specification shared with the native chunker (``shared/languages.json``)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

_PACKAGED_SPEC = Path(__file__).with_name("languages.json")
_REPOSITORY_SPEC = Path(__file__).resolve().parents[4] / "shared" / "languages.json"


@dataclass(frozen=True, slots=True)
class LanguageSpec:
    name: str
    extensions: tuple[str, ...]
    definitions: MappingProxyType[str, str]
    require_body: frozenset[str]


@dataclass(frozen=True, slots=True)
class ChunkingRules:
    max_bytes: int
    comment_types: frozenset[str]
    wrapper_types: frozenset[str]
    always_expand: frozenset[str]
    name_fields: tuple[str, ...]
    name_types: frozenset[str]


class LanguageCatalog:
    """Registry of supported languages, looked up by name or file extension."""

    def __init__(self, languages: list[LanguageSpec], rules: ChunkingRules, version: int = 1) -> None:
        self.version = version
        self._by_name = {spec.name: spec for spec in languages}
        self._by_extension = {ext: spec for spec in languages for ext in spec.extensions}
        self.rules = rules

    @classmethod
    def from_dict(cls, document: dict[str, Any]) -> LanguageCatalog:
        rules = ChunkingRules(
            max_bytes=int(document["max_bytes_default"]),
            comment_types=frozenset(document["comment_types"]),
            wrapper_types=frozenset(document["wrapper_types"]),
            always_expand=frozenset(document["always_expand"]),
            name_fields=tuple(document["name_fields"]),
            name_types=frozenset(document["name_types"]),
        )
        languages = [
            LanguageSpec(
                name=name,
                extensions=tuple(ext.lower() for ext in node["extensions"]),
                definitions=MappingProxyType(dict(node["definitions"])),
                require_body=frozenset(node.get("require_body", ())),
            )
            for name, node in document["languages"].items()
        ]
        return cls(languages, rules, int(document["version"]))

    @classmethod
    def load(cls, path: Path | None = None) -> LanguageCatalog:
        source = path or locate_spec()
        return cls.from_dict(json.loads(source.read_text(encoding="utf-8")))

    @property
    def names(self) -> list[str]:
        return sorted(self._by_name)

    def by_name(self, name: str) -> LanguageSpec | None:
        return self._by_name.get(name)

    def for_path(self, path: str | Path) -> LanguageSpec | None:
        return self._by_extension.get(Path(path).suffix.lower())


def locate_spec() -> Path:
    """The spec ships inside the wheel; in a source checkout it is read from ``shared/``."""
    for candidate in (_PACKAGED_SPEC, _REPOSITORY_SPEC):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("languages.json not found; reinstall the package or use a full checkout")


@lru_cache(maxsize=1)
def default_catalog() -> LanguageCatalog:
    return LanguageCatalog.load()
