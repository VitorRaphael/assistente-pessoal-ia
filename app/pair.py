"""Pareamento de aparelhos (rodar NO PC):  python -m app.pair --nome celular | --listar | --revogar ID | --local

Gera um código de uso único (10 min) e mostra o link + QR. Abra o link UMA vez no aparelho; depois ele renova o acesso sozinho."""
import argparse
import sys

import segno

from app.core.config import settings
from app.core.deviceauth import device_auth


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nome", help="nome do aparelho (ex.: celular, tablet, notebook)")
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--revogar", metavar="ID")
    ap.add_argument("--local", action="store_true", help="imprime o segredo local (para scripts que rodam neste PC)")
    a = ap.parse_args()
    if a.local:
        print(device_auth.local_token())
    elif a.listar:
        for d in device_auth.devices():
            print(f"{d['id']}  {d['name']:<14} {'REVOGADO' if d['revoked'] else 'ativo'}")
    elif a.revogar:
        print("revogado" if device_auth.revoke(a.revogar) else "aparelho não encontrado")
    elif a.nome:
        url = f"{settings.public_url.rstrip('/')}/#pair={device_auth.create_pairing_code(a.nome)}"
        print(f"\nAbra este link no aparelho '{a.nome}' (vale 10 min, uso único):\n\n  {url}\n")
        segno.make(url, error="m").terminal(compact=True)
    else:
        ap.print_help()
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
