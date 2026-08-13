"""Dependency-free, field-weighted deterministic retrieval."""

from __future__ import annotations

import math
import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Iterable

from .models import Entity, SearchResult

TOKEN = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def normalize(value: str) -> str:
    return " ".join(TOKEN.findall(value.casefold().replace("_", " ").replace("-", " ")))


def tokens(value: str) -> tuple[str, ...]:
    return tuple(normalize(value).split())


class SearchEngine:
    def __init__(self, entities: Iterable[Entity]):
        self.entities = tuple(entities)
        self._fields: list[dict[str, str]] = []
        document_frequency: Counter[str] = Counter()
        for entity in self.entities:
            fields = {
                "name": normalize(entity.name),
                "aliases": normalize(" ".join(entity.aliases)),
                "kind": normalize(entity.kind),
                "category": normalize(entity.category),
                "description": normalize(entity.description),
                "related": normalize(" ".join(entity.related)),
                "examples": normalize(" ".join(entity.examples)),
                "source": normalize(" ".join(source.title + " " + (source.heading or "") for source in entity.sources)),
            }
            self._fields.append(fields)
            document_frequency.update(set(token for value in fields.values() for token in value.split()))
        count = max(len(self.entities), 1)
        self._idf = {token: math.log((count + 1) / (frequency + 1)) + 1 for token, frequency in document_frequency.items()}

    def search(self, query: str, *, kind: str | None = None, limit: int = 10) -> list[SearchResult]:
        normalized_query = normalize(query)
        query_tokens = tuple(normalized_query.split())
        if not query_tokens:
            return []
        weights = {"name": 12.0, "aliases": 9.0, "kind": 3.0, "category": 4.0, "description": 2.5, "related": 2.0, "examples": 3.5, "source": 1.0}
        results: list[SearchResult] = []
        for entity, fields in zip(self.entities, self._fields):
            if kind and entity.kind.casefold() != kind.casefold():
                continue
            score = 0.0
            matched: list[str] = []
            for field_name, value in fields.items():
                hits = sum(value.split().count(token) * self._idf.get(token, 1.0) for token in query_tokens)
                phrase = 1.0 if normalized_query and normalized_query in value else 0.0
                if hits or phrase:
                    matched.append(field_name)
                    score += weights[field_name] * (hits + phrase * 2)
            if fields["name"] == normalized_query:
                score += 100.0
            elif normalized_query and len(normalized_query) >= 4:
                similarity = SequenceMatcher(None, normalized_query, fields["name"]).ratio()
                if similarity >= 0.72:
                    score += similarity * 8.0
                    matched.append("fuzzy_name")
            if score:
                results.append(SearchResult(entity, score, tuple(dict.fromkeys(matched))))
        return sorted(results, key=lambda item: (-item.score, item.entity.kind, item.entity.name.casefold()))[:limit]
