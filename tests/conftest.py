import pytest

from app.core.config import settings


@pytest.fixture(autouse=True)
def _auditoria_isolada(tmp_path, monkeypatch):
    """Nenhum teste escreve na auditoria real (data/audit.jsonl)."""
    monkeypatch.setattr(settings, "audit_path", str(tmp_path / "audit.jsonl"))


@pytest.fixture(autouse=True)
def _modo_sono_isolado(tmp_path, monkeypatch):
    """O estado do modo sono de teste nunca toca o arquivo real (data/sleep_mode.json)."""
    monkeypatch.setattr(settings, "sleep_state_path", str(tmp_path / "sleep_mode.json"))
