"""External evidence ingestion and audit helpers.

The committed files contain normalized facts and pointers, never source trees.
CWTools describes validator behavior; it is evidence, not engine source code.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from .models import Entity, SourceRef
from .script import Assignment, Block, Scalar, parse

EXTERNAL_SCHEMA_VERSION = 1
SOURCE_CLASSES = {
    "CURRENT_WIKI", "VALIDATOR_SCHEMA", "VANILLA_LOCAL", "TECHNICAL_DOCUMENTATION",
    "OPEN_SOURCE_TOOL", "PUBLIC_MOD_EXAMPLE", "COMMUNITY_GUIDE", "FORUM_POST", "INFERENCE",
}


def load_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def load_source_registry(root: Path) -> list[dict[str, Any]]:
    payload = load_json(root / "external" / "sources.json", {"sources": []})
    values = list(payload.get("sources", []))
    invalid = sorted({item.get("source_class") for item in values} - SOURCE_CLASSES)
    if invalid:
        raise ValueError(f"unknown external source classes: {invalid}")
    return values


def source_by_id(root: Path, source_id: str) -> dict[str, Any] | None:
    return next((item for item in load_source_registry(root) if item["id"].casefold() == source_id.casefold()), None)


def _git(path: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(path), *args], text=True, encoding="utf-8").strip()


def _comment_options(text: str) -> dict[int, dict[str, Any]]:
    """Associate contiguous ##/### CWT annotations with the next rule line."""
    pending: dict[str, Any] = {}
    result: dict[int, dict[str, Any]] = {}
    for line_number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("###"):
            pending.setdefault("documentation", []).append(stripped[3:].strip())
            continue
        if stripped.startswith("##"):
            option = stripped[2:].strip()
            if "=" in option:
                key, value = (part.strip() for part in option.split("=", 1))
                pending[key] = value
            continue
        if not stripped or stripped.startswith("#"):
            continue
        if pending:
            result[line_number] = pending
            pending = {}
    return result


def _values(value: Scalar | Block) -> list[str]:
    if isinstance(value, Scalar):
        return [value.value]
    return [item.value for item in value.items if isinstance(item, Scalar)]


def _scalar_or_values(value: Scalar | Block) -> str | list[str] | None:
    values = _values(value)
    if values:
        return values[0] if len(values) == 1 else values
    return None


def _field(rule: Assignment, annotations: dict[int, dict[str, Any]], prefix: tuple[str, ...] = ()) -> dict[str, Any]:
    options = dict(annotations.get(rule.line, {}))
    cardinality = str(options.pop("cardinality", "1..1"))
    record: dict[str, Any] = {
        "name": rule.key,
        "path": list(prefix + (rule.key,)),
        "operator": rule.operator,
        "cardinality": cardinality,
        "required": not cardinality.startswith("0.."),
        "line": rule.line,
    }
    if isinstance(rule.value, Scalar):
        record["value_type"] = rule.value.value
    else:
        record["value_type"] = "block"
        record["fields"] = [_field(item, annotations, prefix + (rule.key,)) for item in rule.value.assignments()]
        bare = _values(rule.value)
        if bare:
            record["accepted_values"] = bare
    if "documentation" in options:
        record["documentation"] = " ".join(options.pop("documentation"))
    if options:
        record["validation"] = options
    value_type = str(record.get("value_type", ""))
    range_match = re.fullmatch(r"(int|float)\[([^]]+)\]", value_type)
    if range_match:
        record["value_type"] = range_match.group(1)
        record["range"] = range_match.group(2)
    enum_match = re.fullmatch(r"enum\[([^]]+)\]", value_type)
    if enum_match:
        record["reference_type"] = "enum"
        record["reference"] = enum_match.group(1)
    type_match = re.fullmatch(r"<([^>]+)>", value_type)
    if type_match:
        record["reference_type"] = "entity"
        record["reference"] = type_match.group(1)
    return record


