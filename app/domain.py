"""Contract domain rules. Archive is allowed only after current-version approval."""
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


def transition(contract: Contract, target: str) -> tuple[str, int | None]:
    allowed = {
        "draft": {"review"},
        "review": {"draft"},
        "approved": {"archived"},
        "archived": set(),
    }
    if target not in allowed.get(contract.status, set()):
        raise DomainError(f"انتقال از {contract.status} به {target} مجاز نیست")
    if target == "approved":
        return target, contract.current_version
    if target == "archived" and contract.approved_version != contract.current_version:
        raise DomainError("بایگانی فقط پس از تأیید نسخه جاری مجاز است")
    return target, contract.approved_version
