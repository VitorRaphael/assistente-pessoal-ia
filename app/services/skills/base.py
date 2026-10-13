class SkillError(Exception):
    """Falha esperada de uma habilidade (app inexistente, URL inválida...). Vira {ok:false,error} para o LLM."""


_GRAPHICAL_KEYS = ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_SESSION_TYPE", "DBUS_SESSION_BUS_ADDRESS")


def _systemd_environment() -> str:
    import subprocess

    try:
        return subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True, text=True,
                              timeout=3, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def graphical_env() -> dict[str, str]:
    """Ambiente para processos que precisam da tela. O Jarvis sobe no boot, antes do login gráfico, e herdaria um
    ambiente sem DISPLAY/WAYLAND_DISPLAY; o `systemd --user` recebe essas variáveis no login, então são lidas dele
    a cada chamada (barato, e vale sem reiniciar o serviço). Se a consulta falhar, devolve o ambiente atual."""
    import os

    env = dict(os.environ)
    for line in _systemd_environment().splitlines():
        key, _, value = line.partition("=")
        if key in _GRAPHICAL_KEYS and value:
            env[key] = value
    return env
