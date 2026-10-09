---
tags: [jarvis, rede, seguranca, tailscale]
atualizado: 2026-10-09
---

# Acesso remoto seguro com Tailscale

Objetivo: usar o JARVIS (notebook/tablet) de qualquer lugar **sem abrir portas no roteador**. O Tailscale cria uma VPN de malha (WireGuard) só entre os seus dispositivos; o JARVIS nunca fica na internet pública. Ver também [[JARVIS-Index]] e [[contexto]] (seção "Acesso pela rede local").

> **Estado (2026-10-09)**: **implantado e validado**. Tailscale instalado na `jarvis-machine`; MagicDNS e HTTPS Certificates ativos; `tailscale serve` publica `https://jarvis-machine.tailnet-exemplo.ts.net` (só tailnet, `tailscale funnel` desligado); `JARVIS_TAILNET_DOMAIN=tailnet-exemplo.ts.net` no `.env`; celular (`s24-de-vitor`) e notebook na tailnet. Painel web e **microfone funcionando por HTTPS** no celular e no notebook.

## Arquitetura implantada (2026-10-09)

```mermaid
graph TD
    subgraph Remote_Clients ["Clientes Remotos (Nós na Tailnet)"]
        Mobile["Smartphone S24 (App Tailscale + Browser)"]
        Laptop["Notebook (App Tailscale + Browser)"]
    end

    subgraph Tailscale_Network ["Rede Privada Tailscale (WireGuard Mesh)"]
        TS_Proxy["Tailscale Serve (HTTPS via tailnet-exemplo.ts.net)"]
        MagicDNS["MagicDNS (Resolução Local)"]
    end

    subgraph Jarvis_Machine ["Jarvis-Machine (Servidor Ubuntu)"]
        FastAPI["FastAPI Backend (:8000)"]
        Ollama["Ollama / LLM Engine Local"]
        Hardware["Integrações e Automações Locais (OpenRGB, STT, TTS)"]
    end

    Mobile -->|Busca Domínio interno| MagicDNS
    Laptop -->|Busca Domínio interno| MagicDNS
    Mobile -->|Tráfego Criptografado HTTPS/WSS| TS_Proxy
    Laptop -->|Tráfego Criptografado HTTPS/WSS| TS_Proxy
    TS_Proxy -->|Proxy reverso transparente| FastAPI
    FastAPI --> Ollama
    FastAPI --> Hardware
```

> **Bind (2026-10-09)**: o `jarvis.service` agora escuta só em `127.0.0.1:8000` (`--host 127.0.0.1`, confirmado com `ss -ltn`). O único caminho remoto é o `tailscale serve`; a LAN (`http://192.168.50.8:8000`) **não alcança mais** o JARVIS (testado: sem resposta), enquanto `https://jarvis-machine.tailnet-exemplo.ts.net/health` responde `ok`. Backup da unit anterior: `~/.config/systemd/user/jarvis.service.bak` (para reabrir a LAN, volte a `--host 0.0.0.0`, `daemon-reload` e `restart`). Efeito colateral: clientes com `--url http://192.168.50.8:8000` precisam usar o endereço `.ts.net`.

### Problema encontrado: DNS Privado do Android bloqueia o MagicDNS

No celular, o primeiro acesso falhou porque o **DNS Privado** do Android estava ativo (`dns.adguard.com`), interceptando as consultas e impedindo o MagicDNS de resolver `*.ts.net`. **Solução**: Configurações → Rede → DNS Privado → *Automático/Desativado*. Se um nome `.ts.net` não resolver em algum dispositivo, verifique primeiro DNS privado/DoH/VPN concorrente.

## Arquitetura recomendada (planejamento original)

```
tablet/notebook ──(WireGuard, tailnet)──► Jarvis-Machine
                                           tailscale serve (HTTPS :443, certificado real)
                                                 │ proxy local
                                                 ▼
                                           JARVIS 127.0.0.1:8000  (+ LAN 192.168.50.8:8000 se mantido)
```

