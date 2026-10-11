"""Autoconsciência: estado do PC e do notebook (carga, memória, disco, temperatura, bateria) e saúde do próprio Jarvis.

Somente leitura. As métricas vêm do `scripts/sexta-feira system status` (o mesmo script roda no PC e, por SSH com
comando forçado, no notebook), então há uma única implementação. Nada aqui altera a máquina.
"""
import asyncio
import logging
import shutil

import httpx

from app.core.config import settings
from app.services.skills.base import SkillError
from app.services.skills.sexta_feira import sexta_feira

log = logging.getLogger(__name__)

SERVICES = ("jarvis", "ollama", "openrgb")  # unidades systemd de usuário do Jarvis
THRESHOLDS = {"mem_avail_pct": 10, "disk_used_pct": 90, "temp_max_c": 85, "battery_pct": 20, "load_per_cpu": 1.5}
INTS = {"uptime_s", "cpus", "mem_total_mb", "mem_avail_mb", "swap_used_mb", "disk_total_gb", "disk_used_gb",
        "disk_used_pct", "temp_max_c", "battery_pct", "ac_online"}
FLOATS = {"load1", "load5"}


def parse_status(text: str) -> dict:
    """Linhas `chave=valor` do script -> dict tipado. Linha malformada ou valor não numérico é ignorado."""
    data: dict = {}
    for line in text.splitlines():
        key, sep, value = line.strip().partition("=")
        if not sep or not key:
            continue
        try:
            data[key] = int(value) if key in INTS else float(value) if key in FLOATS else value
        except ValueError:
            continue
    return data


def assess(data: dict) -> list[str]:
    """Avisos legíveis quando algo pede atenção. Lista vazia = tudo bem."""
    warnings: list[str] = []
    total, avail = data.get("mem_total_mb"), data.get("mem_avail_mb")
    if total and avail is not None and avail * 100 / total < THRESHOLDS["mem_avail_pct"]:
        warnings.append(f"pouca memória livre ({avail} MB de {total} MB)")
    if data.get("disk_used_pct", 0) >= THRESHOLDS["disk_used_pct"]:
        warnings.append(f"disco quase cheio ({data['disk_used_pct']}% usado)")
    if data.get("temp_max_c", 0) >= THRESHOLDS["temp_max_c"]:
        warnings.append(f"temperatura alta ({data['temp_max_c']} °C)")
    cpus = data.get("cpus") or 1
    if data.get("load5", 0) / cpus >= THRESHOLDS["load_per_cpu"]:
        warnings.append(f"CPU sobrecarregada (carga {data['load5']} em {cpus} núcleos)")
    pct = data.get("battery_pct")
    if pct is not None and pct <= THRESHOLDS["battery_pct"] and data.get("battery_status") != "Charging":
        warnings.append(f"bateria baixa ({pct}%) e fora da tomada")
    return warnings


def summarize(name: str, data: dict) -> str:
    """Uma frase com os números principais, para o LLM ou o roteador responderem sem inventar."""
    parts = [f"{name}: carga {data.get('load1', '?')} em {data.get('cpus', '?')} núcleos"]
    if "mem_total_mb" in data:
        parts.append(f"memória {data.get('mem_avail_mb', '?')} MB livres de {data['mem_total_mb']} MB")
    if "disk_used_pct" in data:
        parts.append(f"disco {data['disk_used_pct']}% usado")
    if "temp_max_c" in data:
        parts.append(f"temperatura {data['temp_max_c']} °C")
    if "battery_pct" in data:
        parts.append(f"bateria {data['battery_pct']}% ({data.get('battery_status', '?')})")
    return ", ".join(parts)


async def _systemd_active(unit: str) -> str:
    if shutil.which("systemctl") is None:
        return "desconhecido"
    try:
        proc = await asyncio.create_subprocess_exec(
            "systemctl", "--user", "is-active", unit, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=4.0)
    except OSError:
        return "desconhecido"
    except TimeoutError:
        proc.kill()
        await proc.wait()  # sem isso o processo morto vira zumbi
        return "desconhecido"
    return out.decode().strip() or "desconhecido"


async def _ollama_state() -> dict:
    try:
        async with httpx.AsyncClient(base_url=settings.ollama_url, timeout=3.0) as client:
            r = await client.get("/api/ps")
            r.raise_for_status()
            return {"ok": True, "loaded": [m.get("name") for m in r.json().get("models", [])]}
    except (httpx.HTTPError, ValueError) as exc:
        return {"ok": False, "error": str(exc) or exc.__class__.__name__}


class SysInfo:
    async def machine(self, target: str) -> dict:
        try:
            raw = await (sexta_feira._local if target == "pc" else sexta_feira._notebook)("system", "status")
        except SkillError as exc:
            return {"ok": False, "error": str(exc)}
        data = parse_status(raw)
        return {"ok": True, "data": data, "warnings": assess(data), "summary": summarize(target, data)}

    async def health(self) -> dict:
        """O Jarvis olhando para si: serviços, modelo carregado e alcance do notebook."""
        states = await asyncio.gather(*(_systemd_active(u) for u in SERVICES))
        services = dict(zip(SERVICES, states))
        ollama = await _ollama_state()
        problems = [f"serviço {u} está {s}" for u, s in services.items() if s not in ("active", "desconhecido")]
        if not ollama["ok"]:
            problems.append("Ollama não respondeu")
        return {"services": services, "ollama": ollama, "problems": problems}

    async def report(self, target: str = "todos") -> dict:
        target = (target or "todos").lower().strip()
        if target not in ("pc", "notebook", "todos"):
            raise SkillError(f"Alvo inválido: {target!r}. Use: pc, notebook ou todos")
        names = ("pc", "notebook") if target == "todos" else (target,)
        results = await asyncio.gather(*(self.machine(n) for n in names))
        out: dict = dict(zip(names, results))
        if "pc" in names:
            out["jarvis"] = await self.health()
        return out


sysinfo = SysInfo()
