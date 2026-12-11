# StudyPin 한 줄 설치 (Windows)
#
#   PowerShell을 열고 아래 한 줄을 붙여넣어요:
#   irm https://raw.githubusercontent.com/momonoki03/StudyPin-AI-/main/install.ps1 | iex
#
# 하는 일: git, Python 3.10+ 확인(없으면 winget으로 설치) → 앱 내려받기(git clone) → 패키지 설치
#          → 바탕화면과 시작 메뉴에 바로가기 → 앱 실행
# 이미 설치돼 있으면 새 버전을 받고(git pull) 다시 켜요. 핀, 대화, 설정은 그대로예요.
#
# 바꿀 수 있는 값 (환경변수):
#   STUDYPIN_DIR          설치할 폴더 (기본: 사용자 폴더\StudyPin)
#   STUDYPIN_NO_SHORTCUT  1이면 바로가기를 만들지 않아요
#   STUDYPIN_SHORTCUT_DIR 바로가기를 이 폴더에만 만들어요 (시험용)
#   STUDYPIN_NO_LAUNCH    1이면 설치만 하고 켜지 않아요

& {
  $ErrorActionPreference = 'Stop'
  $Repo = 'https://github.com/momonoki03/StudyPin-AI-.git'
  $Dir = if ($env:STUDYPIN_DIR) { $env:STUDYPIN_DIR } else { Join-Path $HOME 'StudyPin' }

  function Say([string]$m) { Write-Host "  $m" }
  function Step([string]$m) { Write-Host ""; Write-Host "▶ $m" -ForegroundColor Cyan }
  function Fail([string]$m) { Write-Host ""; Write-Host "  [설치 중단] $m" -ForegroundColor Red; throw 'StudyPin 설치를 마치지 못했어요.' }
  function Has([string]$c) { [bool](Get-Command $c -ErrorAction SilentlyContinue) }
  function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
  }
  function Winget-Install([string]$id, [string]$name, [string[]]$extra = @()) {
    if (-not (Has winget)) { return $false }
    Say "$name 이(가) 없어서 설치해요. 잠시 기다려 주세요…"
    & winget install --id $id -e --source winget --accept-package-agreements --accept-source-agreements --silent @extra | Out-Host
    Refresh-Path
    return $true
  }

  # Python 3.10 이상인 python.exe 경로를 찾아요 (Microsoft Store 바로가기는 건너뛰어요)
  function Find-Python {
    # 큰따옴표를 넣지 마세요: Windows PowerShell 5.1은 외부 프로그램 인자 속 "를 지워 버려요
    $check = 'import sys; sys.version_info >= (3, 10) and print(sys.executable)'
    $cands = @()
    if (Has py) { $cands += , @('py', '-3') }
    foreach ($n in 'python', 'python3') {
      $c = Get-Command $n -ErrorAction SilentlyContinue
      if ($c -and $c.Source -notlike '*\WindowsApps\*') { $cands += , @($c.Source) }
    }
    foreach ($d in (Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*", "$env:ProgramFiles\Python3*" -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending)) {
      if (Test-Path "$($d.FullName)\python.exe") { $cands += , @("$($d.FullName)\python.exe") }
    }
    foreach ($c in $cands) {
      try {
        $exe = $c[0]; $rest = @($c | Select-Object -Skip 1)
        $out = (& $exe @rest -c $check 2>$null | Select-Object -Last 1)
        if ($out -and (Test-Path $out)) { return $out.Trim() }
      } catch { }
    }
    return $null
  }

  Write-Host ""
  Write-Host "StudyPin 설치를 시작해요" -ForegroundColor Green
  Say "설치 폴더: $Dir"

  # 1) git
  Step '1/5 git 확인'
  if (-not (Has git)) {
    Winget-Install 'Git.Git' 'git' | Out-Null
    if (-not (Has git) -and (Test-Path "$env:ProgramFiles\Git\cmd\git.exe")) { $env:Path += ";$env:ProgramFiles\Git\cmd" }
  }
  if (-not (Has git)) { Fail 'git을 찾지 못했어요. https://git-scm.com/download/win 에서 설치한 뒤 이 명령을 다시 실행해 주세요.' }
  Say (& git --version)

  # 2) Python
  Step '2/5 Python 3.10 이상 확인'
  $py = Find-Python
  if (-not $py) {
    Winget-Install 'Python.Python.3.12' 'Python 3.12' @('--scope', 'user') | Out-Null
    $py = Find-Python
  }
  if (-not $py) {
    Fail 'Python 3.10 이상을 찾지 못했어요. https://www.python.org/downloads/ 에서 설치할 때 "Add python.exe to PATH"를 체크하고, 이 명령을 다시 실행해 주세요.'
  }
  Say "Python: $py"

  # 3) 앱 내려받기 / 새 버전 받기
  Step '3/5 앱 내려받기'
  if (Test-Path (Join-Path $Dir '.git')) {
    Say '이미 설치돼 있어요. 새 버전을 받아요.'
    & git -C $Dir pull --ff-only | Out-Host
    if ($LASTEXITCODE -ne 0) { Say '(새 버전을 받지 못했어요. 지금 있는 버전으로 계속해요.)' }
  } elseif ((Test-Path $Dir) -and (Get-ChildItem $Dir -Force | Select-Object -First 1)) {
    Fail "$Dir 폴더가 이미 있고 비어 있지 않아요. 다른 폴더를 쓰려면 `$env:STUDYPIN_DIR 에 경로를 넣고 다시 실행해 주세요."
  } else {
    & git clone --depth 1 $Repo $Dir | Out-Host
    if ($LASTEXITCODE -ne 0) { Fail '앱을 내려받지 못했어요. 인터넷 연결을 확인해 주세요.' }
  }

  # 4) 패키지 설치 (앱 폴더 안의 .venv 에만 설치해요)
  Step '4/5 필요한 패키지 설치 (1~2분)'
  $venvPy = Join-Path $Dir '.venv\Scripts\python.exe'
  if (-not (Test-Path $venvPy)) {
    & $py -m venv (Join-Path $Dir '.venv')
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) { Fail '가상 환경(.venv)을 만들지 못했어요.' }
  }
  & $venvPy -m pip install --upgrade pip --quiet --disable-pip-version-check | Out-Host
  & $venvPy -m pip install 'pypdfium2>=4.20' 'pillow>=9.0' --quiet --disable-pip-version-check | Out-Host
  if ($LASTEXITCODE -ne 0) { Fail '패키지를 설치하지 못했어요. 인터넷 연결을 확인하고 다시 실행해 주세요.' }
  & $venvPy -m pip install 'pywebview>=5.0' --quiet --disable-pip-version-check | Out-Host
  if ($LASTEXITCODE -ne 0) { Say '(pywebview 설치 실패: 별도 앱 창 대신 Edge 앱 창으로 열려요. 기능은 같아요.)' }
  Set-Content -Path (Join-Path $Dir '.venv\.installed') -Value 'ok' -Encoding ascii

  # 5) 바로가기
  Step '5/5 바로가기 만들기'
  $pyw = Join-Path $Dir '.venv\Scripts\pythonw.exe'
  if ($env:STUDYPIN_NO_SHORTCUT -eq '1') {
    Say '건너뛰었어요.'
  } else {
    $places = if ($env:STUDYPIN_SHORTCUT_DIR) { @($env:STUDYPIN_SHORTCUT_DIR) } else {
      @([Environment]::GetFolderPath('Desktop'), (Join-Path ([Environment]::GetFolderPath('Programs')) ''))
    }
    $shell = New-Object -ComObject WScript.Shell
    foreach ($p in $places) {
      if (-not (Test-Path $p)) { continue }
      $lnk = $shell.CreateShortcut((Join-Path $p 'StudyPin.lnk'))
      $lnk.TargetPath = $pyw
      $lnk.Arguments = '"' + (Join-Path $Dir 'app.py') + '"'
      $lnk.WorkingDirectory = $Dir
      $lnk.IconLocation = (Join-Path $Dir 'web\studypin.ico')
      $lnk.Description = 'StudyPin'
      $lnk.Save()
      Say "만들었어요: $(Join-Path $p 'StudyPin.lnk')"
    }
  }

  # Claude Code 안내 (구독으로 답변 받기)
  $claude = (Has claude) -or (Test-Path "$HOME\.local\bin\claude.exe")
  Write-Host ""
  Write-Host "설치를 마쳤어요!" -ForegroundColor Green
  if (-not $claude) {
    Say 'Claude 구독으로 답을 받으려면 Claude Code도 필요해요. PowerShell에서 아래를 실행하고, 끝나면 claude 를 실행해 로그인하세요:'
    Say '  irm https://claude.ai/install.ps1 | iex'
    Say '(API 키나 로컬 AI로 쓸 거라면 건너뛰어도 돼요.)'
  }
  Say '다음부터는 바탕화면의 StudyPin 아이콘으로 켜요. 새 버전은 앱 안의 [업데이트] 버튼으로 받아요.'

  if ($env:STUDYPIN_NO_LAUNCH -ne '1') {
    Start-Process -FilePath $pyw -ArgumentList ('"' + (Join-Path $Dir 'app.py') + '"') -WorkingDirectory $Dir
    Say 'StudyPin을 켰어요.'
  }
}
