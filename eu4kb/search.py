"""Dependency-free, field-weighted deterministic retrieval."""

from __future__ import annotations

import math
import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Iterable, Mapping

from .models import Entity, SearchResult

TOKEN = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def normalize(value: str) -> str:
    return " ".join(TOKEN.findall(value.casefold().replace("_", " ").replace("-", " ")))


def tokens(value: str) -> tuple[str, ...]:
    return tuple(normalize(value).split())


class SearchEngine:
    def __init__(self, entities: Iterable[Entity], documents: Mapping[str, Mapping[str, str]] | None = None):
        self.entities = tuple(entities)
        self._fields: list[dict[str, str]] = []
        self._postings: dict[str, set[int]] = {}
        document_frequency: Counter[str] = Counter()
        for index, entity in enumerate(self.entities):
            precomputed = documents.get(entity.entity_id) if documents else None
            fields = dict(precomputed) if precomputed else self.document(entity)
            self._fields.append(fields)
            unique_tokens = set(token for value in fields.values() for token in value.split())
            document_frequency.update(unique_tokens)
            for token in unique_tokens:
                self._postings.setdefault(token, set()).add(index)
        count = max(len(self.entities), 1)
        self._idf = {token: math.log((count + 1) / (frequency + 1)) + 1 for token, frequency in document_frequency.items()}

    @staticmethod
    def document(entity: Entity) -> dict[str, str]:
        return {
            "name": normalize(entity.name),
            "aliases": normalize(" ".join(entity.aliases)),
            "kind": normalize(entity.kind),
            "category": normalize(entity.category),
            "description": normalize(entity.description),
            "related": normalize(" ".join(entity.related)),
            "examples": normalize(" ".join(entity.examples)),
            "source": normalize(" ".join(source.title + " " + (source.heading or "") for source in entity.sources)),
        }

    def search(self, query: str, *, kind: str | None = None, limit: int = 10) -> list[SearchResult]:
        normalized_query = normalize(query)
        query_tokens = tuple(normalized_query.split())
        if not query_tokens:
            return []
        weights = {"name": 12.0, "aliases": 9.0, "kind": 3.0, "category": 4.0, "description": 2.5, "related": 2.0, "examples": 3.5, "source": 1.0}
        candidate_indexes: set[int] = set()
        missing_token = False
        for token in query_tokens:
            postings = self._postings.get(token, ())
            if not postings:
                missing_token = True
            candidate_indexes.update(postings)
        use_fuzzy = len(normalized_query) >= 4 and (not candidate_indexes or missing_token)
        fuzzy_scores: dict[int, float] = {}
        if use_fuzzy:
            for index, fields in enumerate(self._fields):
                similarity = SequenceMatcher(None, normalized_query, fields["name"]).ratio()
                if similarity >= 0.72:
                    candidate_indexes.add(index)
                    fuzzy_scores[index] = similarity
        indexes: Iterable[int] = candidate_indexes
        results: list[SearchResult] = []
        for index in indexes:
            entity = self.entities[index]
            fields = self._fields[index]
            if kind and entity.kind.casefold() != kind.casefold():
                continue
            score = 0.0
            matched: list[str] = []
            for field_name, value in fields.items():
                # Repetition in large examples/schema descriptions should not
                # outweigh a closer name/category match.
                hits = sum(min(value.split().count(token), 3) * self._idf.get(token, 1.0) for token in query_tokens)
                phrase = 1.0 if normalized_query and normalized_query in value else 0.0
                if hits or phrase:
                    matched.append(field_name)
                    score += weights[field_name] * (hits + phrase * 2)
            if fields["name"] == normalized_query:
                score += 100.0
            elif index in fuzzy_scores:
                score += fuzzy_scores[index] * 80.0
                matched.append("fuzzy_name")
            if score:
                results.append(SearchResult(entity, score, tuple(dict.fromkeys(matched))))
        return sorted(results, key=lambda item: (-item.score, item.entity.kind, item.entity.name.casefold()))[:limit]
