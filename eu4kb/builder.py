"""Deterministic generated-data and index builder."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from .catalog import PARSER_VERSION, SCHEMA_VERSION, build_catalog, catalog_payload
from .external import external_entities, load_json, load_source_registry
from .models import Entity
from .search import normalize


def _json_bytes(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def generated_payloads(root: Path) -> dict[Path, object]:
    root = root.resolve()
    entities = build_catalog(root / "kb") + external_entities(root)
    entity_payload = catalog_payload(entities)
    aliases: dict[str, list[str]] = defaultdict(list)
    crossrefs: dict[str, dict[str, list[str]]] = {}
    search_documents: list[dict[str, object]] = []
    source_groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for entity in entities:
        for value in (entity.name, *entity.aliases):
            aliases[normalize(value)].append(entity.entity_id)
        for source in entity.sources:
            source_groups[(source.path, source.heading or "")].append(entity.entity_id)
        search_documents.append({
            "id": entity.entity_id,
            "name": normalize(entity.name),
            "aliases": normalize(" ".join(entity.aliases)),
            "kind": normalize(entity.kind),
            "category": normalize(entity.category),
            "description": normalize(entity.description),
            "examples": normalize(" ".join(entity.examples)),
            "related": normalize(" ".join(entity.related)),
            "source": normalize(" ".join(source.title + " " + (source.heading or "") for source in entity.sources)),
        })
    for entity in entities:
        documented_in = sorted({f"article:{source.title}" for source in entity.sources if entity.kind != "article"})
        peers: set[str] = set()
        for source in entity.sources:
            peers.update(source_groups[(source.path, source.heading or "")])
        peers.discard(entity.entity_id)
        crossrefs[entity.entity_id] = {"documented_in": documented_in, "related": sorted(peers)[:12]}
    article_files = []
    for entity in entities:
        if entity.kind != "article":
            continue
        source = entity.sources[0]
        article_files.append({
            "title": entity.name,
            "category": entity.category,
            "description": entity.description,
            "file": entity.metadata.get("path"),
            "source_url": source.url,
            "checksum": source.checksum,
        })
    counts: dict[str, int] = defaultdict(int)
    for entity in entities:
        counts[entity.kind] += 1
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "parser_version": PARSER_VERSION,
        "articles": sorted(article_files, key=lambda item: str(item["file"])),
        "counts": dict(sorted(counts.items())),
    }
    payloads: dict[Path, object] = {
        Path("index/entities.json"): entity_payload,
        Path("index/aliases.json"): {"schema_version": SCHEMA_VERSION, "aliases": {key: sorted(set(value)) for key, value in sorted(aliases.items())}},
        Path("index/crossrefs.json"): {"schema_version": SCHEMA_VERSION, "relationships": crossrefs},
        Path("index/search_index.json"): {"schema_version": SCHEMA_VERSION, "documents": sorted(search_documents, key=lambda item: str(item["id"]))},
        Path("index/manifest.json"): manifest,
    }
    external = load_json(root / "external" / "cwtools-eu4-config.json", {})
    payloads.update({
        Path("data/sources.json"): {"schema_version": SCHEMA_VERSION, "sources": load_source_registry(root)},
        Path("data/content_roots.json"): {"schema_version": SCHEMA_VERSION, "source_id": external.get("source_id"), "revision": external.get("revision"), "records": external.get("content_roots", [])},
        Path("data/content_types.json"): {"schema_version": SCHEMA_VERSION, "source_id": external.get("source_id"), "revision": external.get("revision"), "records": external.get("content_types", [])},
        Path("data/entity_schemas.json"): {"schema_version": SCHEMA_VERSION, "source_id": external.get("source_id"), "revision": external.get("revision"), "records": external.get("entity_schemas", [])},
        Path("data/enums.json"): {"schema_version": SCHEMA_VERSION, "source_id": external.get("source_id"), "revision": external.get("revision"), "records": external.get("enums", [])},
        Path("data/scope_links.json"): {"schema_version": SCHEMA_VERSION, "source_id": external.get("source_id"), "revision": external.get("revision"), "records": external.get("scopes", [])},
        Path("data/localisation_schema.json"): {"schema_version": SCHEMA_VERSION, "source_id": external.get("source_id"), "revision": external.get("revision"), "records": external.get("localisation_commands", [])},
        Path("data/modifier_schema.json"): {"schema_version": SCHEMA_VERSION, "source_id": external.get("source_id"), "revision": external.get("revision"), "records": external.get("modifiers", [])},
        Path("data/pattern_library.json"): load_json(root / "external" / "patterns.json", {"schema_version": SCHEMA_VERSION, "patterns": []}),
    })
    for kind in ("effect", "trigger", "scope", "modifier"):
        values = [entity.to_dict() for entity in entities if entity.kind == kind]
        payloads[Path(f"data/{kind}s.json")] = {"schema_version": SCHEMA_VERSION, "kind": kind, "records": values}
    return payloads


def build(root: Path) -> dict[str, object]:
    payloads = generated_payloads(root)
    changed: list[str] = []
    for relative, payload in payloads.items():
        target = root / relative
        content = _json_bytes(payload)
        if not target.exists() or target.read_bytes() != content:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
            changed.append(relative.as_posix())
    digest = hashlib.sha256()
    for relative in sorted(payloads):
        digest.update(relative.as_posix().encode("utf-8"))
        digest.update(_json_bytes(payloads[relative]))
    return {"generated": len(payloads), "changed": changed, "digest": digest.hexdigest()}


def verify(root: Path) -> dict[str, object]:
    payloads = generated_payloads(root)
    missing: list[str] = []
    stale: list[str] = []
    for relative, payload in payloads.items():
        target = root / relative
        if not target.exists():
            missing.append(relative.as_posix())
        elif target.read_bytes() != _json_bytes(payload):
            stale.append(relative.as_posix())
    expected = {path.as_posix() for path in payloads}
    manual = {"data/troubleshooting.json"}
    extra = sorted(
        path.relative_to(root).as_posix()
        for folder in (root / "data", root / "index")
        if folder.exists()
        for path in folder.glob("*.json")
        if path.relative_to(root).as_posix() not in expected | manual
    )
    return {"ok": not missing and not stale and not extra, "checked": len(payloads), "missing": missing, "stale": stale, "extra": extra}
