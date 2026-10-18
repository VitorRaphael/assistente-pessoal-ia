import asyncio
import json

import pytest

from app.services.skills import sites as sites_mod
from app.services.skills import sysinfo as sys_mod
from app.services.skills.base import SkillError
from app.services.skills.sexta_feira import sexta_feira
from app.services.skills.sites import SitesService, load_sites
from app.services.skills.sysinfo import SysInfo, assess, parse_status, summarize


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def opened(monkeypatch):
    urls, remote = [], []

    async def fake_open(url, browser=None):
        urls.append(url)
        return url

    async def fake_notebook(*parts):
        remote.append(" ".join(parts))
        return "ok"

    monkeypatch.setattr(sites_mod.system, "open_url", fake_open)
    monkeypatch.setattr("app.services.skills.sexta_feira.sexta_feira._notebook", fake_notebook)
    monkeypatch.setattr(sites_mod, "USER_SITES", sites_mod.Path("/nao/existe.json"))
    return urls, remote


def test_atalhos_abrem_a_url_da_tabela(opened):
    urls, _ = opened
    out = run(SitesService().open("Gmail 2"))
    assert urls == ["https://mail.google.com/mail/u/1/"] and out["site"] == "gmail-2" and out["target"] == "pc"
    run(SitesService().open("youtube-renato-cariani"))
    assert urls[-1] == "https://www.youtube.com/@renatocariani"


def test_no_notebook_so_pede_o_nome_fixo_ao_script(opened):
    urls, remote = opened
    run(SitesService().open("whatsapp", "notebook"))
    assert remote == ["open site whatsapp firefox"] and urls == []   # Firefox é o padrão; o notebook tem o Chrome como navegador do sistema
    run(SitesService().open("whatsapp", "notebook", "chrome"))
    assert remote[-1] == "open site whatsapp chrome"
    with pytest.raises(SkillError):
        run(SitesService().open("whatsapp", "notebook", "netscape"))


@pytest.mark.parametrize("site", ["https://evil.com", "rm -rf /", "", "gmail-3"])
def test_site_desconhecido_e_recusado(opened, site):
    with pytest.raises(SkillError):
        run(SitesService().open(site))


def test_destino_invalido(opened):
    with pytest.raises(SkillError, match="não suporta"):
        run(SitesService().open("youtube", "tablet"))


def test_sites_do_usuario_validos_entram_e_invalidos_sao_ignorados(tmp_path):
    f = tmp_path / "sites.json"
    f.write_text(json.dumps({"Meu Blog": {"url": "meublog.com", "label": "Meu blog"},
                             "ruim": {"url": "javascript:alert(1)"}, "sem-url": {}}))
    sites = load_sites(f)
    assert sites["meu-blog"] == ("https://meublog.com", "Meu blog")
    assert "ruim" not in sites and "sem-url" not in sites and "youtube" in sites
    f.write_text("não é json")
    assert "youtube" in load_sites(f)


def test_site_so_do_usuario_nao_abre_no_notebook(opened, tmp_path, monkeypatch):
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"blog": {"url": "https://blog.com"}}))
    monkeypatch.setattr(sites_mod, "USER_SITES", f)
    with pytest.raises(SkillError, match="só está disponível no PC"):
        run(SitesService().open("blog", "notebook"))


def test_lista_do_script_bate_com_a_do_python():
    """O script do notebook tem a própria lista fixa: tem que ser a mesma."""
    script = (sites_mod.Path(__file__).resolve().parents[1] / "scripts" / "sexta-feira").read_text()
    for name, (url, _) in sites_mod.SITES.items():
        assert f'[{name}]="{url}"' in script


STATUS = """host=x
uptime_s=100
load1=0.5
load5=0.4
cpus=8
mem_total_mb=16000
mem_avail_mb=8000
swap_used_mb=0
disk_total_gb=500
disk_used_gb=50
disk_used_pct=10
temp_max_c=50
battery_pct=80
battery_status=Discharging
lixo sem igual
mem_avail_mb_x=abc
"""


def test_parse_status_tipa_e_ignora_lixo():
    d = parse_status(STATUS)
    assert d["cpus"] == 8 and d["load1"] == 0.5 and d["battery_status"] == "Discharging" and "lixo sem igual" not in d
    assert parse_status("mem_total_mb=abc")  == {}


def test_assess_so_avisa_quando_ha_motivo():
    assert assess(parse_status(STATUS)) == []
    ruim = parse_status(STATUS.replace("mem_avail_mb=8000", "mem_avail_mb=500").replace("temp_max_c=50", "temp_max_c=92")
                        .replace("disk_used_pct=10", "disk_used_pct=95").replace("battery_pct=80", "battery_pct=10").replace("load5=0.4", "load5=20"))
    avisos = " | ".join(assess(ruim))
    for palavra in ("memória", "disco", "temperatura", "bateria", "CPU"):
        assert palavra in avisos
    carregando = parse_status(STATUS.replace("battery_pct=80", "battery_pct=10").replace("Discharging", "Charging"))
    assert not any("bateria" in w for w in assess(carregando))


def test_summarize_tem_os_numeros():
    s = summarize("notebook", parse_status(STATUS))
    assert "notebook" in s and "8000 MB" in s and "10% usado" in s and "80%" in s


def test_report_junta_pc_notebook_e_saude(monkeypatch):
    async def local(*parts):
        return STATUS

    async def notebook(*parts):
        raise SkillError("Notebook não respondeu")

    async def states(unit):
        return "active" if unit != "openrgb" else "failed"

    async def ollama():
        return {"ok": True, "loaded": ["qwen2.5:7b"]}

    monkeypatch.setattr(sexta_feira, "_local", local)
    monkeypatch.setattr(sexta_feira, "_notebook", notebook)
    monkeypatch.setattr(sys_mod, "_systemd_active", states)
    monkeypatch.setattr(sys_mod, "_ollama_state", ollama)
    rep = run(SysInfo().report("todos"))
    assert rep["pc"]["ok"] and rep["notebook"]["ok"] is False and "não respondeu" in rep["notebook"]["error"]
    assert rep["jarvis"]["problems"] == ["serviço openrgb está failed"]
    with pytest.raises(SkillError):
        run(SysInfo().report("tablet"))


def test_summarize_aguenta_saida_truncada():
    assert "memória" in summarize("notebook", {"mem_total_mb": 100})  # script antigo/truncado: sem KeyError
