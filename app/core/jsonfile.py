"""Leitura e escrita atômica de arquivos JSON de estado (um só lugar para o padrão que estava copiado em 6 módulos).

A escrita vai para um arquivo temporário ÚNICO (pid + aleatório) e `replace`: se o processo cair no meio, o arquivo velho continua inteiro,
e duas escritas simultâneas não se pisam (com um nome fixo `.tmp`, uma delas falhava no `replace`). `private=True` cria com 0600.
"""
import json
import os
import secrets
from pathlib import Path


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def write_json(path, data, private: bool = True, **dumps) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{secrets.token_hex(3)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600 if private else 0o644)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, ensure_ascii=False, **dumps)
        tmp.replace(p)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
