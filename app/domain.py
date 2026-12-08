"""Contract lifecycle and independent archive-state rules."""
from dataclasses import dataclass


class DomainError(ValueError):
    pass


@dataclass(frozen=True)
class Contract:
    id: int
    company_id: str
    contract_number: str
    title: str
    status: str
    current_version: int
    approved_version: int | None
    created_at: str | None = None
    archive_status: str = "active"


def transition(contract: Contract, target: str) -> tuple[str, int | None]:
    """Change the business lifecycle without changing the separate archive state."""
    if contract.archive_status == "archived" or contract.status == "archived":
        raise DomainError("قرارداد بایگانی‌شده قابل تغییر در چرخه جاری نیست")
    allowed = {
        "draft": {"review"},
        "review": {"draft"},
        "approved": set(),
    }
    if target not in allowed.get(contract.status, set()):
        raise DomainError(f"انتقال از {contract.status} به {target} مجاز نیست")
    return target, contract.approved_version


def archive_contract(contract: Contract) -> str:
    """Archive only an approved current version; do not overwrite lifecycle status."""
    if contract.archive_status == "archived" or contract.status == "archived":
        raise DomainError("قرارداد قبلاً بایگانی شده است")
    if contract.status != "approved" or contract.approved_version != contract.current_version:
        raise DomainError("بایگانی فقط پس از تکمیل تأییدهای نسخه جاری مجاز است")
    return "archived"
