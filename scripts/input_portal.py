#!/usr/bin/python3
"""Teclado virtual do JARVIS para o Wayland/GNOME (portal RemoteDesktop): minimizar janela, trocar de aba, digitar texto.

No Wayland nenhum programa pode apertar teclas "por fora" (wmctrl/xdotool não funcionam); o único caminho permitido é o portal
`org.freedesktop.portal.RemoteDesktop`, que pede UMA autorização na tela (depois o token guardado dispensa o aviso).
Este arquivo é a fonte; uma cópia idêntica fica embutida em scripts/sexta-feira (o notebook só recebe aquele script) e um teste confere.

Uso:  input_portal.py --daemon          fica rodando, mantém a sessão do portal e atende comandos num socket do usuário (0600)
      input_portal.py --send "KEY super+h" | "TYPE <base64>" | "PING" | "QUIT"
Sem pedido por 10 minutos o daemon fecha a sessão sozinho (o indicador de controle remoto do GNOME some).
"""
import base64
import json
import os
import socket
import sys
import threading
import time

PORTAL, PATH = "org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop"
RD, REQ, SESSION = "org.freedesktop.portal.RemoteDesktop", "org.freedesktop.portal.Request", "org.freedesktop.portal.Session"
RUNTIME = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
SOCK = os.path.join(RUNTIME, "jarvis-input.sock")
TOKEN = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "sexta-feira", "input-token.json")
IDLE_SECONDS = 600
DIALOG_TIMEOUT = 120  # 1ª vez: o usuário precisa clicar em Permitir NA TELA desta máquina

SPECIAL = {"return": 0xff0d, "enter": 0xff0d, "tab": 0xff09, "escape": 0xff1b, "esc": 0xff1b, "backspace": 0xff08, "delete": 0xffff, "space": 0x20,
           "left": 0xff51, "up": 0xff52, "right": 0xff53, "down": 0xff54, "home": 0xff50, "end": 0xff57, "pageup": 0xff55, "pagedown": 0xff56,
           "insert": 0xff63, "menu": 0xff67, "print": 0xff61}
MODS = {"ctrl": 0xffe3, "control": 0xffe3, "shift": 0xffe1, "alt": 0xffe9, "super": 0xffeb, "meta": 0xffeb, "win": 0xffeb}


def keysym(name: str) -> int:
    """Nome de tecla -> keysym X11: letras/dígitos/pontuação (um caractere), F1..F12, setas, Enter, Tab, Esc..."""
    n = name.strip()
    low = n.lower()
    if low in SPECIAL:
        return SPECIAL[low]
    if low in MODS:
        return MODS[low]
    if len(low) >= 2 and low[0] == "f" and low[1:].isdigit() and 1 <= int(low[1:]) <= 12:
        return 0xffbe + int(low[1:]) - 1
    if len(n) == 1:
        return ord(n) if ord(n) < 0x100 else 0x01000000 + ord(n)   # Latin-1 usa o próprio código; o resto, o código Unicode com prefixo
    raise ValueError(f"tecla desconhecida: {name!r}")


def parse_combo(combo: str) -> tuple[list[int], int]:
    """"ctrl+shift+t" -> ([Control, Shift], 't'). A última parte é a tecla; as anteriores, modificadores."""
    parts = [p for p in combo.strip().split("+") if p]
    if not parts or len(parts) > 5:
        raise ValueError("combinação vazia ou grande demais")
    mods = []
    for p in parts[:-1]:
        if p.lower() not in MODS:
            raise ValueError(f"modificador desconhecido: {p!r}")
        mods.append(MODS[p.lower()])
    return mods, keysym(parts[-1])


def emit(obj) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


