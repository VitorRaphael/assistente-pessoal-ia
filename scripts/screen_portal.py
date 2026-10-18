#!/usr/bin/python3
"""Captura UMA imagem da tela do PC pelo portal ScreenCast (Wayland/GNOME).

Roda com o python do SISTEMA (precisa de `gi`, que o venv não tem).
Uso: screen_portal.py SAIDA.jpg TOKEN.json [LARGURA_MAX]

- Na primeira vez o GNOME mostra um diálogo NA TELA DO PC; depois de autorizado,
  o portal devolve um `restore_token` (guardado em TOKEN.json, 0600) e as próximas
  capturas não pedem nada.
- A sessão é aberta, usada para 1 quadro e fechada: o indicador de
  compartilhamento do GNOME só aparece durante a captura (transparente).
- Saída: uma linha JSON no stdout. Código 0 = ok.
"""
import json
import os
import subprocess
import sys

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

PORTAL = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
SC = "org.freedesktop.portal.ScreenCast"
REQ = "org.freedesktop.portal.Request"
DIALOG_TIMEOUT = 120  # o usuário precisa clicar na 1ª vez
FRAME_TIMEOUT = 10  # só um quadro: o GNOME entrega quadros por mudança na tela; pedir 2 numa tela parada espera os 10 s inteiros


def out(**kw):
    print(json.dumps(kw, ensure_ascii=False))


