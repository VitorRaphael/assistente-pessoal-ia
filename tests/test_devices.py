"""Registro de aparelhos: aliases, hierarquia de confiança e capacidades."""
import asyncio
import pytest

from app.services.devices import ANDROID, FILES, SITES, STATUS, Trust, devices
from app.services.skills.base import SkillError


def test_aliases_resolvem_para_o_id():
    assert devices.get("Computador").id == "pc"
    assert devices.get("Laptop").id == "notebook"
    assert devices.get("Tab S10").id == "tablet"
    assert devices.get("Telefone").id == "phone"
    with pytest.raises(SkillError):
        devices.get("geladeira")


def test_hierarquia_pc_notebook_tablet_telefone():
    assert [d.id for d in devices.all()] == ["pc", "notebook", "tablet", "phone"]
    assert devices.get("pc").trust == Trust.PC > devices.get("phone").trust


def test_quem_pede_nao_manda_em_quem_e_mais_confiavel():
    assert devices.can_request("pc", "notebook")
    assert devices.can_request("notebook", "notebook")
    assert not devices.can_request("phone", "pc")
    assert not devices.can_request("tablet", "notebook")


def test_capacidades_e_alvo():
    assert devices.with_capability(FILES) == ["pc", "notebook"]
    assert devices.with_capability(SITES) == ["pc", "notebook"]
    assert devices.with_capability(STATUS) == ["pc", "notebook"]
    assert devices.with_capability(ANDROID) == ["notebook"]
    assert devices.target("laptop", FILES).id == "notebook"
    with pytest.raises(SkillError, match="não suporta"):
        devices.target("celular", FILES)



def test_run_recusa_aparelho_sem_script():
    with pytest.raises(SkillError, match="script restrito"):
        asyncio.run(devices.run(devices.get("tablet"), "files", "list", "x"))
