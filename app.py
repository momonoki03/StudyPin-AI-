"""StudyPin 실행 파일.

    python app.py            # 앱 창으로 실행 (pywebview가 없으면 Edge/Chrome 앱 창)
    python app.py --browser  # 항상 Edge/Chrome 앱 창으로 실행
    python app.py --server   # 서버만 실행하고 주소를 출력 (문제 확인용)
"""
from __future__ import annotations

import argparse
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

# pythonw.exe로 실행하면 콘솔이 없어서 print가 실패해요. 미리 막아둬요.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

sys.path.insert(0, str(Path(__file__).resolve().parent))

from studypin import ai, config, db, server, sync, updater  # noqa: E402

log = logging.getLogger("studypin")


def setup_logging() -> None:
    config.ensure_dirs()
    try:
        if config.LOG_PATH.exists() and config.LOG_PATH.stat().st_size > 2 * 1024 * 1024:
            os.replace(config.LOG_PATH, config.LOG_PATH.with_suffix(".old.log"))
    except OSError:
        pass
    handler = logging.FileHandler(config.LOG_PATH, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)


def set_windows_app_id() -> None:
    """작업 표시줄에서 python이 아니라 StudyPin이라는 별도 앱으로 보이게 해요 (창을 만들기 전에 호출)."""
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("StudyPin.App")
    except Exception:
        log.exception("AppUserModelID 설정 실패")


def set_window_icon(title: str) -> bool:
    """이 프로세스의 StudyPin 창에 web/studypin.ico 아이콘을 붙여요 (Windows 전용)."""
    if os.name != "nt":
        return True
    ico = config.WEB_DIR / "studypin.ico"
    if not ico.is_file():
        log.info("아이콘 파일이 없어요: %s", ico)
        return True
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = wintypes.HANDLE
    user32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                                  ctypes.c_int, ctypes.c_int, wintypes.UINT]
    user32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.SendMessageW.restype = wintypes.LPARAM
    IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x0080
    big = user32.LoadImageW(None, str(ico), IMAGE_ICON, user32.GetSystemMetrics(11),
                            user32.GetSystemMetrics(12), LR_LOADFROMFILE)
    small = user32.LoadImageW(None, str(ico), IMAGE_ICON, user32.GetSystemMetrics(49),
                              user32.GetSystemMetrics(50), LR_LOADFROMFILE)
    pid = os.getpid()
    found: list = []
    enum_proc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if buf.value == title:
                found.append(hwnd)
        return True

    user32.EnumWindows(enum_proc(_cb), 0)
    for hwnd in found:
        if big:
            user32.SendMessageW(hwnd, WM_SETICON, 1, big)
        if small:
            user32.SendMessageW(hwnd, WM_SETICON, 0, small)
    return bool(found)


def set_mac_dock_icon() -> None:
    """Dock 아이콘을 파이썬 로켓 대신 web/studypin.icns 로 바꿔요 (macOS 전용)."""
    if sys.platform != "darwin":
        return
    icon_path = config.WEB_DIR / "studypin.icns"
    if not icon_path.is_file():
        icon_path = config.WEB_DIR / "studypin_mac_1024.png"
    if not icon_path.is_file():
        log.info("맥 아이콘 파일이 없어요: %s", icon_path)
        return
    try:
        from AppKit import NSApplication, NSImage  # type: ignore
        from PyObjCTools import AppHelper  # type: ignore
    except Exception as e:
        log.info("pyobjc를 불러오지 못해서 Dock 아이콘을 바꾸지 못했어요: %s", e)
        return

    def _apply():
        try:
            image = NSImage.alloc().initWithContentsOfFile_(str(icon_path))
            if image is not None:
                NSApplication.sharedApplication().setApplicationIconImage_(image)
        except Exception:
            log.exception("Dock 아이콘 설정 실패")

    # AppKit은 메인 스레드에서만 만져야 해요.
    AppHelper.callAfter(_apply)


