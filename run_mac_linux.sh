#!/usr/bin/env bash
# StudyPin 실행 (macOS / Linux)
set -e
cd "$(dirname "$0")"
if [ ! -f .venv/.installed ]; then
  echo "StudyPin 처음 설치 중 (1~2분)..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip
  .venv/bin/python -m pip install "pypdfium2>=4.20" "pillow>=9.0"
  .venv/bin/python -m pip install "pywebview>=5.0" || echo "pywebview 설치 실패: 브라우저 앱 창으로 열려요."
  touch .venv/.installed
fi
exec .venv/bin/python app.py "$@"
