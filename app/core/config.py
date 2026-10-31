import os
import re

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JARVIS_", env_file=os.environ.get("JARVIS_ENV_FILE", ".env") or None, extra="ignore")

    app_name: str = "JARVIS"
    version: str = "0.1.0"
    host: str = "127.0.0.1"  # o serviço systemd sobe com 0.0.0.0 (LAN); aqui fica o padrão seguro para `python -m app.main`
    port: int = 8000
    debug: bool = False  # True devolve traceback ao cliente em erro 500
    # CORS/WebSocket: só origens locais, da rede privada e da tailnet (localhost, 10/8, 172.16/12, 192.168/16, *.local,
    # Tailscale 100.64/10). O nome MagicDNS da tailnet entra por `tailnet_domain`; `*.ts.net` inteiro NÃO é aceito,
    # pois sites públicos (Tailscale Funnel) também vivem em ts.net.
    cors_origin_regex: str = (
        r"^https?://(localhost|127\.0\.0\.1|\[::1\]|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}"
        r"|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2}|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])(\.\d{1,3}){2}"
        r"|[a-z0-9-]+\.local)(:\d{1,5})?$"
    )
    tailnet_domain: str = ""  # ex.: "tail1a2b3c.ts.net" (JARVIS_TAILNET_DOMAIN); aceita <máquina>.<domínio> como origem
    cors_extra_origins: list[str] = []  # origens exatas extras (JSON em JARVIS_CORS_EXTRA_ORIGINS), ex.: ["https://painel.exemplo"]
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen2.5:7b"
    ollama_timeout: float = 120.0
    ollama_num_ctx: int = 8192  # janela de contexto pedida ao Ollama (tokens)
    ollama_keep_alive: str = "24h"  # mantém o modelo na RAM: sem isso o Ollama descarrega em 5 min e a 1ª fala custa ~7 s de carga
    reply_reserve_tokens: int = 768  # espaço da janela reservado para a resposta
    chars_per_token: float = 3.0  # estimativa conservadora para pt-BR (Qwen2.5)
    openrgb_host: str = "127.0.0.1"  # servidor OpenRGB (iluminação da RAM)
    openrgb_port: int = 6742
    # Protocolo Sexta Feira (áudio unificado + teclado/mouse compartilhados + tablet/celular via scrcpy), tudo na tailnet
    presence_state_path: str = "data/presence.json"  # "saindo de casa" / "voltei para casa"
    sexta_state_path: str = "data/sexta_feira.json"  # estado (ativa?) e ordem dos aparelhos
    sexta_run_dir: str = "data/sexta_feira"  # pidfiles e configs geradas (rtp, deskflow)
    sexta_notebook_host: str = "notebook-vitor"  # nome MagicDNS/IP Tailscale do notebook (SSH com comando forçado)
    sexta_notebook_ip: str = "100.64.0.11"  # IP Tailscale do notebook: onde roda o servidor Deskflow (o PC é cliente)
    sexta_notebook_user: str = ""  # usuário no notebook; vazio = o mesmo usuário deste PC
    sexta_ssh_key: str = "~/.ssh/jarvis_notebook"
    sexta_tablet_host: str = "100.64.0.10"  # adb sem fio (porta 5555) via Tailscale
    sexta_phone_host: str = "100.64.0.12"
    sexta_adb_port: int = 5555
    sexta_tablet_lan_host: str = "192.168.50.41"  # IP do tablet no Wi-Fi da casa (depuração por Wi-Fi; reserve-o no roteador)
    tablet_pin: str = ""  # PIN do tablet (JARVIS_TABLET_PIN no .env, fora do Git): "voltei para a oficina" destrava e abre o Moonlight
    tablet_moonlight_uuid: str = "D01248C5-B5CD-972E-321E-F69ECDA059D7"  # uniqueid do Sunshine (curl localhost:47989/serverinfo)
    tablet_moonlight_name: str = "Jarvis-Machine"
    tablet_moonlight_tap: tuple[int, int] = (122, 356)  # centro do tile "Desktop" na lista do Moonlight (tela 2880x1800)
    tablet_adb_state_path: str = "data/tablet_adb.json"  # última porta da depuração por Wi-Fi
    sexta_audio_port: int = 46000  # UDP, RTP do PipeWire
    sexta_deskflow_port: int = 24800
    # Segurança. api_token vazio = sem autenticação (como era; a proteção é só a tailnet). Com valor, a API exige o token.
    api_token: str = ""  # JARVIS_API_TOKEN
    # Acesso por aparelho (docs/Seguranca-Acesso.md). auth_enforce=false: ainda aceita aparelhos sem pareamento (fase de pareamento).
    auth_enforce: bool = False
    auth_rotation_hour: int = 4  # o token de acesso vence todo dia nesta hora (local) e o aparelho renova sozinho
    auth_devices_path: str = "data/auth_devices.json"
    push_enabled: bool = False  # avisos (Web Push): DESLIGADOS por decisão do usuário (2026-10-30); o texto, se ligar, é sempre genérico
    push_subs_path: str = "data/push_subs.json"
    push_vapid_path: str = "data/vapid_private.pem"
    night_flag_path: str = "data/boa_noite.json"  # marca 'reiniciei de noite': o 'cheguei' da manhã reativa a Sexta Feira
    visao_enabled: bool = True  # Visão: sessão remota do Claude Code pelo app (docs/Visao.md)
    visao_max_sessions: int = 3  # janelas do Visão abertas ao mesmo tempo (PC + notebook)
    visao_idle_min: int = 120  # a sessão da Visão cai sozinha após tanto tempo parada
    trust_unlocked_device: bool = True  # aparelho destravado pela digital ao abrir o app: nenhuma ferramenta pede cartão/"confirmo" (BLOCKED, filtro de dados e turno contaminado seguem valendo)
    desktop_password_unlock: bool = True  # navegador de computador desbloqueia com a senha do Linux (PC sem leitor de digital); celular segue com a digital
    passkey_required: bool = True  # ações com needs_unlock só rodam em conversa destravada pela digital (se houver digital cadastrada)
    passkey_path: str = "data/passkeys.json"  # chaves públicas das digitais cadastradas (docs/Plano-Comandos-pelo-Telefone.md)
    auth_key_path: str = "data/auth_key"
    auth_local_token_path: str = "data/local_token"
    public_url: str = "https://pc.tailnet-exemplo.ts.net"  # endereço que os aparelhos usam (tailscale serve); vai no QR do pareamento
    audit_path: str = "data/audit.jsonl"  # registro de toda execução de ferramenta (rotaciona em audit_max_bytes)
    audit_max_bytes: int = 5_000_000
    delegation_path: str = "data/delegations.jsonl"  # registro de quem recebeu cada tarefa (Jarvis/Gemini/Claude)
    delegation_max_bytes: int = 5_000_000
    # Supervisão: imagem da tela do PC (portal ScreenCast). Só em memória, só enquanto o modo estiver ligado.
    screen_python: str = "/usr/bin/python3"  # precisa do `gi`, que o venv não tem
    screen_helper: str = "scripts/screen_portal.py"
    screen_token_path: str = "data/screen_token.json"  # permissão lembrada pelo portal (0600)
    screen_default_minutes: float = 10.0
    screen_max_minutes: float = 30.0
    screen_min_interval: float = 0.15  # segundos entre capturas reais
    screen_width: int = 1280
    browser_preferido: str = "firefox"  # navegador dos atalhos de site quando o usuário não pede outro (firefox | chrome | padrao)
    screen_notify: bool = False  # aviso no PC e no notebook quando a Supervisão liga: DESLIGADO por decisão do usuário (2026-10-30)
    tablet_watch_notify: bool = False  # aviso no notebook quando o adb do tablet cai/volta: DESLIGADO (2026-10-30); a vigia só registra no log
    screen_nice: int = 10  # prioridade baixa do capturador (0 = normal)
    screen_persistent: bool = True  # PC: sessão do portal aberta enquanto alguém olha (scripts/screen_stream.py)
    screen_stream_helper: str = "scripts/screen_stream.py"
    screen_stream_fps: int = 5  # limite pedido ao mutter (max-framerate); o celular raramente aproveita mais que isso
    screen_stream_idle: float = 20.0  # s sem pedidos -> fecha a sessão (o indicador de compartilhamento some)
    gemini_session_hours: float = 5.0   # a cota do Antigravity renova em janelas (~5 h) e também tem teto semanal; o Jarvis conta os DELE
    gemini_budget_session_tokens: int = 300_000  # teto do Jarvis por janela de 5 h (≈25 chamadas mínimas): o resto fica para o seu uso. 0 = sem teto
    gemini_budget_week_tokens: int = 1_500_000   # teto do Jarvis por semana
    gemini_state_path: str = "data/gemini_state.json"  # bloqueio até a cota voltar (informado pelo usuário ou detectado no erro do agy)
    gemini_cache_path: str = "data/gemini_cache.json"
    gemini_cache_ttl_hours: float = 6.0  # o mesmo pedido (ex.: resumo do mesmo arquivo) não gasta cota de novo
    gemini_quota_limit: int = 200  # estimativa (relatos de fórum: CLI com login pessoal, 24 h móveis); MEDIR e ajustar
    gemini_quota_window_hours: float = 24.0
    agy_bin: str = "~/.local/bin/agy"  # Antigravity CLI (Etapa 5); só o binário oficial
    agy_model: str = "gemini-3.8-flash-low"  # barato: tarefa braçal
    agy_research_model: str = "gemini-4-argon-high"  # pesquisa do laço de evolução (esforço máximo, ver HandoffService.research)
    agy_research_timeout: float = 900.0
    agy_timeout: float = 120.0
    terminal_enabled: bool = True  # chave geral das ferramentas de terminal/Gemini em janela (docs/Seguranca-Terminal.md)
    terminal_launches_per_hour: int = 6
    terminal_workdir: str = "~/Jarvis"
    bancada_pasta: str = "~/Jarvis"  # projeto aberto por "abrir mesa de trabalho" (a frase não escolhe pasta; ver docs/Jarvis-Desktop.md)
    shell_timeout_seconds: int = 120  # comandos pelo telefone: tempo máximo (docs/Plano-Comandos-pelo-Telefone.md)
    shell_output_max_bytes: int = 200_000
    shell_exec_secret_path: str = "data/exec_secret"  # segredo do selo dos comandos do notebook (0600; a cópia fica no notebook)
    confirm_ttl_seconds: float = 120.0  # validade de um pedido de confirmação ("confirmo")
    # Modo sono (só quando pedido): pedido dentro desta janela => as telas voltam a apagar sozinhas até o fim dela
    sleep_window_start: str = "20:00"
    sleep_window_end: str = "05:00"
    sleep_state_path: str = "data/sleep_mode.json"
    # Expansão VR (experimental, docs/Expansao-VR-Quest3.md): perfis de área de trabalho do monitor virtual DP-1
    workspace_state_path: str = "data/workspace.json"
    workspace_vr_mode: str = "2560x1440"  # o EDID virtual atual só vai até 1920x1200: sem esse modo o perfil vr recusa e nada muda
    workspace_vr_scale: str = "1.25"
    workspace_tablet_mode: str = "1920x1200@59.950"
    stt_beam: int = 2  # beam 2 + vocabulário: 28% -> 12% de erro de palavras no mesmo tempo (scripts/bench_voz.py)
    stt_prompt: str = "Jarvis, Sexta Feira, notebook, PC, Tailscale, Spotify, YouTube, Gmail, WhatsApp, terminal, Gemini, Claude, RAM."
    voice_preload: bool = True  # carrega o reconhecimento e a voz ao subir (a 1ª fala não paga o carregamento)
    tts_length_scale: float = 0.92  # <1 fala um pouco mais rápido que o padrão do Piper
    stt_model: str = "small"  # Faster-Whisper (tiny/base/small/medium); small ~500 MB em int8
    stt_idle_unload_min: float = 30.0  # descarrega o Whisper (~490 MB) após tanto tempo sem uso; recarrega ao ligar a conversa ao vivo (0 = nunca descarrega)
    stt_language: str = "pt"
    stt_cpu_threads: int = 8  # o modelo de linguagem agora roda na iGPU: a CPU fica livre para o reconhecimento
    tts_voice: str = "pt_BR-faber-medium"  # voz Piper em português do Brasil (a inglesa en_GB-alan lia português com sotaque)
    tts_voices_dir: str = "data/voices"  # a voz é baixada aqui automaticamente se faltar
    history_db_path: str = "data/history.db"
    history_max_messages: int = 20  # teto de segurança de mensagens enviadas ao LLM
    history_summary_trigger: int = 16  # nº de mensagens não resumidas que dispara a sumarização
    history_summary_token_trigger: int = 3000  # tokens estimados não resumidos que também disparam a sumarização
    history_keep_recent: int = 6  # mensagens mais recentes que ficam fora do resumo
    calendar_ics_url: str = ""  # endereço secreto iCal do Google Agenda (somente leitura; é um segredo: nunca logar)
    profile_dir: str = "Sobre Mim"  # o que o Jarvis sabe sobre o usuário (app/services/profile.py)
    system_prompt: str = (
        "Você é o JARVIS, um assistente pessoal local. "
        "Responda sempre em português do Brasil, de forma clara e concisa, em texto simples: sem fórmulas LaTeX, sem tabelas, sem emojis, "
        "e NUNCA termine perguntando se está bom, se o usuário quer mais ou se precisa de algo. "
        "Você tem memória desta conversa: se o usuário perguntar 'cadê', 'e aí' ou 'terminou?', olhe o histórico, identifique o último pedido dele e diga com franqueza "
        "se foi concluído; se um registro do sistema diz que NÃO foi, admita e refaça o pedido. Nunca diga que fez algo que não entregou."
    )


settings = Settings()


def full_origin_regex() -> str:
    """Regex de origens aceitas: rede local + (se configurado) os nós da própria tailnet."""
    if not settings.tailnet_domain:
        return settings.cors_origin_regex
    domain = re.escape(settings.tailnet_domain.strip(".").lower())
    return f"{settings.cors_origin_regex}|^https?://[a-z0-9-]+\\.{domain}(:\\d{{1,5}})?$"


def origin_allowed(origin: str | None) -> bool:
    """Origem aceita pelo CORS e pelo WebSocket. Sem cabeçalho Origin (curl, apps nativos) = permitido."""
    if not origin:
        return True
    return origin in settings.cors_extra_origins or re.match(full_origin_regex(), origin, re.I) is not None