def run_native(url: str) -> bool:
    """pywebview로 독립된 앱 창을 띄워요. 실패하면 False."""
    try:
        import webview  # type: ignore
    except Exception as e:
        log.info("pywebview를 불러오지 못해서 브라우저 앱 창으로 실행해요: %s", e)
        return False
    try:
        kwargs = dict(width=1500, height=920, min_size=(960, 600), background_color="#F4F3EE")
        try:
            window = webview.create_window(config.APP_NAME, url, text_select=True, **kwargs)
        except TypeError:
            window = webview.create_window(config.APP_NAME, url, **kwargs)
        server.WINDOW = window
        server.NATIVE = True

        def _maximize():
            try:
                window.maximize()
            except Exception:
                pass
            try:
                set_mac_dock_icon()
            except Exception:
                log.exception("Dock 아이콘 설정 실패")
            for _ in range(20):  # 창이 화면에 나타날 때까지 잠깐 기다렸다가 아이콘을 붙여요
                try:
                    if set_window_icon(config.APP_NAME):
                        break
                except Exception:
                    log.exception("창 아이콘 설정 실패")
                    break
                time.sleep(0.3)

        start_kwargs: dict = {}
        if os.name == "nt":
            start_kwargs["gui"] = "edgechromium"
        webview.start(_maximize, **start_kwargs)
        return True
    except Exception:
        log.exception("pywebview 창을 띄우지 못했어요")
        server.WINDOW = None
        server.NATIVE = False
        return False


def _find_app_browser() -> str | None:
    if os.name == "nt":
        roots = [os.environ.get(k) for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
        rels = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"]
        for rel in rels:
            for root in roots:
                if root and Path(root, rel).is_file():
                    return str(Path(root, rel))
        return shutil.which("msedge") or shutil.which("chrome")
    if sys.platform == "darwin":
        for app in ("Google Chrome", "Microsoft Edge", "Chromium", "Brave Browser"):
            p = Path(f"/Applications/{app}.app/Contents/MacOS/{app}")
            if p.is_file():
                return str(p)
        return None
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser"):
        found = shutil.which(name)
        if found:
            return found
    return None


def run_browser(url: str) -> None:
    """Edge/Chrome의 '앱 모드'(주소창 없는 창)로 띄우고, 창이 닫히면 종료해요."""
    exe = _find_app_browser()
    profile = config.DATA_DIR / "browser_profile"
    started = time.time()
    if exe:
        try:
            proc = subprocess.Popen([
                exe, f"--app={url}", f"--user-data-dir={profile}", "--no-first-run",
                "--no-default-browser-check", "--window-size=1500,920",
            ])
            proc.wait()
        except OSError:
            log.exception("브라우저 앱 창을 띄우지 못했어요")
        if time.time() - started > 8:
            return  # 사용자가 창을 닫았어요
        # 창이 금방 닫혔다면 이미 열린 브라우저에 넘겨졌거나 실행에 실패한 거예요.
        for _ in range(30):
            if server.LAST_HEARTBEAT:
                break
            time.sleep(0.5)
        if not server.LAST_HEARTBEAT:
            webbrowser.open(url)
    else:
        webbrowser.open(url)
    # 창 프로세스를 추적할 수 없으면 화면이 보내는 신호(heartbeat)가 끊길 때 종료해요.
    while True:
        time.sleep(5)
        last = server.LAST_HEARTBEAT
        if last and time.time() - last > 45:
            return
        if not last and time.time() - started > 180:
            return


def main() -> None:
    parser = argparse.ArgumentParser(description="StudyPin")
    parser.add_argument("--browser", action="store_true", help="Edge/Chrome 앱 창으로 실행")
    parser.add_argument("--server", action="store_true", help="서버만 실행하고 주소를 출력")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()

    setup_logging()
    set_windows_app_id()
    db.init(config.DB_PATH)
    config.get()

    httpd = server.make_server(args.port)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = server.app_url()
    log.info("StudyPin %s 시작: 데이터 폴더 %s", config.APP_VERSION, config.DATA_DIR)
    sync.reconfigure()  # 설정에 따라 동기화 서버(맥미니) 또는 동기화 루프(그램)를 켜요
    updater.start_background()  # GitHub에 새 버전이 있는지 가끔 확인해요

    try:
        if args.server:
            print(url, flush=True)
            while True:
                time.sleep(3600)
        if args.browser or not run_native(url):
            run_browser(url)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            sync.shutdown()  # 클라이언트면 마지막으로 한 번 (최대 5초) 동기화
        except Exception:
            log.exception("동기화 종료 실패")
        ai.cancel_all()
        httpd.shutdown()
        db.close()
        log.info("StudyPin 종료")
        if server.RESTART:
            try:
                updater.relaunch()
            except Exception:
                log.exception("다시 켜기 실패")


if __name__ == "__main__":
    main()
