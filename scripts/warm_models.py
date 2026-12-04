"""Downloads the OCR models (PaddleOCR and EasyOCR) so they are ready before the first scan.

Used while building the Docker image. Safe to run locally too. Always exits 0: a failed download is printed,
and that engine simply fetches its models on first use instead."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("FLAGS_use_mkldnn", "0")

from app import ocr  # noqa: E402


def step(name, fn):
    t = time.time()
    try:
        fn()
        print(f"[warm_models] {name}: ready ({time.time() - t:.0f}s)")
    except Exception as e:  # noqa: BLE001
        print(f"[warm_models] {name}: FAILED, will download on first use instead ({e})")


def paddle():
    from app import ocr_paddle
    ocr_paddle.get_engine()


step("PaddleOCR", paddle)
step("EasyOCR (English)", lambda: ocr._get_reader("primary"))  # also the fallback if PaddleOCR fails
if ocr.secondary_enabled():
    step("EasyOCR (Hindi)", lambda: ocr._get_reader("secondary"))
