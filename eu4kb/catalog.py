"""Extract provenance-backed structured entities from the committed corpus."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from .markdown import MarkdownDocument, code_examples, plain_text, read_document
from .models import Entity, SourceRef

SCHEMA_VERSION = 1
PARSER_VERSION = "2.0.0a1"


def _checksum(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source(doc: MarkdownDocument, heading: str | None, line: int, *, body_relative: bool = True) -> SourceRef:
    parts = doc.path.parts
    try:
        kb_index = max(index for index, part in enumerate(parts) if part == "kb")
        logical_path = Path(*parts[kb_index:]).as_posix()
    except ValueError:
        logical_path = doc.path.name
    return SourceRef(
        path=logical_path,
        title=doc.metadata.get("title", doc.path.stem),
        url=doc.metadata.get("source"),
        heading=heading,
        line=line + doc.body_line_offset if body_relative else line,
        checksum=_checksum(doc.path),
    )


def _column(headers: tuple[str, ...], *names: str) -> int | None:
    normalized = [plain_text(header).casefold() for header in headers]
    for name in names:
        try:
            return normalized.index(name.casefold())
        except ValueError:
            pass
    return None


def _scope_from_effect_heading(heading: tuple[str, ...]) -> tuple[str, ...]:
    section = next((value.casefold() for value in heading if value.casefold().endswith("scope")), "")
    if section == "dual scope":
        return ("country", "province")
    if section == "country scope":
        return ("country",)
    if section == "province scope":
        return ("province",)
    return ()


def _table_entities(doc: MarkdownDocument, kind: str) -> Iterable[Entity]:
    for table in doc.tables:
        name_index = _column(table.headers, "Name", "Modifier", *("Value",) if kind == "trigger" else ())
        description_index = _column(table.headers, "Description")
        if name_index is None or description_index is None:
            continue
        parameter_index = _column(table.headers, "Parameters")
        example_index = _column(table.headers, "Examples", "Example")
        version_index = _column(table.headers, "Version Added", "Version added")
        removed_index = _column(table.headers, "Version removed")
        scope_index = _column(table.headers, "Scope", "Scopes")
        for offset, row in enumerate(table.rows, start=2):
            name = plain_text(row[name_index])
            if not re.fullmatch(r"[A-Za-z0-9_:.<>-]+", name) or name.startswith("<"):
                continue
            section = " / ".join(table.heading[1:]) or kind
            valid_scopes: tuple[str, ...] = ()
            metadata: dict[str, object] = {}
            if kind in {"effect", "trigger"}:
                valid_scopes = _scope_from_effect_heading(table.heading) if kind == "effect" else ()
                if kind == "trigger" and scope_index is not None:
                    scope_text = plain_text(row[scope_index]).casefold()
                    if scope_text in {"anywhere", "any", "all"}:
                        valid_scopes = ("any",)
                    else:
                        valid_scopes = tuple(
                            scope for scope in ("country", "province", "unit", "tradenode")
                            if scope.replace("tradenode", "trade node") in scope_text
                        )
            elif kind == "modifier":
                h2 = next((value for value in table.heading if value.casefold().endswith("modifiers")), "")
                if h2.casefold() == "country modifiers":
                    valid_scopes = ("country",)
                elif h2.casefold() == "province modifiers":
                    valid_scopes = ("province",)
                elif h2:
                    metadata["scope_group"] = h2
            examples = code_examples(row[example_index]) if example_index is not None else ()
            introduced = plain_text(row[version_index]) if version_index is not None else None
            removed = plain_text(row[removed_index]) if removed_index is not None else None
            yield Entity(
                name=name,
                kind=kind,
                description=plain_text(row[description_index]),
                category=section,
                valid_scopes=valid_scopes,
                parameters=plain_text(row[parameter_index]) if parameter_index is not None else None,
                examples=examples,
                introduced_version=introduced or None,
                deprecated_version=removed or None,
                sources=(_source(doc, " / ".join(table.heading), table.line + offset),),
                metadata=metadata,
            )


def _scope_entities(doc: MarkdownDocument) -> Iterable[Entity]:
    for table in doc.tables:
        name_index = _column(table.headers, "Name")
        description_index = _column(table.headers, "Description")
        target_index = _column(table.headers, "Changes Scope To")
        if name_index is None or description_index is None or target_index is None:
            continue
        version_index = _column(table.headers, "Version Added")
        example_index = _column(table.headers, "Example")
        context = table.heading[-1].casefold() if table.heading else ""
        context_scopes = ("country", "province") if context == "country and province" else (context.replace("trade node", "tradenode"),)
        for offset, row in enumerate(table.rows, start=2):
            name = plain_text(row[name_index])
            if not re.fullmatch(r"[A-Za-z0-9_:.<>-]+", name) or name.startswith("<"):
                continue
            target = plain_text(row[target_index]).casefold().replace("trade node", "tradenode")
            context_type = "dual"
            h2 = table.heading[-2].casefold() if len(table.heading) > 1 else ""
            if h2.startswith("effect"):
                context_type = "effect"
            elif h2.startswith("trigger"):
                context_type = "trigger"
            elif h2.startswith("removed"):
                context_type = "removed"
            yield Entity(
                name=name,
                kind="scope",
                description=plain_text(row[description_index]),
                category=" / ".join(table.heading[1:]),
                valid_scopes=tuple(scope for scope in context_scopes if scope),
                examples=code_examples(row[example_index]) if example_index is not None else (),
                introduced_version=plain_text(row[version_index]) or None if version_index is not None else None,
                sources=(_source(doc, " / ".join(table.heading), table.line + offset),),
                metadata={"changes_scope_to": target or "unknown", "usage": context_type},
            )


def _article_entity(doc: MarkdownDocument, root: Path) -> Entity:
    title = doc.metadata.get("title", doc.path.stem)
    headings = tuple(title for level, title, _ in doc.headings if level >= 2)
    description = doc.metadata.get("description", "")
    relative = doc.path.relative_to(root).as_posix()
    aliases = (doc.path.stem.replace("-", " "),)
    return Entity(
        name=title,
        kind="article",
        description=description,
        category=doc.metadata.get("category", doc.path.parent.name),
        aliases=aliases,
        related=headings[:30],
        sources=(_source(doc, None, 1, body_relative=False),),
        metadata={"headings": list(headings), "path": relative},
    )


def _merge_entities(entities: Iterable[Entity]) -> list[Entity]:
    grouped: dict[str, list[Entity]] = defaultdict(list)
    for entity in entities:
        grouped[entity.entity_id].append(entity)
    merged: list[Entity] = []
    for entity_id in sorted(grouped):
        group = grouped[entity_id]
        base = group[0]
        scopes = tuple(sorted({scope for item in group for scope in item.valid_scopes}))
        sources = tuple(source for item in group for source in item.sources)
        examples = tuple(dict.fromkeys(example for item in group for example in item.examples))
        descriptions = [item.description for item in group if item.description]
        metadata = dict(base.metadata)
        if len(group) > 1:
            metadata["documented_entries"] = len(group)
        merged.append(Entity(
            name=base.name,
            kind=base.kind,
            description=max(descriptions, key=len, default=""),
            category=base.category,
            valid_scopes=scopes,
            parameters=base.parameters,
            examples=examples,
            aliases=base.aliases,
            related=base.related,
            introduced_version=base.introduced_version,
            deprecated_version=base.deprecated_version,
            confidence=base.confidence,
            sources=sources,
            metadata=metadata,
        ))
    return merged


def build_catalog(kb_dir: Path) -> list[Entity]:
    kb_dir = kb_dir.resolve()
    documents = {path.name: read_document(path) for path in sorted(kb_dir.rglob("*.md")) if path.name != "INDEX.md"}
    entities: list[Entity] = [_article_entity(doc, kb_dir) for doc in documents.values()]
    routing = {
        "effects.md": "effect",
        "triggers.md": "trigger",
        "modifier-list.md": "modifier",
    }
    for filename, kind in routing.items():
        if filename in documents:
            entities.extend(_table_entities(documents[filename], kind))
    if "scopes.md" in documents:
        entities.extend(_scope_entities(documents["scopes.md"]))
    return _merge_entities(entities)


def catalog_payload(entities: Iterable[Entity]) -> dict[str, object]:
    values = sorted((entity.to_dict() for entity in entities), key=lambda item: item["id"])
    return {"schema_version": SCHEMA_VERSION, "parser_version": PARSER_VERSION, "entities": values}


def write_catalog(kb_dir: Path, output: Path) -> dict[str, object]:
    payload = catalog_payload(build_catalog(kb_dir))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return payload