class Portal:
    def __init__(self):
        import gi
        gi.require_version("Gio", "2.0")
        gi.require_version("GLib", "2.0")
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.sender = self.bus.get_unique_name().lstrip(":").replace(".", "_")
        self.loop = GLib.MainLoop()
        self.n = 0
        self.handle = None

    def _request(self, method, make_args, timeout_s):
        Gio, GLib = self.Gio, self.GLib
        self.n += 1
        token = f"jarvisin{os.getpid()}_{self.n}"
        res = {}
        path = f"/org/freedesktop/portal/desktop/request/{self.sender}/{token}"

        def on_resp(_c, _s, _p, _i, _sig, params):
            res["code"], res["data"] = params.unpack()
            self.loop.quit()

        sub = self.bus.signal_subscribe(PORTAL, REQ, "Response", path, None, Gio.DBusSignalFlags.NONE, on_resp)
        self.bus.call_sync(PORTAL, PATH, RD, method, make_args(token), None, Gio.DBusCallFlags.NONE, 5000, None)
        timer = GLib.timeout_add_seconds(timeout_s, lambda: (res.setdefault("timeout", True), self.loop.quit(), False)[2])
        self.loop.run()
        if "timeout" not in res:
            GLib.source_remove(timer)
        self.bus.signal_unsubscribe(sub)
        return res

    def open(self):
        """Abre a sessão (teclado). RuntimeError(motivo) se o portal recusar ou o usuário não autorizar a tempo."""
        GLib = self.GLib
        try:
            with open(TOKEN) as f:
                restore = json.load(f).get("restore_token")
        except (OSError, ValueError):
            restore = None
        r = self._request("CreateSession", lambda t: GLib.Variant("(a{sv})", ({
            "handle_token": GLib.Variant("s", t), "session_handle_token": GLib.Variant("s", f"s{t}")},)), 10)
        if r.get("code") != 0:
            raise RuntimeError("o portal recusou criar a sessão de controle")
        self.handle = r["data"]["session_handle"]

        def select(t):
            opts = {"handle_token": GLib.Variant("s", t), "types": GLib.Variant("u", 1), "persist_mode": GLib.Variant("u", 2)}   # 1 = só teclado
            if restore:
                opts["restore_token"] = GLib.Variant("s", restore)
            return GLib.Variant("(oa{sv})", (self.handle, opts))
        if self._request("SelectDevices", select, 10).get("code") != 0:
            raise RuntimeError("o portal recusou o teclado virtual")
        r = self._request("Start", lambda t: GLib.Variant("(osa{sv})", (self.handle, "", {"handle_token": GLib.Variant("s", t)})), DIALOG_TIMEOUT)
        if r.get("timeout"):
            raise RuntimeError("sem autorização na tela desta máquina (tempo esgotado)")
        if r.get("code") != 0:
            raise RuntimeError("autorização negada ou cancelada na tela desta máquina")
        tok = r["data"].get("restore_token")
        if tok:   # o portal troca o token a cada sessão: guarda o novo (0600)
            os.makedirs(os.path.dirname(TOKEN), exist_ok=True)
            fd = os.open(TOKEN, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump({"restore_token": tok}, f)

    def key(self, sym: int, down: bool) -> None:
        GLib = self.GLib
        self.bus.call_sync(PORTAL, PATH, RD, "NotifyKeyboardKeysym", GLib.Variant("(oa{sv}iu)", (self.handle, {}, sym, 1 if down else 0)),
                           None, self.Gio.DBusCallFlags.NONE, 3000, None)

    def combo(self, combo: str) -> None:
        mods, sym = parse_combo(combo)
        for m in mods:
            self.key(m, True)
        self.key(sym, True)
        self.key(sym, False)
        for m in reversed(mods):
            self.key(m, False)

    def type_text(self, text: str) -> None:
        for ch in text:
            sym = 0xff0d if ch == "\n" else 0xff09 if ch == "\t" else keysym(ch)
            self.key(sym, True)
            self.key(sym, False)
            time.sleep(0.004)   # o compositor perde teclas se vierem sem folga

    def close(self):
        if self.handle:
            try:
                self.bus.call_sync(PORTAL, self.handle, SESSION, "Close", None, None, self.Gio.DBusCallFlags.NONE, 2000, None)
            except Exception:
                pass
            self.handle = None


def handle(portal: "Portal", line: str) -> str:
    cmd, _, arg = line.strip().partition(" ")
    cmd = cmd.upper()
    if cmd == "PING":
        return "OK"
    if cmd == "KEY":
        portal.combo(arg)
        return "OK"
    if cmd == "TYPE":
        text = base64.urlsafe_b64decode(arg + "=" * (-len(arg) % 4)).decode("utf-8")
        if len(text) > 2000:
            raise ValueError("texto grande demais (máx. 2000 caracteres)")
        portal.type_text(text)
        return "OK"
    raise ValueError("comando desconhecido")


def daemon() -> int:
    portal = Portal()
    try:
        portal.open()
    except RuntimeError as e:
        emit({"ok": False, "erro": str(e)})
        return 4
    try:
        os.unlink(SOCK)
    except FileNotFoundError:
        pass
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    old = os.umask(0o177)   # socket só do dono
    srv.bind(SOCK)
    os.umask(old)
    srv.listen(4)
    srv.settimeout(5)
    last = time.time()
    emit({"ok": True})
    try:
        while time.time() - last < IDLE_SECONDS:
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            with conn:
                line = conn.makefile("rb").readline().decode("utf-8", "replace")
                if line.strip().upper() == "QUIT":
                    conn.sendall(b"OK\n")
                    break
                try:
                    out = handle(portal, line)
                except Exception as e:   # um comando ruim não derruba a sessão
                    out = f"ERR {e}"
                conn.sendall((out + "\n").encode())
                last = time.time()
    finally:
        portal.close()
        srv.close()
        try:
            os.unlink(SOCK)
        except OSError:
            pass
    return 0


def send(line: str) -> int:
    c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    c.settimeout(15)
    try:
        c.connect(SOCK)
        c.sendall((line + "\n").encode())
        reply = c.makefile("rb").readline().decode().strip()
    except OSError as e:
        print(f"ERR sem conexão com o teclado virtual: {e}")
        return 2
    print(reply)
    return 0 if reply == "OK" else 1


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--daemon":
        sys.exit(daemon())
    if len(sys.argv) >= 3 and sys.argv[1] == "--send":
        sys.exit(send(" ".join(sys.argv[2:])))
    print(__doc__)
    sys.exit(2)
