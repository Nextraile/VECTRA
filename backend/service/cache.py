"""
In-memory response cache for repeated /api/answer questions.

The cache stores normalized-question hits for a bounded time to avoid repeating
retrieval, LLM generation, and TTS synthesis for identical user requests.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from collections import OrderedDict
from dataclasses import dataclass

from service.schemas import AnswerResponse

logger = logging.getLogger(__name__)


def normalize_question(question: str) -> str:
    """
    Normalize a question for stable exact-match cache keys.
    """
    return " ".join(question.casefold().split())


def make_cache_key(question: str) -> str:
    """
    Build a deterministic hash key from a normalized question.
    """
    normalized = normalize_question(question)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


@dataclass
class _CacheEntry:
    value: AnswerResponse
    expires_at: float
    size_bytes: int


@dataclass
class _InflightEntry:
    event: asyncio.Event
    token: object
    stale: bool = False


class AnswerCache:
    """
    In-memory TTL+LRU cache for answer responses.

    The cache is designed for single-process async FastAPI usage. Mutating
    methods are synchronous (safe on the event-loop thread); ``wait`` is async
    so waiters do not occupy threadpool workers.
    """

    def __init__(
        self,
        maxsize: int = 128,
        ttl_seconds: int = 3600,
        max_entry_bytes: int = 2_000_000,
        max_total_bytes: int = 64_000_000,
    ):
        self.maxsize = maxsize
        self.ttl_seconds = ttl_seconds
        self.max_entry_bytes = max_entry_bytes
        self.max_total_bytes = max_total_bytes
        self._entries: OrderedDict[str, _CacheEntry] = OrderedDict()
        self._inflight: dict[str, _InflightEntry] = {}
        self._total_bytes = 0

    @property
    def enabled(self) -> bool:
        """
        Report whether caching is active for the current configuration.
        """
        return self.maxsize > 0 and self.ttl_seconds > 0

    def _is_expired(self, entry: _CacheEntry, now: float) -> bool:
        return entry.expires_at <= now

    def _pop_entry(self, key: str) -> _CacheEntry | None:
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._total_bytes = max(0, self._total_bytes - entry.size_bytes)
        return entry

    def _prune_expired(self, now: float) -> None:
        expired_keys = [
            key
            for key, entry in self._entries.items()
            if self._is_expired(entry, now)
        ]
        for key in expired_keys:
            self._pop_entry(key)

    def _evict_to_limits(self) -> None:
        while self._entries and (
            len(self._entries) > self.maxsize
            or (self.max_total_bytes > 0 and self._total_bytes > self.max_total_bytes)
        ):
            key = next(iter(self._entries))
            self._pop_entry(key)

    def _get_locked(self, key: str, now: float) -> AnswerResponse | None:
        entry = self._entries.get(key)
        if entry is None:
            return None

        if self._is_expired(entry, now):
            self._pop_entry(key)
            return None

        self._entries.move_to_end(key)
        return entry.value.model_copy(deep=True)

    def get(self, question: str) -> AnswerResponse | None:
        """
        Return a cached response for a question, or None on miss/expiry.
        """
        if not self.enabled:
            return None

        key = make_cache_key(question)
        return self._get_locked(key, time.monotonic())

    def begin(self, question: str) -> tuple[AnswerResponse | None, object | None]:
        """
        Return a cached hit, or claim miss ownership for a single worker.

        The second value is an owner token when the caller owns generation and
        must call ``set``/``finish`` with it. Other callers get (None, None)
        and should ``wait``.
        """
        if not self.enabled:
            return None, object()

        key = make_cache_key(question)
        now = time.monotonic()

        cached = self._get_locked(key, now)
        if cached is not None:
            return cached, None

        inflight = self._inflight.get(key)
        if inflight is not None and not inflight.stale:
            return None, None

        # Reclaim a stale slot (e.g. after invalidation) so new requests do
        # not wait on a generation whose result will be discarded.
        if inflight is not None and inflight.stale:
            inflight.event.set()

        token = object()
        self._inflight[key] = _InflightEntry(
            event=asyncio.Event(),
            token=token,
        )
        return None, token

    async def wait(
        self,
        question: str,
        timeout_seconds: float = 30.0,
    ) -> AnswerResponse | None:
        """
        Wait for an in-flight generation and return its cached result if any.
        """
        if not self.enabled:
            return None

        key = make_cache_key(question)
        inflight = self._inflight.get(key)
        if inflight is None or inflight.stale:
            return self._get_locked(key, time.monotonic())

        try:
            await asyncio.wait_for(inflight.event.wait(), timeout=timeout_seconds)
        except TimeoutError:
            return None

        return self._get_locked(key, time.monotonic())

    def finish(self, question: str, owner_token: object | None = None) -> None:
        """
        Release waiters for an in-flight generation.
        """
        key = make_cache_key(question)
        inflight = self._inflight.get(key)
        if inflight is None:
            return
        if owner_token is None or inflight.token is not owner_token:
            return
        self._inflight.pop(key, None)
        inflight.event.set()

    def set(
        self,
        question: str,
        response: AnswerResponse,
        owner_token: object | None = None,
    ) -> None:
        """
        Store a cacheable response for a normalized question.
        """
        if not self.enabled:
            return
        if not self._is_cacheable(response):
            return

        key = make_cache_key(question)
        now = time.monotonic()
        inflight = self._inflight.get(key)
        if inflight is not None:
            if owner_token is None or inflight.token is not owner_token:
                return
            if inflight.stale:
                return

        value = response.model_copy(deep=True, update={"cached": False})
        size_bytes = self._estimate_size_bytes(value)
        if self.max_entry_bytes > 0 and size_bytes > self.max_entry_bytes:
            return

        self._prune_expired(now)
        existing = self._entries.get(key)
        if existing is not None:
            self._total_bytes = max(0, self._total_bytes - existing.size_bytes)

        self._entries[key] = _CacheEntry(
            value=value,
            expires_at=now + self.ttl_seconds,
            size_bytes=size_bytes,
        )
        self._total_bytes += size_bytes
        self._entries.move_to_end(key)
        self._evict_to_limits()

    def delete(self, question: str) -> bool:
        """
        Remove one cached question entry. Return True when an entry existed.
        """
        key = make_cache_key(question)
        deleted = self._pop_entry(key) is not None
        inflight = self._inflight.get(key)
        if inflight is not None:
            inflight.stale = True
            inflight.event.set()
        return deleted

    def clear(self) -> None:
        """
        Remove all cached entries.
        """
        self._entries.clear()
        self._total_bytes = 0
        events: list[asyncio.Event] = []
        for inflight in self._inflight.values():
            inflight.stale = True
            events.append(inflight.event)

        for event in events:
            event.set()

    @staticmethod
    def _is_cacheable(response: AnswerResponse) -> bool:
        # Do not cache TTS-failure fallbacks; they should be retried.
        return not (response.audio_base64 == "" and response.duration == 0.0)

    @staticmethod
    def _estimate_size_bytes(response: AnswerResponse) -> int:
        # Base64 audio dominates size; include text fields for a small margin.
        return (
            len(response.audio_base64)
            + len(response.text_answer)
            + sum(
                len(r.question) + len(r.answer) + len(r.source)
                for r in response.references
            )
            + 256
        )
