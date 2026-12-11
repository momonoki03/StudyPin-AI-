#!/usr/bin/env bash
# StudyPin 실행 (macOS / Linux)
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/.installed ]; then
  echo "StudyPin 처음 설치 중 (1~2분)..."
  # 맥 기본 python3 는 3.9라서, 새로 설치한 3.10 이상을 먼저 찾아요
  PY=""
  for c in python3.14 python3.13 python3.12 python3.11 python3.10 \
           /Library/Frameworks/Python.framework/Versions/Current/bin/python3 python3; do
    if command -v "$c" >/dev/null 2>&1 &&
       "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1; then
      PY="$c"
      break
    fi
  done
  if [ -z "$PY" ]; then
    echo "Python 3.10 이상이 없어요. https://www.python.org/downloads/ 에서 설치한 뒤 다시 실행해 주세요."
    exit 1
  fi
  [ -x .venv/bin/python ] || "$PY" -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install "pypdfium2>=4.20" "pillow>=9.0"
  .venv/bin/python -m pip install "pywebview>=5.0" || echo "pywebview 설치 실패: 브라우저 앱 창으로 열려요."
  touch .venv/.installed
fi
exec .venv/bin/python app.py "$@"
