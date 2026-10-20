"""Agenda (somente leitura) pelo endereço secreto iCal do Google Agenda: sem OAuth, sem senha, nada é escrito.

O usuário cola o endereço em `JARVIS_CALENDAR_ICS_URL` (Google Agenda > Configurações da agenda > "Endereço secreto no formato iCal").
Repetições: DAILY/WEEKLY(BYDAY)/MONTHLY/YEARLY simples (INTERVAL, COUNT, UNTIL, EXDATE); regras mais complexas aparecem só na data inicial.
Os títulos vêm de fora (convites de terceiros): o agente trata o resultado como dado não confiável (sem ações no mesmo turno).
"""
import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx

from app.core.config import settings
from app.services.skills.base import SkillError

TZ = ZoneInfo("America/Sao_Paulo")
_DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
MAX_EVENTS = 25


def _unfold(text: str) -> list[str]:
    out: list[str] = []
    for ln in text.replace("\r\n", "\n").split("\n"):
        if ln[:1] in (" ", "\t") and out:
            out[-1] += ln[1:]
        else:
            out.append(ln)
    return out


def _when(name_params: str, value: str) -> tuple[datetime, bool]:
    """(momento em America/Sao_Paulo, dia_inteiro)."""
    params = dict(p.split("=", 1) for p in name_params.split(";")[1:] if "=" in p)
    if params.get("VALUE") == "DATE" or (len(value) == 8 and value.isdigit()):
        return datetime.strptime(value[:8], "%Y%m%d").replace(tzinfo=TZ), True
    if value.endswith("Z"):
        return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(TZ), False
    zone = TZ
    if params.get("TZID"):
        try:
            zone = ZoneInfo(params["TZID"])
        except Exception:
            zone = TZ
    return datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=zone).astimezone(TZ), False


def _events(text: str) -> list[dict]:
    events, cur = [], None
    for ln in _unfold(text):
        if ln == "BEGIN:VEVENT":
            cur = {"ex": []}
        elif ln == "END:VEVENT" and cur is not None:
            if "start" in cur:
                events.append(cur)
            cur = None
        elif cur is not None and ":" in ln:
            name, value = ln.split(":", 1)
            key = name.split(";")[0].upper()
            if key == "DTSTART":
                cur["start"], cur["all_day"] = _when(name, value)
            elif key == "DTEND":
                cur["end"], _ = _when(name, value)
            elif key == "SUMMARY":
                cur["title"] = value.replace("\\,", ",").replace("\;", ";").replace("\\n", " ").strip()
            elif key == "LOCATION":
                cur["where"] = value.replace("\\,", ",").strip()
            elif key == "RRULE":
                cur["rrule"] = dict(p.split("=", 1) for p in value.split(";") if "=" in p)
            elif key == "EXDATE":
                cur["ex"] += [_when(name, v)[0] for v in value.split(",") if v]
            elif key == "STATUS" and value.upper() == "CANCELLED":
                cur["cancelled"] = True
    return [e for e in events if not e.get("cancelled")]


def _occurrences(ev: dict, lo: datetime, hi: datetime):
    start = ev["start"]
    dur = (ev["end"] - start) if "end" in ev else timedelta(0)
    rule = ev.get("rrule")
    if not rule:
        if lo <= start + dur and start < hi:
            yield start
        return
    freq, step = rule.get("FREQ"), int(rule.get("INTERVAL", 1) or 1)
    until = _when("X", rule["UNTIL"])[0] if rule.get("UNTIL") else None
    count, n, cur = int(rule["COUNT"]) if rule.get("COUNT") else None, 0, start
    wd = [_DAYS[d[-2:]] for d in rule.get("BYDAY", "").split(",") if d[-2:] in _DAYS] if freq == "WEEKLY" else []
    for _ in range(4000):
        cands = [cur]
        if freq == "WEEKLY" and wd:
            monday = cur - timedelta(days=cur.weekday())
            cands = sorted(monday + timedelta(days=d) for d in wd)
            cands = [c.replace(hour=start.hour, minute=start.minute, second=start.second) for c in cands if c >= start]
        for c in cands:
            if until and c > until or (count and n >= count) or c >= hi:
                return
            n += 1
            if c + dur >= lo and c not in ev["ex"]:
                yield c
        if freq == "DAILY":
            cur += timedelta(days=step)
        elif freq == "WEEKLY":
            cur += timedelta(weeks=step)
        elif freq == "MONTHLY":
            m = cur.month - 1 + step
            try:
                cur = cur.replace(year=cur.year + m // 12, month=m % 12 + 1)
            except ValueError:
                cur = cur.replace(year=cur.year + m // 12, month=m % 12 + 1, day=28)
        elif freq == "YEARLY":
            cur = cur.replace(year=cur.year + step)
        else:
            return


def upcoming(text: str, lo: datetime, hi: datetime) -> list[dict]:
    found = []
    for ev in _events(text):
        for occ in _occurrences(ev, lo, hi):
            found.append({"quando": "dia inteiro, " + occ.strftime("%d/%m") if ev["all_day"] else occ.strftime("%d/%m %H:%M"),
                          "titulo": ev.get("title") or "(sem título)", **({"local": ev["where"]} if ev.get("where") else {}), "_k": occ})
    found.sort(key=lambda e: e["_k"])
    for e in found:
        del e["_k"]
    return found[:MAX_EVENTS]


async def agenda(dias: int = 1) -> dict:
    if not settings.calendar_ics_url:
        raise SkillError("A agenda ainda não está ligada: cole o endereço secreto iCal do Google Agenda em JARVIS_CALENDAR_ICS_URL no .env.")
    dias = max(1, min(int(dias), 31))
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
            r = await c.get(settings.calendar_ics_url)
            r.raise_for_status()
    except httpx.HTTPError as exc:
        raise SkillError(f"Não consegui ler a agenda ({type(exc).__name__}).") from None   # sem a URL na mensagem: ela é um segredo
    now = datetime.now(TZ)
    lo = now.replace(hour=0, minute=0, second=0, microsecond=0)
    ev = upcoming(r.text, lo, lo + timedelta(days=dias))
    return {"ok": True, "dias": dias, "eventos": ev, "total": len(ev)}
