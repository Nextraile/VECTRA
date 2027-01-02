"""
Schema for Chroma-backed Q&A knowledge records.

`question` and `answers` are mandatory; `image` is an optional single external
URL/path string (at most one image) and `link` is a list of reference URLs.
Chroma metadata only accepts primitive values, so `link` is serialized as a
JSON string when stored in the collection.
"""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator

LINK_SEPARATOR = "|"
MAX_LINKS = 20
IMAGE_URL_PREFIX = "/api/images/"


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def normalize_image_reference(value: str | None) -> str | None:
    """Turn a bare CSV filename into the public image URL; keep URLs/absolute paths."""
    if value is None:
        return None
    value = value.strip()
    if not value:
        return None
    if value.startswith(("http://", "https://", "/")):
        return value
    return f"{IMAGE_URL_PREFIX}{Path(value).name}"


class QARecord(BaseModel):
    """
    Validated knowledge-base entry stored as a Chroma document plus metadata.
    """

    question: str = Field(min_length=1, max_length=2000)
    answers: str = Field(min_length=1, max_length=10000)
    image: str | None = Field(default=None, max_length=2048)
    link: list[str] = Field(default_factory=list, max_length=MAX_LINKS)
    source: str | None = Field(default=None, max_length=255)
    created_at: str | None = Field(default=None, max_length=64)
    updated_at: str | None = Field(default=None, max_length=64)

    @field_validator("question", "answers")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """
        Trim mandatory text and reject empty or whitespace-only values.
        """
        value = value.strip()
        if not value:
            raise ValueError("Pertanyaan dan jawaban tidak boleh kosong.")
        return value

    @field_validator("image", "source")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        """
        Trim surrounding whitespace and treat blank optional text as absent.
        """
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("link", mode="before")
    @classmethod
    def parse_link_input(cls, value: Any) -> list[str]:
        """
        Accept a JSON array, a CSV pipe-separated string, or a list of URLs.
        """
        if value is None or value == "":
            return []

        if isinstance(value, str):
            text = value.strip()
            if text.startswith("["):
                try:
                    value = json.loads(text)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        "Format link JSON tidak valid."
                    ) from exc
            else:
                value = [
                    part.strip() for part in text.split(LINK_SEPARATOR)
                ]

        if not isinstance(value, list):
            raise TypeError("link harus berupa daftar URL.")

        links: list[str] = []
        for item in value:
            if not isinstance(item, str):
                raise TypeError("Setiap link harus berupa teks.")
            cleaned = item.strip()
            if cleaned:
                links.append(cleaned)

        return links

    @classmethod
    def from_csv_row(cls, row: dict[str, str], source: str) -> "QARecord | None":
        """
        Build a record from a CSV row, or return None when mandatory fields are empty.

        Accepts `answers` (current schema) or `answer` (legacy column name).
        """
        question = (row.get("question") or "").strip()
        answers = (
            (row.get("answers") or "").strip()
            or (row.get("answer") or "").strip()
        )

        if not question or not answers:
            return None

        now = utc_now_iso()
        created_at = (row.get("created_at") or "").strip() or now
        updated_at = (row.get("updated_at") or "").strip() or created_at

        return cls(
            question=question,
            answers=answers,
            image=normalize_image_reference(row.get("image")),
            link=(row.get("link") or "").strip(),
            source=source,
            created_at=created_at,
            updated_at=updated_at,
        )

    def to_chroma_metadata(self) -> dict[str, str]:
        """
        Serialize the record into Chroma-compatible primitive metadata.

        Chroma rejects None values, so optional fields are omitted when absent
        and `link` is stored as a JSON array string.
        """
        metadata: dict[str, str] = {
            "question": self.question,
            "answers": self.answers,
        }

        if self.source is not None:
            metadata["source"] = self.source
        if self.image is not None:
            metadata["image"] = self.image
        if self.link:
            metadata["link"] = json.dumps(self.link, ensure_ascii=False)
        if self.created_at is not None:
            metadata["created_at"] = self.created_at
        if self.updated_at is not None:
            metadata["updated_at"] = self.updated_at

        return metadata

    @classmethod
    def from_chroma_metadata(
        cls,
        document: str,
        metadata: dict[str, Any] | None,
    ) -> "QARecord":
        """
        Read a record from Chroma metadata, tolerating the legacy `answer` key.
        """
        data = dict(metadata or {})
        answers = data.get("answers") or data.get("answer") or ""
        link_value = data.get("link")

        if isinstance(link_value, str) and link_value.strip().startswith("["):
            data["link"] = link_value

        return cls(
            question=str(data.get("question") or document or ""),
            answers=str(answers),
            image=data.get("image"),
            link=data.get("link"),
            source=data.get("source"),
            created_at=data.get("created_at"),
            updated_at=data.get("updated_at"),
        )

    def to_csv_row(self) -> dict[str, str]:
        """
        Render the record for CSV export using the current column names.
        """
        return {
            "question": self.question,
            "answers": self.answers,
            "image": self.image or "",
            "link": LINK_SEPARATOR.join(self.link),
        }
