#!/usr/bin/python3
"""Capturador PERSISTENTE da tela do PC (portal ScreenCast + PipeWire), para a Supervisão.

Roda com o python do SISTEMA (precisa de `gi`; o Pillow do sistema codifica o JPEG).
Uso: screen_stream.py TOKEN.json [LARGURA_MAX] [FPS_MAX]

Diferente de screen_portal.py (1 processo + 1 sessão do portal POR QUADRO), este abre a sessão
uma vez e mantém um pipeline vivo que guarda só o ÚLTIMO quadro, já reduzido; o JPEG só é feito
quando o Jarvis pede. O mutter só manda quadro quando a tela muda e no máximo FPS_MAX por segundo
(max-framerate negociado no PipeWire): tela parada = custo ~zero.

Protocolo (stdin/stdout, um pedido por vez):
  1ª linha do stdout: JSON {"ok": true, "size": [w, h]} ou {"ok": false, "erro": "...", "precisa_autorizar": bool}
  pedido:   FRAME <seq_que_o_jarvis_ja_tem> <espera_ms> <largura> <qualidade>\n
  resposta: OK <seq> <n_bytes>\n<n bytes de JPEG>   |   SAME <seq>\n   |   ERR <motivo>\n (e sai)
EOF no stdin = fechar a sessão (o indicador de compartilhamento do GNOME some) e sair.
A imagem nunca vai para o disco.
"""
import hashlib
import io
import json
import os
import sys
import threading

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
gi.require_version("Gst", "1.0")
from gi.repository import Gio, GLib, Gst  # noqa: E402

try:
    from PIL import Image
except ImportError:  # sem Pillow: o próprio pipeline codifica (largura fixa)
    Image = None

PORTAL = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
SC = "org.freedesktop.portal.ScreenCast"
REQ = "org.freedesktop.portal.Request"
DIALOG_TIMEOUT = 120  # 1ª vez: o usuário precisa clicar em Compartilhar NA TELA DO PC
FIRST_FRAME_TIMEOUT = 10


def emit(obj) -> None:
    sys.stdout.buffer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode())
    sys.stdout.buffer.flush()


