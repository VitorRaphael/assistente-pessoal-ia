#!/bin/bash
# Expansão VR, plano C (docs/Expansao-VR-Quest3.md): sobe/desliga o Moonlight Web para o navegador do Quest, só na LAN.
# Uso: scripts/vr_web.sh start|stop|status
# HTTPS autoassinado (sem HTTPS o navegador usa decodificador lento), STUN do Google desligado, WebRTC em UDP 40000-40010.
# Não mexe no firewall: o ufw precisa do sudo do usuário (comando impresso por `start`).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DIR="$ROOT/data/vr_web/moonlight-web"; BIN="$DIR/package/web-server"; SRV="$DIR/package/server"
PORT=8443; UDP="40000:40010"
LAN="$(hostname -I | tr ' ' '\n' | grep -E '^(192\.168|10\.|172\.(1[6-9]|2[0-9]|3[01]))\.' | head -1)"

case "${1:-}" in
  start)
    [ -x "$BIN" ] || { echo "ERRO: $BIN não existe/não é executável (ver docs)."; exit 1; }
    [ -n "$LAN" ] || { echo "ERRO: sem IP de LAN."; exit 1; }
    pkill -x web-server 2>/dev/null; sleep 1
    mkdir -p "$SRV"
    if [ ! -s "$SRV/vr-cert.pem" ] || ! openssl x509 -in "$SRV/vr-cert.pem" -noout -checkend 3600 >/dev/null 2>&1 \
       || ! openssl x509 -in "$SRV/vr-cert.pem" -noout -ext subjectAltName 2>/dev/null | grep -q "$LAN"; then
      openssl req -x509 -newkey rsa:2048 -nodes -days 7 -subj "/CN=jarvis-vr" -addext "subjectAltName=IP:$LAN,DNS:localhost" \
        -keyout "$SRV/vr-key.pem" -out "$SRV/vr-cert.pem" 2>/dev/null && chmod 600 "$SRV/vr-key.pem" || { echo "ERRO ao gerar o certificado"; exit 1; }
    fi
    cd "$DIR/package" && BIND_ADDRESS="0.0.0.0:$PORT" SSL_PRIVATE_KEY="$SRV/vr-key.pem" SSL_CERTIFICATE="$SRV/vr-cert.pem" \
      WEBRTC_PORT_RANGE="40000:40010" DISABLE_DEFAULT_WEBRTC_ICE_SERVERS=true WEBRTC_NAT_1TO1_HOST="$LAN" \
      setsid nohup ./web-server > "$DIR/server.log" 2>&1 &
    sleep 3
    if ss -ltn | grep -q ":$PORT "; then
      echo "OK: https://$LAN:$PORT  (aceite o aviso do certificado)"
      echo "Se o Quest não conectar, libere no ufw (sudo, só a sub-rede):"
      echo "  sudo ufw allow from ${LAN%.*}.0/24 to any port $PORT proto tcp && sudo ufw allow from ${LAN%.*}.0/24 to any port $UDP proto udp"
    else echo "FALHA ao subir; veja $DIR/server.log"; exit 1; fi ;;
  stop)   pkill -x web-server && echo "desligado" || echo "não estava rodando" ;;
  status) pgrep -a web-server || echo "desligado"; ss -ltn | grep -E ":($PORT|8080) " ;;
  *) echo "uso: $0 start|stop|status"; exit 2 ;;
esac
