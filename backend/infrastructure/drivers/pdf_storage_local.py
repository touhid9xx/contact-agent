"""Local PDF storage: ./data/raw/{contract_id}/{sha256}.pdf (hash-addressed)."""

from pathlib import Path
from uuid import UUID

from backend.domain.value_objects import TenantId


class LocalPdfStorage:
    def __init__(self, base_dir: str) -> None:
        self._base_dir = Path(base_dir)

    def save(self, *, tenant_id: TenantId, contract_id: UUID, sha256: str, content: bytes) -> str:
        directory = self._base_dir / "raw" / str(contract_id)
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"{sha256}.pdf"
        path.write_bytes(content)
        return str(path)
