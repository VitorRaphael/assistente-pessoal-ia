import os

os.environ.setdefault("JARVIS_ENV_FILE", "")  # os testes não herdam o .env real (voz, PIN, domínio...); vale antes de importar as settings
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


@pytest.fixture(autouse=True)
def _ambiente_grafico_falso(monkeypatch):
    """`graphical_env` não consulta o systemd de verdade nos testes (e não conflita com o Popen falso)."""
    from app.services.skills import base

    monkeypatch.setattr(base, "_systemd_environment", lambda: "WAYLAND_DISPLAY=wayland-teste\nIGNORADA=x\n")


@pytest.fixture(autouse=True)
def _delegacoes_isoladas(tmp_path, monkeypatch):
    """Nenhum teste escreve no registro real de delegações (data/delegations.jsonl)."""
    monkeypatch.setattr(settings, "delegation_path", str(tmp_path / "delegations.jsonl"))


@pytest.fixture(autouse=True)
def _historico_isolado(tmp_path, monkeypatch):
    """Nenhum teste escreve no histórico real de conversas (data/history.db)."""
    monkeypatch.setattr(settings, "history_db_path", str(tmp_path / "history.db"))


@pytest.fixture(autouse=True)
def _sem_exigencia_de_pareamento(monkeypatch):
    """O .env real liga JARVIS_AUTH_ENFORCE; os testes de rota não carregam credencial de aparelho (deviceauth tem testes próprios)."""
    monkeypatch.setattr(settings, "auth_enforce", False)


@pytest.fixture(autouse=True)
def _digitais_isoladas(tmp_path, monkeypatch):
    """Nunca lê as digitais reais (data/passkeys.json) e começa com todas as conversas travadas."""
    from app.core.passkey import unlocks
    monkeypatch.setattr(settings, "passkey_path", str(tmp_path / "passkeys.json"))
    unlocks.lock_all()


@pytest.fixture(autouse=True)
def _push_isolado(tmp_path, monkeypatch):
    """Sem inscrições nem chaves reais: nenhum teste envia aviso de verdade."""
    monkeypatch.setattr(settings, "push_enabled", True)   # o padrão é desligado (decisão do usuário); os testes exercitam o mecanismo
    monkeypatch.setattr(settings, "push_subs_path", str(tmp_path / "push_subs.json"))
    monkeypatch.setattr(settings, "push_vapid_path", str(tmp_path / "vapid.pem"))


@pytest.fixture(autouse=True)
def _sem_esperas_reais(monkeypatch):
    """Esperas de produção (ociosidade do resumo, pausa de nova tentativa do SSH) valem 0 nos testes."""
    from app.services import assistant as assistant_mod
    from app.services.skills import sexta_feira as sf
    monkeypatch.setattr(assistant_mod, "SUMMARY_IDLE_SECONDS", 0.0)
    monkeypatch.setattr(sf, "RETRY_PAUSE", 0)


@pytest.fixture(autouse=True)
def _sem_avisos_reais_na_tela(monkeypatch):
    """Nenhum teste dispara notify-send de verdade no PC nem no notebook (a rota /screens/on avisa as máquinas)."""
    monkeypatch.setattr(settings, "screen_notify", False)


@pytest.fixture(autouse=True)
def _sem_precarga_de_voz(monkeypatch):
    """Os testes não carregam Whisper/Piper ao subir o app."""
    monkeypatch.setattr(settings, "voice_preload", False)


@pytest.fixture(autouse=True)
def _gemini_sem_estado_real(tmp_path, monkeypatch):
    """Bloqueio e cache do Gemini vão para tmp_path (um teste nunca bloqueia nem alimenta o Gemini de verdade)."""
    monkeypatch.setattr(settings, "gemini_state_path", str(tmp_path / "gemini_state.json"))
    monkeypatch.setattr(settings, "gemini_cache_path", str(tmp_path / "gemini_cache.json"))


@pytest.fixture(autouse=True)
def _perfil_isolado(tmp_path, monkeypatch):
    """Nenhum teste lê ou escreve o perfil real do usuário (Sobre Mim/*.md)."""
    monkeypatch.setattr(settings, "profile_dir", str(tmp_path / "perfil"))


@pytest.fixture(autouse=True)
def _sem_recibo(monkeypatch):
    """Os testes de texto exato não esperam o recibo; os de honestidade o religam (tests/test_honestidade.py)."""
    from app.services import agent as agent_mod

    monkeypatch.setattr(agent_mod, "SHOW_RECEIPT", False)