class Portal:
    def __init__(self, token_path: str):
        self.token_path = token_path
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.sender = self.bus.get_unique_name().lstrip(":").replace(".", "_")
        self.loop = GLib.MainLoop()
        self.n = 0
        self.handle = None

    def _request(self, method, make_args, timeout_s):
        self.n += 1
        token = f"jarvisst{os.getpid()}_{self.n}"
        res = {}
        req_path = f"/org/freedesktop/portal/desktop/request/{self.sender}/{token}"

        def on_resp(_c, _s, _p, _i, _sig, params):
            res["code"], res["data"] = params.unpack()
            self.loop.quit()

        sub = self.bus.signal_subscribe(PORTAL, REQ, "Response", req_path, None, Gio.DBusSignalFlags.NONE, on_resp)
        self.bus.call_sync(PORTAL, PATH, SC, method, make_args(token), None, Gio.DBusCallFlags.NONE, 5000, None)
        timer = GLib.timeout_add_seconds(timeout_s, lambda: (res.setdefault("timeout", True), self.loop.quit(), False)[2])
        self.loop.run()
        if "timeout" not in res:
            GLib.source_remove(timer)
        self.bus.signal_unsubscribe(sub)
        return res

    def open(self):
        """Devolve (fd, node, (w, h) lógico) ou levanta RuntimeError(motivo, precisa_autorizar)."""
        try:
            with open(self.token_path) as f:
                restore = json.load(f).get("restore_token")
        except (OSError, ValueError):
            restore = None
        r = self._request("CreateSession", lambda t: GLib.Variant("(a{sv})", ({
            "handle_token": GLib.Variant("s", t), "session_handle_token": GLib.Variant("s", f"s{t}")},)), 10)
        if r.get("code") != 0:
            raise RuntimeError("portal recusou CreateSession", False)
        self.handle = r["data"]["session_handle"]

        def select(t):
            opts = {"handle_token": GLib.Variant("s", t), "types": GLib.Variant("u", 1), "multiple": GLib.Variant("b", False),
                    "cursor_mode": GLib.Variant("u", 2), "persist_mode": GLib.Variant("u", 2)}
            if restore:
                opts["restore_token"] = GLib.Variant("s", restore)
            return GLib.Variant("(oa{sv})", (self.handle, opts))
        if self._request("SelectSources", select, 10).get("code") != 0:
            raise RuntimeError("portal recusou SelectSources", False)
        r = self._request("Start", lambda t: GLib.Variant("(osa{sv})", (self.handle, "", {"handle_token": GLib.Variant("s", t)})),
                          DIALOG_TIMEOUT)
        if r.get("timeout"):
            raise RuntimeError("sem autorização na tela do PC (tempo esgotado)", True)
        if r.get("code") != 0:
            raise RuntimeError("autorização negada ou cancelada na tela do PC", True)
        data = r["data"]
        if data.get("restore_token"):  # o portal troca o token a cada sessão: guardar o novo (0600)
            fd_ = os.open(self.token_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd_, "w") as f:
                json.dump({"restore_token": data["restore_token"]}, f)
        streams = data.get("streams") or []
        if not streams:
            raise RuntimeError("o portal não devolveu nenhuma tela", False)
        node, props = streams[0]
        err = "sem resposta"
        for wait_ms in (2000, 2000, 4000, 10000):  # às vezes o portal "engole" a 1ª chamada (ver screen_portal.py)
            try:
                res, fds = self.bus.call_with_unix_fd_list_sync(PORTAL, PATH, SC, "OpenPipeWireRemote",
                                                                 GLib.Variant("(oa{sv})", (self.handle, {})), None,
                                                                 Gio.DBusCallFlags.NONE, wait_ms, None, None)
                return fds.get(res.unpack()[0]), node, (props or {}).get("size")
            except GLib.Error as e:
                err = e.message
        raise RuntimeError(f"o portal não abriu o fluxo de vídeo: {err}", False)

    def close(self):
        if self.handle:
            try:
                self.bus.call_sync(PORTAL, self.handle, "org.freedesktop.portal.Session", "Close", None, None,
                                   Gio.DBusCallFlags.NONE, 2000, None)
            except GLib.Error:
                pass
            self.handle = None


class Grabber:
    """Pipeline vivo que guarda só o último quadro (appsink max-buffers=1 drop=true)."""

    def __init__(self, fd, node, size, max_w, fps):
        Gst.init(None)
        lw, lh = size if size and size[0] > 0 and size[1] > 0 else (16, 10)
        self.w = min(max_w, lw) // 2 * 2 if size else max_w
        self.h = max(2, round(self.w * lh / lw / 2) * 2)
        rate = f" ! video/x-raw,max-framerate={fps}/1" if fps > 0 else ""  # o mutter respeita: medido 12 -> 4,8 quadros/s
        if Image is not None:
            tail = f"video/x-raw,format=BGRx,width={self.w},height={self.h}"
        else:
            tail = f"video/x-raw,format=I420,width={self.w},height={self.h} ! jpegenc quality=50"
        self.pipe = Gst.parse_launch(
            f"pipewiresrc fd={fd} path={node}{rate} ! videoconvertscale ! {tail} ! "
            "appsink name=s max-buffers=1 drop=true sync=false emit-signals=true")
        self.cv = threading.Condition()
        self.seq = 0
        self.sample = None
        self.dead = ""
        self.pipe.get_by_name("s").connect("new-sample", self._on_sample)
        bus = self.pipe.get_bus()
        threading.Thread(target=self._watch_bus, args=(bus,), daemon=True).start()
        self.pipe.set_state(Gst.State.PLAYING)

    def _on_sample(self, sink):
        smp = sink.emit("pull-sample")
        with self.cv:
            self.sample, self.seq = smp, self.seq + 1
            self.cv.notify_all()
        return Gst.FlowReturn.OK

    def _watch_bus(self, bus):
        msg = bus.timed_pop_filtered(Gst.CLOCK_TIME_NONE, Gst.MessageType.ERROR | Gst.MessageType.EOS)
        with self.cv:
            if msg.type == Gst.MessageType.EOS:
                self.dead = "a transmissão da tela terminou (compartilhamento encerrado no PC?)"
            else:
                self.dead = f"erro no fluxo de vídeo: {msg.parse_error()[0].message}"
            self.cv.notify_all()

    def wait_newer(self, after, timeout):
        with self.cv:
            self.cv.wait_for(lambda: self.dead or (self.sample is not None and self.seq != after), timeout)
            return self.seq, self.sample, self.dead

    def stop(self):
        self.pipe.set_state(Gst.State.NULL)


