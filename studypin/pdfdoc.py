"""PDF 렌더링과 텍스트 추출 (pypdfium2 + Pillow).

pdfium은 여러 스레드에서 동시에 쓰면 안 되기 때문에 모든 호출을 하나의 잠금으로 감싸요.
파일은 메모리로 읽어서 열기 때문에 앱이 켜져 있어도 PDF 파일을 지우거나 바꿀 수 있어요.
"""
from __future__ import annotations

import io
import re
import threading
from collections import OrderedDict
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw

_lock = threading.RLock()
_docs: "OrderedDict[str, tuple]" = OrderedDict()  # path -> (mtime, size, PdfDocument)
_MAX_DOCS = 6
_cache: "OrderedDict[tuple, bytes]" = OrderedDict()
_cache_bytes = 0
_MAX_CACHE_BYTES = 160 * 1024 * 1024


class PdfError(Exception):
    pass


def _open(path: str):
    p = str(path)
    try:
        st = Path(p).stat()
    except OSError as e:
        raise PdfError(f"파일을 열 수 없어요: {e}")
    entry = _docs.get(p)
    if entry and entry[0] == st.st_mtime and entry[1] == st.st_size:
        _docs.move_to_end(p)
        return entry[2]
    if entry:
        _close(entry[2])
        del _docs[p]
    try:
        data = Path(p).read_bytes()
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as e:
        raise PdfError(f"PDF를 열 수 없어요. 암호가 걸렸거나 손상된 파일일 수 있어요. ({e})")
    except OSError as e:
        raise PdfError(f"파일을 읽을 수 없어요: {e}")
    _docs[p] = (st.st_mtime, st.st_size, doc)
    while len(_docs) > _MAX_DOCS:
        _, old = _docs.popitem(last=False)
        _close(old[2])
    return doc


def _close(doc) -> None:
    try:
        doc.close()
    except Exception:
        pass


def _page(doc, index: int):
    if not 0 <= index < len(doc):
        raise PdfError("페이지 번호가 범위를 벗어났어요")
    return doc[index]


def page_count(path: str) -> int:
    with _lock:
        return len(_open(path))


def page_sizes(path: str) -> list[list[float]]:
    with _lock:
        doc = _open(path)
        sizes = []
        for i in range(len(doc)):
            page = doc[i]
            try:
                w, h = page.get_size()
                sizes.append([round(w, 2), round(h, 2)])
            finally:
                page.close()
        return sizes


def _to_rgb(bitmap) -> Image.Image:
    img = bitmap.to_pil()
    if img.mode != "RGB":
        img = img.convert("RGB")
    return img


def render_page(path: str, key: str, index: int, width: int) -> bytes:
    """화면 표시용 페이지 이미지 (JPEG). key는 문서 id라서 내용이 바뀌면 캐시도 바뀌어요."""
    global _cache_bytes
    width = int(max(120, min(width, 4200)))
    ck = (key, index, width)
    with _lock:
        hit = _cache.get(ck)
        if hit is not None:
            _cache.move_to_end(ck)
            return hit
        doc = _open(path)
        page = _page(doc, index)
        try:
            w, _h = page.get_size()
            scale = max(0.05, min(width / max(w, 1), 10.0))
            bitmap = page.render(scale=scale)
            img = _to_rgb(bitmap)
            bitmap.close()
        finally:
            page.close()
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=90, subsampling=0)
        data = buf.getvalue()
        _cache[ck] = data
        _cache_bytes += len(data)
        while _cache_bytes > _MAX_CACHE_BYTES and _cache:
            _, old = _cache.popitem(last=False)
            _cache_bytes -= len(old)
        return data


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def text_for_pin(path: str, index: int, x: float, y: float) -> tuple[str, str]:
    """(핀 주변 텍스트, 페이지 전체 텍스트)."""
    with _lock:
        doc = _open(path)
        page = _page(doc, index)
        textpage = None
        try:
            textpage = page.get_textpage()
            full = _clean_text(textpage.get_text_range())
            near = ""
            try:
                if page.get_rotation() == 0:
                    left, bottom, right, top = page.get_bbox()
                    pw, ph = right - left, top - bottom
                    cx, cy = left + x * pw, top - y * ph
                    hw, hh = pw * 0.24, ph * 0.12
                    near = _clean_text(
                        textpage.get_text_bounded(
                            left=max(left, cx - hw), bottom=max(bottom, cy - hh),
                            right=min(right, cx + hw), top=min(top, cy + hh),
                        )
                    )
            except Exception:
                near = ""
            return near[:1500], full[:6000]
        finally:
            if textpage is not None:
                textpage.close()
            page.close()


def pin_image(path: str, index: int, x: float, y: float, long_edge: int = 1568) -> bytes:
    """AI에게 보낼 페이지 이미지 (핀 위치에 빨간 원 표시, PNG)."""
    with _lock:
        doc = _open(path)
        page = _page(doc, index)
        try:
            w, h = page.get_size()
            scale = long_edge / max(w, h, 1)
            bitmap = page.render(scale=scale)
            img = _to_rgb(bitmap)
            bitmap.close()
        finally:
            page.close()
    W, H = img.size
    cx, cy = x * W, y * H
    r = max(14, int(max(W, H) * 0.02))
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(229, 57, 53, 55), outline=(229, 57, 53, 255), width=max(3, r // 5))
    d.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=(229, 57, 53, 255))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
