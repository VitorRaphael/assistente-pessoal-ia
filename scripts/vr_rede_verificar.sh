#!/bin/bash
# Expansão VR (docs/Expansao-VR-Quest3.md), opção "nenhum app": o Quest só usa Moonlight/Artemis, então o que importa é o
# Sunshine do PC (e do notebook) ouvir na LAN. Só leitura, sem sudo. Saída OK/FALHA/AVISO; exit 1 se algo falhou.
# Uso: scripts/vr_rede_verificar.sh [IP_LAN_DO_NOTEBOOK]
bad=0
ok()   { echo "OK     $1"; }
fail() { echo "FALHA  $1"; bad=1; }
warn() { echo "AVISO  $1"; }
chk()  { if eval "$2" >/dev/null 2>&1; then ok "$1"; else fail "$1"; fi; }

LAN="$(hostname -I | tr ' ' '\n' | grep -E '^(192\.168|10\.|172\.(1[6-9]|2[0-9]|3[01]))\.' | head -1)"
[ -n "$LAN" ] && ok "PC na LAN: $LAN (sub-rede ${LAN%.*}.0/24); Quest e PC têm de estar nela, em Wi-Fi 5 GHz" || fail "PC sem IP de LAN"
S="$(ss -ltnuH 2>/dev/null)"
for p in tcp:47984 tcp:47989 tcp:48010 udp:47998 udp:47999 udp:48000; do
  chk "Sunshine do PC ouvindo em todas as interfaces ${p/:/ }" 'echo "$S" | grep -E "^${p%%:*} .*(0\.0\.0\.0|\*|\[::\]):${p##*:} "'
done
chk "Sunshine do PC responde pelo IP da LAN" '[ -n "$LAN" ] && curl -sk -m3 "http://$LAN:47989/serverinfo" | grep -q "<root"'
if ufw status >/dev/null 2>&1; then
  ufw status | grep -qE '47984|47989|48010|47998' && ok "ufw libera as portas do Sunshine" || fail "ufw sem regra para o Sunshine"
else
  warn "ufw ativo e não dá para ler sem sudo. Se o Moonlight do Quest não achar o PC, rode (substitua pela sua sub-rede):"
  NET="192.168.X.0/24"; [ -n "$LAN" ] && NET="${LAN%.*}.0/24"
  echo "         sudo ufw allow from $NET to any port 47984,47989,48010 proto tcp && sudo ufw allow from $NET to any port 47998:48000 proto udp"
fi
ss -ltnH 2>/dev/null | grep -q '0.0.0.0:47990' && warn "painel do Sunshine (47990) está aberto na LAN; é protegido por senha, mas na casa de terceiros convém não ligar o Quest em rede de visitantes"
NB="${1:-}"   # (dentro de chk, $1 seria o rótulo; por isso a variável)
if [ -n "$NB" ]; then
  chk "Sunshine do notebook ($NB) responde na LAN" 'curl -sk -m3 "http://$NB:47989/serverinfo" | grep -q "<root"'
else
  warn "IP de LAN do notebook não informado: rode de novo com o IP para checar o Sunshine dele (necessário para o Artemis)"
fi
exit $bad
