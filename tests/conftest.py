import pytest

from app.core.config import settings


@pytest.fixture(autouse=True)
def _auditoria_isolada(tmp_path, monkeypatch):
    """Nenhum teste escreve na auditoria real (data/audit.jsonl)."""
    monkeypatch.setattr(settings, "audit_path", str(tmp_path / "audit.jsonl"))
