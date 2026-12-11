#!/usr/bin/env bash
# StudyPin 한 줄 설치 (macOS / Linux)
#
#   터미널을 열고 아래 한 줄을 붙여넣어요:
#   curl -fsSL https://raw.githubusercontent.com/momonoki03/StudyPin-AI-/main/install.sh | bash
#
# 하는 일: git, Python 3.10+ 확인 → 앱 내려받기(git clone) → 패키지 설치(앱 폴더의 .venv 에만)
#          → (맥) 응용 프로그램 폴더에 StudyPin 앱 만들기 → 앱 실행
# 이미 설치돼 있으면 새 버전을 받고(git pull) 다시 켜요. 핀, 대화, 설정은 그대로예요.
#
# 바꿀 수 있는 값 (환경변수):
#   STUDYPIN_DIR          설치할 폴더 (기본: ~/StudyPin)
#   STUDYPIN_NO_SHORTCUT  1이면 앱 바로가기를 만들지 않아요
#   STUDYPIN_NO_LAUNCH    1이면 설치만 하고 켜지 않아요

# 내려받다가 끊겨도 반쯤 실행되지 않게, 전체를 함수로 감싸고 맨 끝에서 불러요.
main() {
  set -euo pipefail
  local REPO="https://github.com/momonoki03/StudyPin-AI-.git"
  local DIR="${STUDYPIN_DIR:-$HOME/StudyPin}"
  local OS
  OS="$(uname -s)"

  say() { printf '  %s\n' "$*"; }
  step() { printf '\n\033[36m▶ %s\033[0m\n' "$*"; }
  fail() { printf '\n  \033[31m[설치 중단] %s\033[0m\n' "$*"; exit 1; }

  printf '\n\033[32mStudyPin 설치를 시작해요\033[0m\n'
  say "설치 폴더: $DIR"

  # 1) git (맥은 개발자 도구에 들어 있어요)
  step "1/5 git 확인"
  if ! git --version >/dev/null 2>&1 </dev/null; then
    if [ "$OS" = "Darwin" ]; then
      xcode-select --install >/dev/null 2>&1 </dev/null || true
      fail "개발자 도구가 필요해요. 방금 뜬 창에서 [설치]를 누르고, 설치가 끝나면 이 명령을 다시 실행해 주세요."
    fi
    fail "git을 먼저 설치해 주세요 (예: sudo apt install git)."
  fi
  say "$(git --version)"

  # 2) Python 3.10 이상 (맥 기본 python3 는 3.9라서 새로 깔린 것을 먼저 찾아요)
  step "2/5 Python 3.10 이상 확인"
  local PY="" c
  for c in python3.14 python3.13 python3.12 python3.11 python3.10 \
           /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
           /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if command -v "$c" >/dev/null 2>&1 &&
       "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' >/dev/null 2>&1 </dev/null; then
      PY="$(command -v "$c")"
      break
    fi
  done
  if [ -z "$PY" ]; then
    if [ "$OS" = "Darwin" ]; then
      fail "Python 3.10 이상이 없어요. https://www.python.org/downloads/macos/ 에서 macOS installer(.pkg)를 받아 설치하고, 터미널을 다시 열어 이 명령을 다시 실행해 주세요."
    fi
    fail "Python 3.10 이상과 venv 를 설치해 주세요 (예: sudo apt install python3 python3-venv)."
  fi
  say "Python: $PY ($("$PY" -c 'import sys; print(sys.version.split()[0])' </dev/null))"

  # 3) 앱 내려받기 / 새 버전 받기
  step "3/5 앱 내려받기"
  if [ -d "$DIR/.git" ]; then
    say "이미 설치돼 있어요. 새 버전을 받아요."
    git -C "$DIR" pull --ff-only </dev/null || say "(새 버전을 받지 못했어요. 지금 있는 버전으로 계속해요.)"
  elif [ -d "$DIR" ] && [ -n "$(ls -A "$DIR" 2>/dev/null)" ]; then
    fail "$DIR 폴더가 이미 있고 비어 있지 않아요. 다른 폴더를 쓰려면 STUDYPIN_DIR=경로 를 앞에 붙여 다시 실행해 주세요."
  else
    git clone --depth 1 "$REPO" "$DIR" </dev/null || fail "앱을 내려받지 못했어요. 인터넷 연결을 확인해 주세요."
  fi

  # 4) 패키지 (앱 폴더 안의 .venv 에만 설치해요. 시스템 Python은 건드리지 않아요)
  step "4/5 필요한 패키지 설치 (1~2분)"
  local VPY="$DIR/.venv/bin/python"
  if [ ! -x "$VPY" ]; then
    "$PY" -m venv "$DIR/.venv" </dev/null || fail "가상 환경(.venv)을 만들지 못했어요. (리눅스: sudo apt install python3-venv)"
  fi
  "$VPY" -m pip install --upgrade pip --quiet --disable-pip-version-check </dev/null
  "$VPY" -m pip install "pypdfium2>=4.20" "pillow>=9.0" --quiet --disable-pip-version-check </dev/null ||
    fail "패키지를 설치하지 못했어요. 인터넷 연결을 확인하고 다시 실행해 주세요."
  "$VPY" -m pip install "pywebview>=5.0" --quiet --disable-pip-version-check </dev/null ||
    say "(pywebview 설치 실패: 별도 앱 창 대신 브라우저 앱 창으로 열려요. 기능은 같아요.)"
  touch "$DIR/.venv/.installed"
  chmod +x "$DIR/run_mac_linux.sh" 2>/dev/null || true

  # 5) 바로가기: 맥은 ~/Applications/StudyPin.app (Launchpad, Spotlight, Dock에서 켤 수 있어요)
  step "5/5 바로가기 만들기"
  if [ "${STUDYPIN_NO_SHORTCUT:-}" = "1" ]; then
    say "건너뛰었어요."
  elif [ "$OS" = "Darwin" ] && command -v osacompile >/dev/null 2>&1; then
    local APPDIR="$HOME/Applications"
    mkdir -p "$APPDIR"
    rm -rf "$APPDIR/StudyPin.app"
    osacompile -o "$APPDIR/StudyPin.app" \
      -e "do shell script \"cd \" & quoted form of \"$DIR\" & \" && ./.venv/bin/python app.py >/dev/null 2>&1 &\"" </dev/null
    if [ -f "$DIR/web/studypin.icns" ]; then
      cp "$DIR/web/studypin.icns" "$APPDIR/StudyPin.app/Contents/Resources/applet.icns"
      touch "$APPDIR/StudyPin.app"
    fi
    say "만들었어요: $APPDIR/StudyPin.app (Launchpad나 Spotlight에서 StudyPin 으로 찾을 수 있어요)"
  else
    say "다음부터는 터미널에서 $DIR/run_mac_linux.sh 로 켜요."
  fi

  printf '\n\033[32m설치를 마쳤어요!\033[0m\n'
  if ! command -v claude >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/claude" ]; then
    say "Claude 구독으로 답을 받으려면 Claude Code도 필요해요. 아래를 실행하고, 끝나면 claude 를 실행해 로그인하세요:"
    say "  curl -fsSL https://claude.ai/install.sh | bash"
    say "(API 키나 로컬 AI로 쓸 거라면 건너뛰어도 돼요.)"
  fi
  say "새 버전은 앱 안의 [업데이트] 버튼으로 받아요."

  if [ "${STUDYPIN_NO_LAUNCH:-}" != "1" ]; then
    (cd "$DIR" && nohup ./.venv/bin/python app.py >/dev/null 2>&1 </dev/null &)
    say "StudyPin을 켰어요."
  fi
}

main "$@"
