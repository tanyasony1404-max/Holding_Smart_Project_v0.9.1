"""Shared API schemas for contract master data and versioned workflows."""
from __future__ import annotations

import json
import re
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

ContractType = Literal[
    "service",
    "goods_purchase",
    "construction",
    "nda",
    "amendment",
    "other",
]


class ContractMetadata(BaseModel):
    contract_type: ContractType = "other"
    counterparty_name: str = Field(default="", max_length=240)
    counterparty_registration_no: str = Field(default="", max_length=80)
    responsible_person: str = Field(default="", max_length=160)
    amount_minor: int | None = Field(default=None, ge=0)
    currency: str = Field(default="IRR", min_length=3, max_length=3)
    start_date: date | None = None
    end_date: date | None = None
    notes: str = Field(default="", max_length=4000)

    @field_validator("counterparty_name", "counterparty_registration_no", "responsible_person", "notes")
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        currency = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("واحد پول باید یک کد سه‌حرفی لاتین باشد")
        return currency

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("تاریخ پایان نمی‌تواند پیش از تاریخ شروع باشد")
        return self

    def sql_values(self) -> tuple:
        return (
            self.contract_type,
            self.counterparty_name,
            self.counterparty_registration_no,
            self.responsible_person,
            self.amount_minor,
            self.currency,
            self.start_date.isoformat() if self.start_date else None,
            self.end_date.isoformat() if self.end_date else None,
            self.notes,
        )


class ContractCreate(ContractMetadata):
    company_id: str = Field(min_length=1, max_length=80)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)


class ContractResponse(ContractCreate):
    id: int
    status: str
    current_version: int
    approved_version: int | None
    archive_status: Literal["active", "archived"] = "active"
    archived_at: datetime | None = None
    archived_by: str | None = None

def serialize_contract_metadata(value: Any) -> str:
    """Return a stable JSON snapshot of the business metadata for one version."""
    metadata = ContractMetadata.model_validate(value)
    return json.dumps(
        metadata.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


class ContractDraftMetadataPatch(BaseModel):
    """Partial metadata update for the current draft; every write creates a new version."""

    model_config = ConfigDict(extra="forbid")

    expected_current_version: int = Field(ge=1)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    contract_type: ContractType | None = None
    counterparty_name: str | None = Field(default=None, max_length=240)
    counterparty_registration_no: str | None = Field(default=None, max_length=80)
    responsible_person: str | None = Field(default=None, max_length=160)
    amount_minor: int | None = Field(default=None, ge=0, le=9_223_372_036_854_775_807)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    start_date: date | None = None
    end_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator(
        "title", "counterparty_name", "counterparty_registration_no",
        "responsible_person", "notes",
    )
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @field_validator("currency")
    @classmethod
    def normalize_optional_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not re.fullmatch(r"[A-Z]{3}", normalized):
            raise ValueError("واحد پول باید یک کد سه‌حرفی لاتین باشد")
        return normalized

    @model_validator(mode="after")
    def validate_title_and_changes(self):
        if self.title is not None and not self.title:
            raise ValueError("عنوان قرارداد الزامی است")
        return self