def _source_record(relative: str, line: int, revision: str) -> dict[str, Any]:
    return {
        "source_id": "cwtools-eu4-config",
        "path": relative,
        "line": line,
        "revision": revision,
        "url": f"https://github.com/cwtools/cwtools-eu4-config/blob/{revision}/{relative}",
        "evidence_kind": "CWTOOLS_VALIDATION_RULE",
    }


def ingest_cwtools(source_root: Path) -> dict[str, Any]:
    """Normalize the useful semantics of all EU4 CWT files."""
    source_root = source_root.resolve()
    revision = _git(source_root, "rev-parse", "HEAD")
    tree = _git(source_root, "rev-parse", "HEAD^{tree}")
    roots: set[str] = set()
    scopes: list[dict[str, Any]] = []
    enums: list[dict[str, Any]] = []
    schemas: list[dict[str, Any]] = []
    types: list[dict[str, Any]] = []
    localisation: list[dict[str, Any]] = []
    modifiers: list[dict[str, Any]] = []
    files: list[dict[str, Any]] = []
    meta_keys = {"types", "enums", "scopes", "links", "localisation_commands", "folders", "modifiers", "values"}
    for path in sorted(source_root.rglob("*.cwt")):
        relative = path.relative_to(source_root).as_posix()
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig", errors="replace")
        parsed = parse(text)
        annotations = _comment_options(text)
        files.append({"path": relative, "checksum": hashlib.sha256(raw).hexdigest(), "parse_issues": len(parsed.issues)})
        if relative == "folders.cwt":
            roots.update(item.value for item in parsed.root.items if isinstance(item, Scalar))
        for top in parsed.root.assignments():
            if top.key == "types" and isinstance(top.value, Block):
                for item in top.value.assignments():
                    match = re.fullmatch(r"type\[([^]]+)\]", item.key)
                    if match and isinstance(item.value, Block):
                        types.append({"name": match.group(1), "options": [_field(child, annotations) for child in item.value.assignments()], "source": _source_record(relative, item.line, revision)})
            elif top.key == "scopes" and isinstance(top.value, Block):
                for item in top.value.assignments():
                    if not isinstance(item.value, Block):
                        continue
                    aliases = []
                    subscope = []
                    for child in item.value.assignments():
                        if child.key == "aliases": aliases.extend(_values(child.value))
                        if child.key == "is_subscope_of": subscope.extend(_values(child.value))
                    scopes.append({"name": item.key, "aliases": aliases, "is_subscope_of": subscope, "source": _source_record(relative, item.line, revision)})
            elif top.key == "enums" and isinstance(top.value, Block):
                for item in top.value.assignments():
                    match = re.fullmatch(r"enum\[([^]]+)\]", item.key)
                    if match:
                        enums.append({"name": match.group(1), "values": _values(item.value), "source": _source_record(relative, item.line, revision)})
            elif top.key == "localisation_commands" and isinstance(top.value, Block):
                for item in top.value.assignments():
                    localisation.append({"name": item.key, "valid_scopes": _values(item.value), "source": _source_record(relative, item.line, revision)})
            elif top.key == "modifiers" and isinstance(top.value, Block):
                for item in top.value.assignments():
                    modifiers.append({"name": item.key, "value_type": _scalar_or_values(item.value), "source": _source_record(relative, item.line, revision)})
            elif top.key not in meta_keys and isinstance(top.value, Block):
                alias = re.fullmatch(r"alias\[(effect|trigger):([^]]+)\]", top.key)
                kind = f"{alias.group(1)}_schema" if alias else "entity_schema"
                name = alias.group(2) if alias else top.key
                options = annotations.get(top.line, {})
                schemas.append({
                    "name": name,
                    "kind": kind,
                    "source_key": top.key,
                    "valid_scopes": options.get("scope", "unknown"),
                    "push_scope": options.get("push_scope"),
                    "replace_scope": options.get("replace_scope"),
                    "fields": [_field(item, annotations) for item in top.value.assignments()],
                    "source": _source_record(relative, top.line, revision),
                })
    for values in (types, scopes, enums, schemas, localisation, modifiers):
        values.sort(key=lambda item: (item["name"].casefold(), item["source"]["path"], item["source"]["line"]))
    return {
        "schema_version": EXTERNAL_SCHEMA_VERSION,
        "source_id": "cwtools-eu4-config",
        "revision": revision,
        "tree_checksum": tree,
        "content_roots": sorted(roots),
        "content_types": types,
        "scopes": scopes,
        "enums": enums,
        "entity_schemas": schemas,
        "localisation_commands": localisation,
        "modifiers": modifiers,
        "files": files,
    }


