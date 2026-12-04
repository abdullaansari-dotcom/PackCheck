"""Optional PaddleOCR backend (``OCR_ENGINE=paddleocr``).

Returns the same ``Token`` objects as the EasyOCR path, so layout, fusion and the rules engine do not
know which engine read the label. Handles both PaddleOCR result shapes:

* 2.x  ``ocr.ocr(img, cls=True)`` -> ``[[ [polygon, (text, conf)], ... ]]``
* 3.x  ``ocr.predict(img)``       -> ``[ {rec_texts, rec_scores, rec_polys | dt_polys, ...} ]``

PaddleOCR is listed in requirements.txt but only used when OCR_ENGINE=paddleocr. Importing this module is safe
without it; ``get_engine()`` raises ``OcrUnavailable`` instead.
"""
from __future__ import annotations

import logging
import os
import threading
from typing import Any, List

import numpy as np

from . import config
from .layout import Token

log = logging.getLogger("packcheck.ocr.paddle")

_engine = None
_lock = threading.Lock()
ENGINE_NAME = "paddleocr"


def _unavailable(msg: str, exc: Exception = None):
    from .ocr import OcrUnavailable
    return OcrUnavailable(msg) if exc is None else OcrUnavailable(msg + f": {exc}")


def get_engine():
    """Create the PaddleOCR object once (it loads the models)."""
    global _engine
    with _lock:
        if _engine is not None:
            return _engine
        if not config.PADDLE_MKLDNN:
            # PaddlePaddle 3.x on many Windows CPUs fails in oneDNN ("ConvertPirAttribute2RuntimeAttribute not
            # support"); turning it off is slightly slower but works. Must be set before paddle is imported.
            os.environ.setdefault("FLAGS_use_mkldnn", "0")
        try:
            import paddleocr  # lazy: optional dependency
        except ImportError as e:
            raise _unavailable("PaddleOCR is not installed (pip install -r requirements.txt)", e) from e
        lang = config.PADDLE_LANG
        major = str(getattr(paddleocr, "__version__", "3")).split(".")[0]
        try:
            if major == "2":
                _engine = paddleocr.PaddleOCR(use_angle_cls=False, lang=lang, use_gpu=config.OCR_GPU, show_log=False)
            else:
                kw = dict(lang=lang, device="gpu" if config.OCR_GPU else "cpu",
                          use_doc_orientation_classify=False, use_doc_unwarping=False,
                          use_textline_orientation=False)
                try:
                    _engine = paddleocr.PaddleOCR(enable_mkldnn=config.PADDLE_MKLDNN, **kw)
                except (TypeError, ValueError):  # a version without that option
                    _engine = paddleocr.PaddleOCR(**kw)
        except Exception as e:  # bad version/args or model download failure
            raise _unavailable("PaddleOCR could not start", e) from e
        return _engine


def _as_bgr(gray: np.ndarray) -> np.ndarray:
    if gray.ndim == 2:
        return np.stack([gray] * 3, axis=-1).astype(np.uint8, copy=False)
    return gray


def _poly_to_box(poly) -> tuple:
    pts = np.asarray(poly, dtype=float).reshape(-1, 2)
    return (float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max()))


def _get(obj: Any, key: str):
    if isinstance(obj, dict):
        return obj.get(key)
    try:
        return obj[key]
    except Exception:
        return getattr(obj, key, None)


def parse_result(raw) -> List[Token]:
    """Turn a PaddleOCR 2.x or 3.x result into Tokens. Never raises on an odd entry; skips it."""
    tokens: List[Token] = []
    if not raw:
        return tokens

    def add(poly, text, conf):
        text = (str(text) if text is not None else "").strip()
        if not text or poly is None:
            return
        try:
            tokens.append(Token(text, float(conf), _poly_to_box(poly), ENGINE_NAME))
        except Exception:
            log.debug("skipped malformed PaddleOCR entry", exc_info=True)

    for page in raw:
        if page is None:
            continue
        texts = _get(page, "rec_texts") if not isinstance(page, (list, tuple)) else None
        if texts is not None:  # 3.x
            scores = _get(page, "rec_scores")
            polys = _get(page, "rec_polys")
            if polys is None or len(polys) == 0:
                polys = _get(page, "dt_polys")
            if polys is None:
                continue
            scores = list(scores) if scores is not None else [0.0] * len(texts)
            for poly, text, conf in zip(polys, texts, scores):
                add(poly, text, conf)
        else:  # 2.x: page is a list of [polygon, (text, conf)]
            for item in page:
                try:
                    poly, (text, conf) = item[0], item[1]
                except Exception:
                    continue
                add(poly, text, conf)
    return tokens


def recognize(gray: np.ndarray) -> List[Token]:
    eng = get_engine()
    img = _as_bgr(gray)
    try:
        if hasattr(eng, "predict"):
            raw = eng.predict(img)
        else:
            raw = eng.ocr(img, cls=False)
    except Exception as e:
        raise _unavailable("PaddleOCR failed while reading", e) from e
    return parse_result(raw)
