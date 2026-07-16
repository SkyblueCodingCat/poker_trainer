#!/usr/bin/env bash
set -euo pipefail

if [[ -z "${API_BASE_URL:-}" ]]; then
  echo "API_BASE_URL is required for an internal release build." >&2
  exit 2
fi

case "$API_BASE_URL" in
  https://localhost*|https://127.0.0.1*|https://10.0.2.2*|https://\[::1\]*)
    echo "API_BASE_URL cannot point at loopback for an internal release build." >&2
    exit 2
    ;;
  https://*) ;;
  *)
    echo "API_BASE_URL must use HTTPS for an internal release build." >&2
    exit 2
    ;;
esac

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FLUTTER_BIN="${FLUTTER_BIN:-flutter}"
VERSION="$(awk '/^version:/ {print $2; exit}' "$ROOT/pubspec.yaml")"
OUTPUT_NAME="poker-trainer-ai-${VERSION//+/-}-internal-debug-signed.apk"
OUTPUT_DIR="$ROOT/build/internal"

cd "$ROOT"
"$FLUTTER_BIN" build apk --release \
  --dart-define="API_BASE_URL=$API_BASE_URL"

mkdir -p "$OUTPUT_DIR"
cp "$ROOT/build/app/outputs/flutter-apk/app-release.apk" "$OUTPUT_DIR/$OUTPUT_NAME"
shasum -a 256 "$OUTPUT_DIR/$OUTPUT_NAME" | tee "$OUTPUT_DIR/$OUTPUT_NAME.sha256"
echo "INTERNAL ONLY (debug-signed; not for Play Store): $OUTPUT_DIR/$OUTPUT_NAME"