def write_cwtools_snapshot(source_root: Path, output: Path) -> dict[str, Any]:
    payload = ingest_cwtools(source_root)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return payload


def external_entities(root: Path) -> list[Entity]:
    payload = load_json(root / "external" / "cwtools-eu4-config.json", {})
    records: list[Entity] = []
    paths_by_source: dict[str, set[str]] = {}
    for content_type in payload.get("content_types", []):
        source = content_type["source"]
        option_map = {item["name"]: item.get("value_type", "block") for item in content_type.get("options", [])}
        path_value = option_map.get("path", "schema-defined location")
        if isinstance(path_value, str) and path_value != "schema-defined location":
            paths_by_source.setdefault(source["path"], set()).add(path_value.removeprefix("game/").rstrip("/"))
        records.append(Entity(name=content_type["name"], kind="content_type", description=f"CWTools resource type with path {path_value!r}; identity and subtype rules are retained in metadata.", category=f"CWTools type / {source['path']}", confidence="strongly_supported", sources=(SourceRef(path=source["path"], title="CWTools EU4 config", url=source["url"], line=source["line"], revision=source["revision"], source_id="cwtools-eu4-config", source_class="VALIDATOR_SCHEMA", license="MIT", evidence_kind="CWTOOLS_VALIDATION_RULE", authority="high"),), metadata={"options": content_type.get("options", []), "caution": "Resource-type metadata describes CWTools indexing and validation behavior."}))
    for schema in payload.get("entity_schemas", []):
        source = schema["source"]
        fields = schema.get("fields", [])
        required = [item["name"] + (" (warning severity)" if str(item.get("validation", {}).get("severity", "")).casefold() == "warning" else "") for item in fields if item.get("required")]
        optional = [item["name"] for item in fields if not item.get("required")]
        description = f"CWTools validator schema. Required fields: {', '.join(required) or 'none at this level'}. Optional fields include: {', '.join(optional[:12]) or 'none recorded'}."
        notes = [item["documentation"] for item in fields if item.get("documentation")]
        if notes:
            description += " Validator notes: " + " ".join(notes[:3])
        related = [str(item.get("reference")) for item in fields if item.get("reference")]
        if source["path"] == "common/custom_gui.cwt":
            related.extend(["Custom GUI and scripted interface systems", "interface/*.gui", "interface/*.gfx", "localisation"])
        records.append(Entity(
            name=schema["name"], kind=schema["kind"], description=description,
            category=f"CWTools / {source['path']}",
            valid_scopes=tuple(re.findall(r"[A-Za-z_]+", str(schema.get("valid_scopes", "")))) if schema.get("valid_scopes") != "unknown" else (),
            confidence="strongly_supported",
            related=tuple(dict.fromkeys(related)),
            sources=(SourceRef(path=source["path"], title="CWTools EU4 config", url=source["url"], line=source["line"], revision=source["revision"], source_id="cwtools-eu4-config", source_class="VALIDATOR_SCHEMA", license="MIT", evidence_kind="CWTOOLS_VALIDATION_RULE", authority="high"),),
            metadata={key: value for key, value in schema.items() if key != "source"} | {"content_paths": sorted(paths_by_source.get(source["path"], set())), "caution": "Validator-schema evidence is not proof of universal engine behavior."},
        ))
    for scope in payload.get("scopes", []):
        source = scope["source"]
        records.append(Entity(name=scope["name"], kind="scope_type", description="Scope type declared by CWTools for EU4 validation.", category="CWTools scopes", aliases=tuple(scope.get("aliases", [])), confidence="strongly_supported", sources=(SourceRef(path=source["path"], title="CWTools EU4 config", url=source["url"], line=source["line"], revision=source["revision"], source_id="cwtools-eu4-config", source_class="VALIDATOR_SCHEMA", license="MIT", evidence_kind="CWTOOLS_VALIDATION_RULE", authority="high"),), metadata={"is_subscope_of": scope.get("is_subscope_of", [])}))
    unique: dict[str, Entity] = {}
    for record in records:
        prior = unique.get(record.entity_id)
        if prior is None or len(record.metadata.get("fields", [])) > len(prior.metadata.get("fields", [])):
            unique[record.entity_id] = record
    return [unique[key] for key in sorted(unique)]


