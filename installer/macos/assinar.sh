#!/bin/bash
# Assinatura e notarização da Apple para o Ipê (próxima versão depois da 0.100.176).
#
#   installer/macos/assinar.sh app  dist/Ipe.app      assina cada binário de dentro e o aplicativo (Developer ID,
#                                                     hardened runtime, carimbo de tempo)
#   installer/macos/assinar.sh dmg  Ipe-X-macos-Y.dmg assina o .dmg, manda para a notarização da Apple, espera,
#                                                     grampeia o resultado ("staple") e confere com o Gatekeeper
#
# Variáveis (secrets do GitHub): APPLE_CERT_P12 (o .p12 do certificado "Developer ID Application", em base64),
# APPLE_CERT_SENHA (a senha do .p12), APPLE_API_KEY (o conteúdo do arquivo AuthKey_XXXX.p8), APPLE_API_KEY_ID e
# APPLE_API_ISSUER (da chave de API do App Store Connect, usada só na notarização).
set -euo pipefail
modo="$1"; alvo="$2"
AQUI="$(cd "$(dirname "$0")" && pwd)"

for v in APPLE_CERT_P12 APPLE_CERT_SENHA; do
  [ -n "${!v:-}" ] || { echo "::error::falta o secret $v"; exit 1; }
done

# chaveiro temporário com o certificado (some no fim do job do GitHub)
CHAVEIRO="$RUNNER_TEMP/ipe-assinatura.keychain-db"
if [ ! -f "$CHAVEIRO" ]; then
  SENHA_CH="$(openssl rand -hex 16)"
  security create-keychain -p "$SENHA_CH" "$CHAVEIRO"
  security set-keychain-settings -lut 7200 "$CHAVEIRO"
  security unlock-keychain -p "$SENHA_CH" "$CHAVEIRO"
  echo "$APPLE_CERT_P12" | base64 --decode > "$RUNNER_TEMP/cert.p12"
  security import "$RUNNER_TEMP/cert.p12" -k "$CHAVEIRO" -P "$APPLE_CERT_SENHA" -T /usr/bin/codesign
  rm -f "$RUNNER_TEMP/cert.p12"
  security set-key-partition-list -S apple-tool:,apple: -s -k "$SENHA_CH" "$CHAVEIRO" >/dev/null
  security list-keychains -d user -s "$CHAVEIRO" $(security list-keychains -d user | tr -d '"')
fi
ID="$(security find-identity -v -p codesigning "$CHAVEIRO" | grep -o '"Developer ID Application: [^"]*"' | head -1 | tr -d '"')"
[ -n "$ID" ] || { echo "::error::o .p12 não tem um certificado 'Developer ID Application'"; exit 1; }
echo "Assinando como: $ID"

assinar() {   # $1 = arquivo ou pasta
  codesign --force --timestamp --options runtime --entitlements "$AQUI/entitlements.plist" \
           --keychain "$CHAVEIRO" --sign "$ID" "$1"
}

case "$modo" in
  app)
    # binários dentro de .tar.gz (o PostgreSQL embutido, ipe/pg/pg16.tar.gz): a Apple confere também o que vai
    # compactado. Abre, assina cada Mach-O e compacta de novo, com os mesmos caminhos.
    while IFS= read -r -d '' tgz; do
      tmp="$(mktemp -d)"
      tar -xzf "$tgz" -C "$tmp"
      m=0
      while IFS= read -r -d '' f; do
        if file -b "$f" | grep -q "Mach-O"; then assinar "$f"; m=$((m+1)); fi
      done < <(find "$tmp" -type f -print0)
      if [ "$m" -gt 0 ]; then
        abs="$(cd "$(dirname "$tgz")" && pwd)/$(basename "$tgz")"
        ( cd "$tmp" && COPYFILE_DISABLE=1 tar -czf "$abs.novo" $(ls -A) ) && mv "$abs.novo" "$abs"
        echo "$m binários assinados dentro de ${tgz##*/}"
      fi
      rm -rf "$tmp"
    done < <(find "$alvo/Contents" -name "*.tar.gz" -type f -print0)
    # de dentro para fora: cada binário Mach-O, depois os frameworks, depois o aplicativo
    n=0
    while IFS= read -r -d '' f; do
      if file -b "$f" | grep -q "Mach-O"; then assinar "$f"; n=$((n+1)); fi
    done < <(find "$alvo/Contents" -type f -print0)
    while IFS= read -r -d '' fw; do assinar "$fw"; done < <(find "$alvo/Contents" -name "*.framework" -type d -print0)
    assinar "$alvo"
    echo "$n binários assinados"
    codesign --verify --deep --strict --verbose=2 "$alvo"
    ;;
  dmg)
    codesign --force --timestamp --keychain "$CHAVEIRO" --sign "$ID" "$alvo"
    for v in APPLE_API_KEY APPLE_API_KEY_ID APPLE_API_ISSUER; do
      [ -n "${!v:-}" ] || { echo "::error::falta o secret $v"; exit 1; }
    done
    printf '%s\n' "$APPLE_API_KEY" > "$RUNNER_TEMP/AuthKey.p8"
    xcrun notarytool submit "$alvo" --key "$RUNNER_TEMP/AuthKey.p8" --key-id "$APPLE_API_KEY_ID" \
          --issuer "$APPLE_API_ISSUER" --wait --timeout 40m --output-format json | tee "$RUNNER_TEMP/notarizacao.json"
    if ! grep -q '"status" *: *"Accepted"' "$RUNNER_TEMP/notarizacao.json"; then
      SUB="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["id"])' "$RUNNER_TEMP/notarizacao.json")"
      echo "----- relatório da Apple ($SUB) -----"
      xcrun notarytool log "$SUB" --key "$RUNNER_TEMP/AuthKey.p8" --key-id "$APPLE_API_KEY_ID" \
            --issuer "$APPLE_API_ISSUER" || true
      rm -f "$RUNNER_TEMP/AuthKey.p8"
      echo "::error::a Apple não aceitou a notarização (o relatório está acima)"; exit 1
    fi
    rm -f "$RUNNER_TEMP/AuthKey.p8"
    xcrun stapler staple "$alvo"
    xcrun stapler validate "$alvo"
    spctl --assess --type open --context context:primary-signature --verbose=2 "$alvo"
    ;;
  *) echo "uso: $0 app|dmg CAMINHO"; exit 2 ;;
esac