Por que `tailscale serve` e não acessar `http://100.x.y.z:8000` direto:
- **HTTPS com certificado válido** (`https://jarvis-machine.<tailnet>.ts.net`): o navegador do tablet/celular **libera o microfone** do painel web, o que o HTTP da LAN não permite (ver seção do painel web no `contexto.md`).
- O tráfego da tailnet já é cifrado de ponta a ponta; o Serve só acrescenta TLS no último trecho.
- O JARVIS pode escutar só em `127.0.0.1` para o tráfego remoto (veja "Segurança").

## Passo a passo

### 1. Máquina servidora (`Jarvis-Machine`, Ubuntu 24.04) — exige sudo

Instalação (script oficial; revise-o antes se preferir):

```bash
curl -fsSL https://tailscale.com/install.sh | sh
```

Entrar na tailnet (abre um link de login; use a sua conta pessoal):

```bash
sudo tailscale up --hostname=jarvis-machine
```

Conferir o IP da tailnet e o nome MagicDNS (não precisa de sudo):

```bash
tailscale ip -4        # IP 100.x.y.z da máquina
tailscale status       # lista os nós; o nome completo é jarvis-machine.<tailnet>.ts.net
```

Dica: no [painel de administração](https://login.tailscale.com/admin/machines), em **Machines → ⋯ → Disable key expiry** para a `jarvis-machine` não perder a conexão quando a chave expirar (180 dias).

### 2. Publicar o JARVIS só na tailnet (HTTPS)

No painel de administração, em **DNS**, ative **MagicDNS** e **HTTPS Certificates** (uma vez por tailnet). Depois:

```bash
sudo tailscale serve --bg --https=443 http://127.0.0.1:8000
tailscale serve status
```

> **Nunca use `tailscale funnel`**: ele publica o serviço na internet pública. Este guia usa somente `serve` (visível apenas a nós da tailnet).

Para o CORS/WebSocket aceitar o nome MagicDNS, informe o domínio da tailnet (a parte depois de `jarvis-machine.`, p.ex. `tail1a2b3c.ts.net`) no `.env` do projeto e reinicie:

```bash
echo 'JARVIS_TAILNET_DOMAIN=tail1a2b3c.ts.net' >> "$HOME/Projeto Jarvis/.env"
systemctl --user restart jarvis
```

(IPs `100.64.0.0/10` já são aceitos sem configuração. O curinga `*.ts.net` **não** é aceito de propósito: sites públicos de Funnel de qualquer pessoa também vivem em `ts.net`.)

### 3. Dispositivos clientes

1. Instale o Tailscale (Android/iOS: loja de apps; Windows/macOS: instalador; Linux: o mesmo script do passo 1) e entre **com a mesma conta**.
2. **Tablet/celular**: abra `https://jarvis-machine.<tailnet>.ts.net` (painel web; o selo no topo mostra `TAILSCALE`). O microfone funciona por ser HTTPS.
3. **Notebook (cliente de voz)**: o cliente escolhe sozinho entre LAN e Tailscale (próxima seção).

### 4. Cliente de voz: alternância automática LAN ↔ Tailscale

Informe os candidatos **em ordem de preferência**; o `mic_client` sonda `/health` de todos em paralelo (2 s) e usa o primeiro que responder. Em casa vence a LAN (mais rápida); fora, a Tailscale.

```bash
# por flags (repetíveis)
venv/bin/python -m client.mic_client \
  --url http://192.168.50.8:8000 \
  --url https://jarvis-machine.tail1a2b3c.ts.net

# ou por variável de ambiente (ex.: no ~/.bashrc do notebook)
export JARVIS_SERVER_URLS="http://192.168.50.8:8000,https://jarvis-machine.tail1a2b3c.ts.net"
venv/bin/python -m client.mic_client
```

Regras: `https://`/`wss://` sem porta = 443; `http://`/host puro sem porta = 8000. Se nenhum responder, o cliente avisa e tenta o primeiro mesmo assim (as tentativas/recuo de `VoiceClient` e a dica do `hostname -I` seguem valendo). Código: `client/config.py` (`resolve_server_urls`, `pick_server`).

**Painel web**: a página sempre usa o endereço pelo qual foi carregada (`location.host`), então funciona igual nas duas redes; o selo no cabeçalho (`LOCAL`/`LAN`/`TAILSCALE`) mostra a rota. Fora de casa, use o nome MagicDNS (ele também funciona em casa, via tailnet), então basta **um favorito** no tablet.

## Segurança

**Modelo de ameaça**: o JARVIS não tem autenticação própria. Quem alcançar a porta pode conversar, mexer nas luzes e usar voz. O controle de acesso é, portanto, **a rede**.

1. **Nunca abra a porta 8000 no roteador** (sem port-forward/DMZ/UPnP). O acesso externo é só via Tailscale.
2. **Bind**:
   - Hoje o serviço escuta em `0.0.0.0:8000` (LAN + tailnet + qualquer interface futura).
   - **Opção mais restrita (recomendada se a LAN não precisar de acesso direto)**: `ExecStart=... --host 127.0.0.1` no `jarvis.service` e acessar tudo pelo `tailscale serve`; aí nem a LAN alcança a porta 8000.
   - Opção intermediária: `--host 100.x.y.z` (IP da tailnet). Cuidado: se o `tailscaled` ainda não subiu no boot, o bind falha; o `Restart=on-failure` do serviço mitiga, mas prefira `After=tailscaled.service` (drop-in de usuário não enxerga unit de sistema para ordenação; por isso a opção 127.0.0.1 + Serve é a mais simples).
3. **Firewall (ufw, exige sudo)** — se mantiver `0.0.0.0`, restrinja quem chega na 8000 (ordem importa; adapte a sub-rede):

   ```bash
   sudo ufw allow in on tailscale0 to any port 8000 proto tcp
   sudo ufw allow from 192.168.50.0/24 to any port 8000 proto tcp
   sudo ufw status numbered
   ```

   Se o ufw estiver inativo, ele não filtra nada; só o ative (`sudo ufw enable`) depois de liberar o SSH, se usar. Ollama (11434) e OpenRGB (6742) já escutam só em localhost e não devem ser liberados.
4. **ACLs da tailnet** (admin → Access controls): em tailnet pessoal o padrão (todos os seus dispositivos se enxergam) basta. Se compartilhar dispositivos ou adicionar terceiros, restrinja a porta com uma regra do tipo `{"action":"accept","src":["autogroup:member"],"dst":["tag:jarvis:443,8000"]}` e marque a máquina com `tag:jarvis`. **Não** compartilhe a `jarvis-machine` com outros usuários (Node sharing) e ative a **aprovação de dispositivos** (Settings → Device management) para que um dispositivo novo não entre sozinho.
5. **Conta**: ative 2FA na conta do provedor de login do Tailscale; quem controla a conta controla a tailnet.
6. **CORS/WebSocket**: aceitam localhost, redes privadas, IPs `100.64.0.0/10` e, se configurado, `*.<JARVIS_TAILNET_DOMAIN>`. Páginas de outros sites (`https://evil.com`, Funnel público) são recusadas no `/ws` e no CORS.
7. **Modelo de confiança**: tudo que está na tailnet é confiável. Um dispositivo perdido deve ser removido em *Machines → Remove*.
8. **Futuro (opcional)**: com `tailscale serve`, o proxy injeta os cabeçalhos `Tailscale-User-Login`/`Tailscale-User-Name` para requisições vindas da tailnet; o FastAPI poderia exigi-los (apenas se escutar em 127.0.0.1, senão são forjáveis) ou usar um token de API.

## Verificação (depois dos passos 1–3)

```bash
tailscale status                                   # jarvis-machine e o cliente aparecem
curl -s https://jarvis-machine.<tailnet>.ts.net/health   # a partir de outro nó da tailnet
tailscale serve status
ss -ltn | grep :8000                                # 0.0.0.0 ou 127.0.0.1, conforme o bind escolhido
```

Teste negativo: com a VPN desligada no celular (dados móveis), o endereço MagicDNS e o `100.x` **não** devem abrir.