def wiki_delta(root: Path) -> dict[str, Any]:
    snapshot = load_json(root / "external" / "wiki-current.json", {"pages": []})
    manifest = load_json(root / "index" / "manifest.json", {"articles": []})
    local = {item["title"].casefold(): item for item in manifest.get("articles", [])}
    current = {item["title"].casefold(): item for item in snapshot.get("pages", [])}
    excluded = {name for name in current if name.startswith("user:") or "list of provinces" in name or "lists of provinces" in name}
    new = [item for key, item in current.items() if key not in local and key not in excluded]
    local_wiki = {
        key: item for key, item in local.items()
        if "eu4.paradoxwikis.com" in str(item.get("source_url", ""))
        and str(item.get("source_url", "")).rstrip("/").rsplit("/", 1)[-1].replace("_", " ").casefold() == key
    }
    local_only = [item for key, item in local.items() if key not in local_wiki]
    removed = [item for key, item in local_wiki.items() if key not in current]
    renamed: list[dict[str, Any]] = []
    for item in list(removed):
        source_path = str(item.get("source_url", "")).rstrip("/").rsplit("/", 1)[-1].replace("_", " ").casefold()
        match = next((page for page in current.values() if page["title"].casefold() == source_path), None)
        if match:
            renamed.append({"local": item, "current": match})
            removed.remove(item)
    changed = []
    unbaselined = []
    entity_values = load_json(root / "index" / "entities.json", {"entities": []}).get("entities", [])
    article_entities = {item.get("id", "").casefold(): item for item in entity_values if item.get("kind") == "article"}
    def normalized_heading(value: str) -> str:
        value = re.sub(r"\[.*$", "", value)
        return re.sub(r"[*_`#]", "", value).strip().casefold()
    for key in sorted(current.keys() & local.keys()):
        page = current[key]
        article = local[key]
        local_entity = article_entities.get(f"article:{key}")
        local_headings = {normalized_heading(heading) for heading in (local_entity or {}).get("metadata", {}).get("headings", [])}
        live_headings = {normalized_heading(heading) for heading in page.get("headings", []) if heading.casefold() != "sumario"}
        additions = sorted(live_headings - local_headings)
        record = {"current": page, "local": article, "new_headings": additions}
        (changed if additions else unbaselined).append(record)
    return {
        "baseline": snapshot.get("category", {}),
        "new_page": sorted(new, key=lambda x: x["title"]),
        "removed_page": sorted(removed, key=lambda x: x["title"]),
        "renamed_page": renamed,
        "changed_page": changed,
        "locally_modified_page": sorted(local_only, key=lambda x: x["title"]),
        "unchanged_page": [],
        "unbaselined_page": unbaselined,
        "updated_in_2025_or_later": sorted((page for page in current.values() if re.search(r"\b202[5-9]\b", page.get("last_modified", ""))), key=lambda x: x["title"]),
        "review_classification": {
            "duplicate_or_obsolete_candidates": ["Ages modding", "The Validator"],
            "tool_reference_pages": ["Clausewitz Scenario Editor", "EU4 Mod Editing Tool", "JoroDox mod making tool"],
            "useful_content_candidate": ["List of common mission triggers"],
        },
        "excluded": sorted((current[key] for key in excluded), key=lambda x: x["title"]),
        "limitations": ["The first pinned live audit has no prior upstream revision baseline; unchanged classification begins with the next audit.", "Changed means the live page exposes headings absent from the local article; it does not claim the entire page was safely merged.", "Sandbox and province-list pages are excluded from ingestion but remain visible in the audit snapshot."],
    }


