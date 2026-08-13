"""Typed records shared by builders, retrieval, indexes, and diagnostics."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Confidence = Literal[
    "verified", "strongly_supported", "secondary", "version_dependent",
    "documented", "inferred", "uncertain", "conflicting",
]
Severity = Literal["ERROR", "WARNING", "INFO", "UNCERTAIN"]


@dataclass(frozen=True)
class SourceRef:
    path: str
    title: str
    url: str | None = None
    heading: str | None = None
    line: int | None = None
    retrieved: str | None = None
    eu4_version: str | None = None
    checksum: str | None = None
    source_id: str | None = None
    source_class: str | None = None
    revision: str | None = None
    license: str | None = None
    evidence_kind: str | None = None
    authority: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}


@dataclass(frozen=True)
class Entity:
    name: str
    kind: str
    description: str
    category: str
    valid_scopes: tuple[str, ...] = ()
    parameters: str | None = None
    examples: tuple[str, ...] = ()
    aliases: tuple[str, ...] = ()
    related: tuple[str, ...] = ()
    introduced_version: str | None = None
    deprecated_version: str | None = None
    confidence: Confidence = "documented"
    sources: tuple[SourceRef, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def entity_id(self) -> str:
        return f"{self.kind}:{self.name}"

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["id"] = self.entity_id
        result["valid_scopes"] = list(self.valid_scopes)
        result["examples"] = list(self.examples)
        result["aliases"] = list(self.aliases)
        result["related"] = list(self.related)
        result["sources"] = [source.to_dict() for source in self.sources]
        return result

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Entity":
        fields = dict(value)
        fields.pop("id", None)
        fields["valid_scopes"] = tuple(fields.get("valid_scopes", ()))
        fields["examples"] = tuple(fields.get("examples", ()))
        fields["aliases"] = tuple(fields.get("aliases", ()))
        fields["related"] = tuple(fields.get("related", ()))
        fields["sources"] = tuple(SourceRef(**item) for item in fields.get("sources", ()))
        return cls(**fields)


@dataclass(frozen=True)
class SearchResult:
    entity: Entity
    score: float
    matched_fields: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "score": round(self.score, 6),
            "matched_fields": list(self.matched_fields),
            "entity": self.entity.to_dict(),
        }


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str
    file: str
    line: int
    end_line: int | None = None
    parent: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Symbol":
        return cls(**value)


@dataclass(frozen=True)
class Diagnostic:
    severity: Severity
    code: str
    message: str
    file: str | None = None
    line: int | None = None
    scope_path: tuple[str, ...] = ()
    source: SourceRef | None = None
    suggestion: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["scope_path"] = list(self.scope_path)
        if self.source:
            result["source"] = self.source.to_dict()
        return {key: value for key, value in result.items() if value not in (None, (), [])}
