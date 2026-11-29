#!/usr/bin/env bash
# noErrors gate — TON Assets Registry (project id=24)
# Gerbang minimal: struktur registry valid + test integritas lulus.
# Exit 0 = HIJAU, non-zero = MERAH.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
TS="$(TZ=Asia/Jakarta date +%Y%m%d-%H%M%S)"
REPORT="$ROOT/reports/noerrors-$TS"
mkdir -p "$REPORT"
LOG="$REPORT/gate.log"
exec > >(tee -a "$LOG") 2>&1

# Interpreter DIPATOK (bukan `command -v python3`) supaya gerbang deterministik.
# Dulu gerbang "flapping": lolos bila shell pemanggil punya pytest di PATH
# (mis. venv agent), gagal di shell bersih (/usr/bin/python3 tanpa pytest).
# Urutan: env override -> venv khusus gerbang -> python sistem.
resolve_py() {
  local c
  for c in "${TON_ASSETS_GATE_PY:-}" \
           "/home/dev/.venvs/ton-assets-gate/bin/python" \
           "$(command -v python3)"; do
    [ -n "$c" ] && [ -x "$c" ] || continue
    if "$c" -c 'import pytest' >/dev/null 2>&1; then echo "$c"; return 0; fi
  done
  return 1
}

PY="$(resolve_py)"
if [ -z "$PY" ]; then
  echo "RESULT: FAIL — tidak ada interpreter Python dengan modul pytest."
  echo "  Perbaikan: python3 -m venv /home/dev/.venvs/ton-assets-gate && \\"
  echo "             /home/dev/.venvs/ton-assets-gate/bin/pip install pytest"
  echo "  atau set TON_ASSETS_GATE_PY=/path/to/python"
  echo "{\"gate\":\"noErrors\",\"project\":24,\"status\":\"fail\",\"reason\":\"no python with pytest\"}"
  exit 1
fi

FAIL=0
pass() { echo "RESULT: PASS — $1"; }
fail() { echo "RESULT: FAIL — $1"; FAIL=1; }

echo "Workspace : $ROOT"
echo "Python    : $($PY --version 2>&1)"
echo "Mulai     : $(TZ=Asia/Jakarta date '+%Y-%m-%d %H:%M:%S WIB')"

echo; echo "===== [1] Berkas registry JSON ====="
for f in accounts.json collections.json jettons.json; do
  if [ -f "$f" ] && $PY -c "import json,sys;json.load(open('$f'))" 2>/dev/null; then
    echo "  $f OK ($($PY -c "import json;print(len(json.load(open('$f'))))") entri)"
  else
    echo "  $f RUSAK/HILANG"; FAIL=1
  fi
done
[ "$FAIL" -eq 0 ] && pass "accounts/collections/jettons valid JSON" || fail "berkas registry JSON tidak valid"

echo; echo "===== [2] Skrip tool Python (kompilasi) ====="
if $PY -m py_compile generator.py parser.py dexes.py utlis.py; then pass "kompilasi 4 skrip tool"; else fail "kompilasi skrip tool"; fi

echo; echo "===== [3] Test integritas registry ====="
if $PY -m pytest -q tests >/dev/null 2>&1; then
  pass "pytest tests/ ($($PY -m pytest -q tests 2>&1 | tail -1))"
else
  FAIL=1; fail "pytest tests/"; $PY -m pytest -q tests 2>&1 | tail -15
fi

echo; echo "===== RINGKASAN ====="
echo "Selesai : $(TZ=Asia/Jakarta date '+%Y-%m-%d %H:%M:%S WIB')"
if [ "$FAIL" -eq 0 ]; then
  echo "{\"gate\":\"noErrors\",\"project\":24,\"workspace\":\"$ROOT\",\"status\":\"pass\",\"timestamp\":\"$(TZ=Asia/Jakarta date '+%Y-%m-%d %H:%M:%S WIB')\",\"log\":\"$LOG\"}"
  echo "GERBANG noErrors: PASS"
else
  echo "{\"gate\":\"noErrors\",\"project\":24,\"workspace\":\"$ROOT\",\"status\":\"fail\",\"timestamp\":\"$(TZ=Asia/Jakarta date '+%Y-%m-%d %H:%M:%S WIB')\",\"log\":\"$LOG\"}"
  echo "GERBANG noErrors: FAIL"
fi
exit "$FAIL"