def main() -> int:
    if len(sys.argv) < 3:
        out(ok=False, erro="uso: screen_portal.py SAIDA.jpg TOKEN.json [LARGURA]")
        return 2
    dest, token_path = sys.argv[1], sys.argv[2]
    max_w = int(sys.argv[3]) if len(sys.argv) > 3 else 1280

    try:
        with open(token_path) as f:
            restore = json.load(f).get("restore_token")
    except (OSError, ValueError):
        restore = None

    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    sender = bus.get_unique_name().lstrip(":").replace(".", "_")
    loop = GLib.MainLoop()
    counter = [0]

    def call_request(method, params_fn, timeout_s):
        """Chama um método do portal que responde via sinal Request.Response."""
        counter[0] += 1
        token = f"jarvis{os.getpid()}_{counter[0]}"
        result = {}
        req_path = f"/org/freedesktop/portal/desktop/request/{sender}/{token}"

        def on_resp(_c, _s, _p, _i, _sig, params):
            result["code"], result["data"] = params.unpack()
            loop.quit()

        sub = bus.signal_subscribe(PORTAL, REQ, "Response", req_path, None,
                                   Gio.DBusSignalFlags.NONE, on_resp)
        params_fn(token)
        timer = GLib.timeout_add_seconds(timeout_s, lambda: (result.setdefault("timeout", True), loop.quit(), False)[2])
        loop.run()
        GLib.source_remove(timer) if "timeout" not in result else None
        bus.signal_unsubscribe(sub)
        return result

    def portal_call(method, variant, fd_list=False):
        return bus.call_sync(PORTAL, PATH, SC, method, variant, None,
                             Gio.DBusCallFlags.NONE, 5000, None)

    session = {}

    # 1) CreateSession
    def create(token):
        opts = {"handle_token": GLib.Variant("s", token),
                "session_handle_token": GLib.Variant("s", f"s{token}")}
        portal_call("CreateSession", GLib.Variant("(a{sv})", (opts,)))
    r = call_request("CreateSession", create, 10)
    if r.get("code") != 0:
        out(ok=False, erro="portal recusou CreateSession")
        return 3
    handle = r["data"]["session_handle"]

    def close():
        try:
            bus.call_sync(PORTAL, handle, "org.freedesktop.portal.Session", "Close",
                          None, None, Gio.DBusCallFlags.NONE, 2000, None)
        except GLib.Error:
            pass

    # 2) SelectSources (monitor inteiro, cursor embutido, lembrar a permissão)
    def select(token):
        opts = {"handle_token": GLib.Variant("s", token),
                "types": GLib.Variant("u", 1),
                "multiple": GLib.Variant("b", False),
                "cursor_mode": GLib.Variant("u", 2),
                "persist_mode": GLib.Variant("u", 2)}
        if restore:
            opts["restore_token"] = GLib.Variant("s", restore)
        portal_call("SelectSources", GLib.Variant("(oa{sv})", (handle, opts)))
    r = call_request("SelectSources", select, 10)
    if r.get("code") != 0:
        close()
        out(ok=False, erro="portal recusou SelectSources")
        return 3

    # 3) Start (aqui aparece o diálogo na 1ª vez)
    def start(token):
        opts = {"handle_token": GLib.Variant("s", token)}
        portal_call("Start", GLib.Variant("(osa{sv})", (handle, "", opts)))
    r = call_request("Start", start, DIALOG_TIMEOUT)
    if r.get("timeout"):
        close()
        out(ok=False, erro="sem autorização na tela do PC (tempo esgotado)", precisa_autorizar=True)
        return 4
    if r.get("code") != 0:
        close()
        out(ok=False, erro="autorização negada ou cancelada na tela do PC", precisa_autorizar=True)
        return 4
    data = r["data"]
    streams = data.get("streams") or []
    if not streams:
        close()
        out(ok=False, erro="o portal não devolveu nenhuma tela")
        return 5
    node = streams[0][0]
    # Mantém a proporção do monitor: fixa largura E altura (só a largura deforma a imagem).
    size = (streams[0][1] or {}).get("size")
    if size and size[0] > 0 and size[1] > 0:
        out_w = min(max_w, size[0])
        out_h = max(2, round(out_w * size[1] / size[0] / 2) * 2)
        caps = f"video/x-raw,width={out_w},height={out_h}"
    else:
        caps = f"video/x-raw,width={max_w}"
    new_token = data.get("restore_token")
    if new_token:
        fd_ = os.open(token_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd_, "w") as f:
            json.dump({"restore_token": new_token}, f)

    # 4) Remote PipeWire + 1 quadro
    fd = None
    err_remote = "sem resposta"
    # Normalmente responde em <0,2 s; às vezes o portal "engole" a 1ª chamada. Esperar pouco e tentar de novo é bem mais
    # rápido que esperar 10 s (medido: 1ª tentativa sem resposta ~1 em 3 capturas; a seguinte responde na hora).
    for wait_ms in (2000, 2000, 4000, 10000):
        try:
            res, fds = bus.call_with_unix_fd_list_sync(
                PORTAL, PATH, SC, "OpenPipeWireRemote",
                GLib.Variant("(oa{sv})", (handle, {})), None,
                Gio.DBusCallFlags.NONE, wait_ms, None, None)
            fd = fds.get(res.unpack()[0])
            break
        except GLib.Error as e:
            err_remote = e.message
    if fd is None:
        close()
        out(ok=False, erro=f"o portal não abriu o fluxo de vídeo: {err_remote}")
        return 6
    tmp = dest + ".part"
    # I420 antes do jpegenc: sem isso ele recebe BGRx e codifica em 4:4:4 (medido: 297 KB -> 101 KB por quadro, mesmo tempo)
    cmd = ["gst-launch-1.0", "-q", "pipewiresrc", f"fd={fd}", f"path={node}",
           "num-buffers=1", "!", "videoconvert", "!", "videoscale", "!",
           caps + ",format=I420", "!", "jpegenc", "quality=50", "!",
           "multifilesink", f"location={tmp}", "max-files=1"]
    try:
        proc = subprocess.run(cmd, pass_fds=(fd,), timeout=FRAME_TIMEOUT,
                              capture_output=True, text=True)
        err = proc.stderr.strip()[-300:]
    except subprocess.TimeoutExpired:
        err = "tempo esgotado esperando o quadro"
    finally:
        os.close(fd)
        close()
    if os.path.exists(tmp) and os.path.getsize(tmp) > 0:
        os.chmod(tmp, 0o600)
        os.replace(tmp, dest)
        out(ok=True, bytes=os.path.getsize(dest))
        return 0
    out(ok=False, erro=err or "nenhum quadro capturado")
    return 6


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GLib.Error as exc:  # erro do D-Bus/portal: devolve JSON legível em vez de um traceback
        out(ok=False, erro=f"falha no portal: {exc.message}")
        sys.exit(7)
