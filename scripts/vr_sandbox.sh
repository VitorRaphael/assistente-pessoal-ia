#!/bin/bash
# Expansão VR (experimental, ver docs/Expansao-VR-Quest3.md): instala os APKs no Quest 3 EMPRESTADO e desfaz tudo depois.
# Uso: scripts/vr_sandbox.sh deploy | rollback | status | checklist
# Sem sudo. Só toca no que ESTE script instalou: antes do deploy tira uma foto dos apps de terceiros e o rollback
# remove apenas o que apareceu a mais (nunca um app que o dono já tinha).
# Env: VR_APK_DIR (APKs, padrão data/vr_sandbox/apks), VR_STATE_DIR (padrão data/vr_sandbox), ADB (padrão adb).
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APK_DIR="${VR_APK_DIR:-$ROOT/data/vr_sandbox/apks}"
STATE="${VR_STATE_DIR:-$ROOT/data/vr_sandbox}"
ADB="${ADB:-adb}"
ANTES="$STATE/pacotes-antes.txt"; NOSSOS="$STATE/instalados.txt"

die() { echo "ERRO: $*" >&2; exit 1; }
pacotes() { "$ADB" shell pm list packages -3 2>/dev/null | tr -d '\r' | sed 's/^package://' | sort; }

um_aparelho() {
  command -v "$ADB" >/dev/null || die "adb não encontrado."
  local lista n
  lista="$("$ADB" devices 2>/dev/null | tr -d '\r' | awk 'NR>1 && NF {print $1" "$2}')"
  [ -n "$lista" ] || die "nenhum aparelho. Plugue o cabo USB-C com o visor no rosto e aceite 'Depurar USB'."
  echo "$lista" | grep -q unauthorized && die "adb 'unauthorized': aceite a janela no visor e marque 'Sempre permitir deste computador' (só para a sessão)."
  n="$(echo "$lista" | grep -c ' device$')"
  [ "$n" = 1 ] || die "esperava exatamente 1 aparelho, achei $n (desligue outros: o Tablet/celular também usam adb)."
}

deploy() {
  um_aparelho
  [ ! -s "$NOSSOS" ] || die "já há um deploy ativo ($NOSSOS). Rode 'rollback' antes."
  ls "$APK_DIR"/*.apk >/dev/null 2>&1 || die "nenhum .apk em $APK_DIR (Moonlight, Artemis e o app da IA)."
  mkdir -p "$STATE"; pacotes > "$ANTES"
  : > "$NOSSOS"
  local apk falhou=0
  for apk in "$APK_DIR"/*.apk; do
    echo "instalando $(basename "$apk")"
    # sem -r: se o dono já tem o app, a instalação recusa e nada dele é sobrescrito
    "$ADB" install "$apk" >/dev/null 2>&1 || { echo "  FALHA (ou já instalado pelo dono): $(basename "$apk")"; falhou=1; }
  done
  pacotes | comm -13 "$ANTES" - > "$NOSSOS"
  echo "instalados por este deploy: $(wc -l < "$NOSSOS")"; sed 's/^/  - /' "$NOSSOS"
  [ -s "$NOSSOS" ] || { rm -f "$NOSSOS"; die "nada foi instalado."; }
  echo; checklist; exit $falhou
}

rollback() {
  um_aparelho
  [ -f "$NOSSOS" ] || die "sem registro de deploy em $NOSSOS; nada a desfazer (não removo nada às cegas)."
  local pkg bad=0
  while read -r pkg; do
    [ -n "$pkg" ] || continue
    if "$ADB" uninstall "$pkg" 2>/dev/null | grep -q Success; then echo "removido: $pkg"; else echo "FALHA ao remover: $pkg"; bad=1; fi
  done < "$NOSSOS"
  local sobra; sobra="$(pacotes | comm -13 "$ANTES" -)"
  if [ -n "$sobra" ]; then echo "SOBROU no visor:"; echo "$sobra" | sed 's/^/  - /'; bad=1
  else echo "OK: lista de apps de terceiros idêntica à de antes."; fi
  [ "$bad" = 0 ] && rm -f "$NOSSOS" "$ANTES"
  rm -rf "$ROOT/data/vr_sandbox/tmp"
  echo; checklist_saida; exit $bad
}

status() {
  if [ -s "$NOSSOS" ]; then echo "deploy ATIVO; instalados:"; sed 's/^/  - /' "$NOSSOS"; else echo "sem deploy ativo."; fi
}

checklist() {
  cat <<'T'
Antes de usar (Zero-Trace):
  [ ] IPD anotado (régua física), Limite Estacionário criado (NUNCA 'Limpar histórico de limites')
  [ ] Perfil do dono (sem perfil secundário); não abrir o navegador do VR; gravar só pelo OBS no PC
  [ ] Quest no Wi-Fi 5 GHz local; firewall liberado só para a sub-rede: TCP 47984/47989/48010, UDP 47998-48000
T
}
checklist_saida() {
  cat <<'T'
Ao devolver:
  [ ] IPD de volta ao valor do amigo; Wi-Fi e teclado/mouse Bluetooth: Esquecer
  [ ] Logout dentro do app da IA (feito ANTES do rollback invalida o token)
  [ ] Sunshine (https://localhost:47990 no PC e no notebook): aba PIN/Clients, lixeira no cliente do VR (revoga o mTLS)
  [ ] Arquivos/Galeria do VR: nenhuma captura acidental; desligar o headset
T
}

case "${1:-}" in
  deploy) deploy ;; rollback) rollback ;; status) status ;; checklist) checklist; checklist_saida ;;
  *) echo "uso: $0 deploy|rollback|status|checklist"; exit 2 ;;
esac
