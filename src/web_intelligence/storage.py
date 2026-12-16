"""Versioned, atomic storage for current snapshots and article history."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Any

from .models import Article, ArticleRecord, normalize_title, title_key


LOGGER = logging.getLogger(__name__)
SCHEMA_VERSION = 2


class StorageError(RuntimeError):
    pass


@dataclass
class StorageState:
    articles: dict[str, list[ArticleRecord]]
    latest_snapshot: dict[str, list[str]]
    legacy_headlines: dict[str, list[str]] = field(default_factory=dict)
    rate_limits: dict[str, str] = field(default_factory=dict)


def _empty_state(sources: Iterable[str]) -> StorageState:
    names = tuple(sources)
    return StorageState({name: [] for name in names}, {name: [] for name in names})


def _is_legacy(data: Any, sources: Iterable[str]) -> bool:
    return isinstance(data, dict) and all(
        isinstance(data.get(source, []), list)
        and all(isinstance(value, str) for value in data.get(source, []))
        for source in sources
    ) and "schema_version" not in data


def _migrate_legacy(data: dict[str, Any], sources: Iterable[str]) -> StorageState:
    state = _empty_state(sources)
    state.legacy_headlines = {source: list(data.get(source, [])) for source in state.articles}
    LOGGER.warning("storage_legacy_schema_detected; preserving raw legacy headlines during migration")
    return state


def _load_v2(data: Any, sources: Iterable[str]) -> StorageState:
    if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
        raise StorageError("Unsupported storage schema.")
    state = _empty_state(sources)
    articles = data.get("articles", {})
    snapshots = data.get("latest_snapshot", {})
    legacy = data.get("legacy_headlines", {})
    rate_limits = data.get("rate_limits", {})
    if not all(isinstance(value, dict) for value in (articles, snapshots, legacy, rate_limits)):
        raise StorageError("Storage schema sections must be objects.")
    for source in state.articles:
        values = articles.get(source, [])
        if not isinstance(values, list):
            raise StorageError(f"Articles for '{source}' must be a list.")
        try:
            state.articles[source] = [ArticleRecord.from_dict(value) for value in values]
        except (TypeError, ValueError) as exc:
            raise StorageError(f"Invalid article record for '{source}'.") from exc
        snapshot = snapshots.get(source, [])
        legacy_values = legacy.get(source, [])
        if not all(isinstance(value, str) for value in snapshot) or not all(isinstance(value, str) for value in legacy_values):
            raise StorageError(f"Invalid snapshot or legacy data for '{source}'.")
        state.latest_snapshot[source] = list(snapshot)
        state.legacy_headlines[source] = list(legacy_values)
    if not all(isinstance(key, str) and isinstance(value, str) for key, value in rate_limits.items()):
        raise StorageError("Invalid rate limit data.")
    state.rate_limits = dict(rate_limits)
    return state


def load_storage(file_name: str | Path, sources: Iterable[str]) -> StorageState:
    path = Path(file_name)
    source_names = tuple(sources)
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        LOGGER.info("storage_file_missing path=%s", path)
        return _empty_state(source_names)
    except json.JSONDecodeError as exc:
        raise StorageError(f"Storage file contains invalid JSON: {path}") from exc
    except OSError as exc:
        raise StorageError(f"Could not read storage file: {path}") from exc
    if _is_legacy(data, source_names):
        return _migrate_legacy(data, source_names)
    return _load_v2(data, source_names)


def _record_key(record: ArticleRecord) -> str:
    return record.url or f"title:{title_key(record.title)}"


def update_history(state: StorageState, current: Mapping[str, list[Article]], seen_at: datetime | None = None) -> dict[str, list[ArticleRecord]]:
    timestamp = (seen_at or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
    newly_seen: dict[str, list[ArticleRecord]] = {}
    for source, candidates in current.items():
        existing = state.articles.setdefault(source, [])
        by_url = {record.url: record for record in existing}
        by_title = {title_key(record.title): record for record in existing}
        updated: list[ArticleRecord] = []
        snapshot_keys: list[str] = []
        new_for_source: list[ArticleRecord] = []
        for candidate in candidates:
            matched = by_url.get(candidate.url) or by_title.get(title_key(candidate.title))
            if matched is None:
                record = ArticleRecord(source, candidate.url, normalize_title(candidate.title), timestamp, timestamp)
                new_for_source.append(record)
                by_url[record.url] = record
                by_title[title_key(record.title)] = record
            else:
                record = ArticleRecord(matched.source, matched.url, normalize_title(candidate.title), matched.first_seen_at, timestamp)
                by_url[record.url] = record
                by_title[title_key(record.title)] = record
            if record.url not in {item.url for item in updated}:
                updated.append(record)
                snapshot_keys.append(_record_key(record))
        retained = [record for record in existing if record.url not in {item.url for item in updated}]
        state.articles[source] = retained + updated
        state.latest_snapshot[source] = snapshot_keys
        if new_for_source:
            newly_seen[source] = new_for_source
    return newly_seen


def apply_rate_limits(state: StorageState, rate_limits: Mapping[str, str], successful_sources: Iterable[str]) -> None:
    for source in successful_sources:
        state.rate_limits.pop(source, None)
    state.rate_limits.update(rate_limits)


def ready_sources(state: StorageState, urls: Mapping[str, str], now: datetime | None = None) -> dict[str, str]:
    current_time = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    ready: dict[str, str] = {}
    for source, url in urls.items():
        retry_at = state.rate_limits.get(source)
        if retry_at:
            try:
                if datetime.fromisoformat(retry_at).astimezone(timezone.utc) > current_time:
                    LOGGER.info("source=%s skipped_until=%s", source, retry_at)
                    continue
            except ValueError:
                LOGGER.warning("source=%s invalid_saved_cooldown=%s", source, retry_at)
        ready[source] = url
    return ready


def _as_json(state: StorageState) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "articles": {source: [record.to_dict() for record in records] for source, records in state.articles.items()},
        "latest_snapshot": state.latest_snapshot,
        "legacy_headlines": state.legacy_headlines,
        "rate_limits": state.rate_limits,
    }


def save_storage(file_name: str | Path, state: StorageState) -> None:
    path = Path(file_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", suffix=".tmp", delete=False) as handle:
            temporary_path = Path(handle.name)
            json.dump(_as_json(state), handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except (OSError, TypeError, ValueError) as exc:
        raise StorageError(f"Could not atomically write storage file: {path}") from exc
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink(missing_ok=True)
    LOGGER.info("storage_updated path=%s article_counts=%s", path, {key: len(value) for key, value in state.articles.items()})