def external_coverage(root: Path) -> dict[str, Any]:
    payload = load_json(root / "external" / "cwtools-eu4-config.json", {})
    kb = load_json(root / "index" / "entities.json", {"entities": []})
    ids = {item["id"].casefold() for item in kb.get("entities", [])}
    normalized = []
    missing = []
    for schema in payload.get("entity_schemas", []):
        entity_id = f"{schema['kind']}:{schema['name']}".casefold()
        (normalized if entity_id in ids else missing).append(schema["name"])
    wiki = wiki_delta(root)
    article_names = {item["name"].casefold() for item in kb.get("entities", []) if item.get("kind") == "article"}
    schema_names = {item["name"].casefold() for item in payload.get("entity_schemas", [])}
    vanilla_only: list[str] = []
    try:
        from .indexer import load_reference_registry
        registry = load_reference_registry()
        reference = next((value for name, value in registry.items() if value.get("kind") == "vanilla"), None)
        if reference and Path(reference["index"]).exists():
            symbols = load_json(Path(reference["index"]), {}).get("symbols", [])
            known_names = {item["name"].casefold() for item in kb.get("entities", [])}
            vanilla_only = sorted({f"{item['kind']}:{item['name']}" for item in symbols if item.get("name", "").casefold() not in known_names})[:500]
    except (OSError, ValueError, StopIteration):
        pass
    gaps = {
        "known_by_wiki_and_kb": len(wiki["changed_page"]) + len(wiki["unbaselined_page"]),
        "known_by_cwtools_and_kb": len(normalized),
        "known_by_wiki_not_kb": [item["title"] for item in wiki["new_page"]],
        "known_by_vanilla_but_undocumented_sample": vanilla_only,
        "known_by_kb_only": [item["title"] for item in wiki["locally_modified_page"]],
        "conflicting": [],
        "needs_verification": sorted(schema_names - article_names)[:500],
    }
    return {"source": payload.get("source_id"), "revision": payload.get("revision"), "cwtools_files": len(payload.get("files", [])), "content_roots": len(payload.get("content_roots", [])), "content_types": len(payload.get("content_types", [])), "schemas": len(payload.get("entity_schemas", [])), "enums": len(payload.get("enums", [])), "scopes": len(payload.get("scopes", [])), "normalized_schema_entities": len(normalized), "not_normalized": sorted(missing), "knowledge_gaps": gaps, "metric": "schema records represented in the searchable entity catalog; not engine completeness"}


def source_diff(root: Path, cache_root: Path | None = None) -> dict[str, Any]:
    """Compare pinned revisions with optional local research clones."""
    values = []
    for source in load_source_registry(root):
        record = {"id": source["id"], "pinned_revision": source.get("revision"), "status": "not_checked"}
        if cache_root:
            candidate = cache_root / source["id"]
            if candidate.joinpath(".git").exists():
                current = _git(candidate, "rev-parse", "HEAD")
                record.update({"local_revision": current, "status": "unchanged" if current == source.get("revision") else "changed"})
        values.append(record)
    return {"sources": values, "limitations": ["This command compares revisions; it does not fetch or mutate external repositories."]}