def encode(sample, width, quality):
    """JPEG do quadro (Pillow + libjpeg-turbo, 4:2:0). Devolve (bytes, hash do quadro bruto)."""
    buf = sample.get_buffer()
    ok, info = buf.map(Gst.MapFlags.READ)
    if not ok:
        return None, None
    try:
        raw = bytes(info.data)
    finally:
        buf.unmap(info)
    raw_hash = hashlib.blake2b(raw, digest_size=16).digest()
    if Image is None:
        return raw, raw_hash  # o pipeline já entregou JPEG
    st = sample.get_caps().get_structure(0)
    sw, sh = st.get_value("width"), st.get_value("height")
    im = Image.frombuffer("RGB", (sw, sh), raw, "raw", "BGRX", len(raw) // sh, 1)
    if width and width < sw:
        im = im.resize((width // 2 * 2, max(2, round(width * sh / sw / 2) * 2)), Image.BILINEAR)
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality)
    return out.getvalue(), raw_hash


def main() -> int:
    if len(sys.argv) < 2:
        emit({"ok": False, "erro": "uso: screen_stream.py TOKEN.json [LARGURA_MAX] [FPS_MAX]"})
        return 2
    token_path = sys.argv[1]
    max_w = int(sys.argv[2]) if len(sys.argv) > 2 else 1280
    fps = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    portal = Portal(token_path)
    try:
        fd, node, size = portal.open()
    except RuntimeError as e:
        portal.close()
        emit({"ok": False, "erro": e.args[0], "precisa_autorizar": e.args[1]})
        return 4
    except GLib.Error as e:
        portal.close()
        emit({"ok": False, "erro": f"falha no portal: {e.message}"})
        return 7
    grab = Grabber(fd, node, size, max_w, fps)
    try:
        _, first, dead = grab.wait_newer(0, FIRST_FRAME_TIMEOUT)
        if first is None:
            emit({"ok": False, "erro": dead or "nenhum quadro da tela (tempo esgotado)"})
            return 6
        emit({"ok": True, "size": [grab.w, grab.h], "pillow": Image is not None})
        last_hash = None
        cache = {}  # (seq, largura, qualidade) -> jpeg: dois aparelhos olhando = 1 codificação
        for line in sys.stdin.buffer:
            parts = line.decode(errors="replace").split()
            if len(parts) != 5 or parts[0] != "FRAME":
                sys.stdout.buffer.write(b"ERR pedido invalido\n")
                sys.stdout.buffer.flush()
                continue
            after, wait_ms, width, quality = (int(x) for x in parts[1:])
            width, quality = max(320, min(width, grab.w)), max(20, min(quality, 90))
            seq, sample, dead = grab.wait_newer(after, wait_ms / 1000)
            if dead:
                sys.stdout.buffer.write(f"ERR {dead}\n".encode())
                sys.stdout.buffer.flush()
                return 6
            if seq == after:
                sys.stdout.buffer.write(f"SAME {seq}\n".encode())
            else:
                key = (seq, width, quality)
                if key not in cache:
                    cache.clear()
                    cache[key] = encode(sample, width, quality)
                jpeg, raw_hash = cache[key]
                if jpeg is None:
                    sys.stdout.buffer.write(f"SAME {seq}\n".encode())
                elif raw_hash == last_hash:  # o mutter mandou quadro mas os pixels são os mesmos
                    sys.stdout.buffer.write(f"SAME {seq}\n".encode())
                else:
                    last_hash = raw_hash
                    sys.stdout.buffer.write(f"OK {seq} {len(jpeg)}\n".encode() + jpeg)
            sys.stdout.buffer.flush()
        return 0
    finally:
        grab.stop()
        os.close(fd)
        portal.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except GLib.Error as exc:
        emit({"ok": False, "erro": f"falha no portal: {exc.message}"})
        sys.exit(7)
    except (BrokenPipeError, KeyboardInterrupt):
        sys.exit(0)
