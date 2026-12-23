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


def serialize_contract_metadata(value: Any) -> str:
    """Serialize only the validated business metadata pinned to one contract version.

    Extra fields such as company_id, contract_number and the current version are
    intentionally excluded; title remains in title_snapshot.
    """
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="python")
    metadata = ContractMetadata.model_validate(value)
    return json.dumps(
        metadata.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


class ContractCreate(ContractMetadata):
    company_id: str = Field(min_length=1, max_length=80)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)


class ContractMetadataUpdate(ContractMetadata):
    """Full metadata replacement for the current editable draft version.

    The expected version is mandatory so stale forms cannot overwrite newer work.
    A successful metadata change creates a new draft version rather than mutating
    the prior version snapshot.
    """

    model_config = ConfigDict(extra="forbid")

    company_id: str = Field(min_length=1, max_length=80)
    contract_number: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=1, max_length=300)
    expected_current_version: int = Field(ge=1)

    @field_validator("company_id", "contract_number", "title")
    @classmethod
    def normalize_required_identifiers(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("این فیلد نمی‌تواند خالی باشد")
        return normalized


class ContractResponse(ContractCreate):
    id: int
    status: str
    current_version: int
    approved_version: int | None
    archive_status: Literal["active", "archived"] = "active"
    archived_at: datetime | None = None
    archived_by: str | None = None
