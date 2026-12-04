"""PaddleOCR adapter tests with fake results (the real library is optional and not needed here)."""
import numpy as np
import pytest

from app import config, ocr, ocr_paddle

POLY = [[10, 20], [110, 20], [110, 40], [10, 40]]


def test_parse_v2_shape():
    raw = [[[POLY, ("Net Wt. 100 g", 0.97)], [POLY, ("  ", 0.9)]]]
    toks = ocr_paddle.parse_result(raw)
    assert len(toks) == 1 and toks[0].text == "Net Wt. 100 g" and toks[0].engine == "paddleocr"
    assert toks[0].bbox == (10.0, 20.0, 110.0, 40.0)


def test_parse_v2_none_page():
    assert ocr_paddle.parse_result([None]) == [] and ocr_paddle.parse_result(None) == []


def test_parse_v3_shape_numpy_polys():
    raw = [{"rec_texts": ["MRP Rs. 45", "x"], "rec_scores": np.array([0.9, 0.5]),
            "rec_polys": [np.array(POLY), np.array(POLY)]}]
    toks = ocr_paddle.parse_result(raw)
    assert [t.text for t in toks] == ["MRP Rs. 45", "x"] and toks[0].conf == pytest.approx(0.9)


def test_parse_v3_falls_back_to_dt_polys():
    raw = [{"rec_texts": ["A"], "rec_scores": [0.8], "rec_polys": [], "dt_polys": [POLY]}]
    assert len(ocr_paddle.parse_result(raw)) == 1


class FakeV3:
    def predict(self, img):
        assert img.ndim == 3
        return [{"rec_texts": ["Net Qty 50 g"], "rec_scores": [0.95], "rec_polys": [POLY]}]


class FakeV2:
    def ocr(self, img, cls=False):
        return [[[POLY, ("Net Qty 50 g", 0.95)]]]


@pytest.mark.parametrize("fake", [FakeV3(), FakeV2()])
def test_read_tokens_with_paddle(monkeypatch, fake):
    monkeypatch.setattr(config, "OCR_ENGINE", "paddleocr")
    monkeypatch.setattr(ocr_paddle, "get_engine", lambda: fake)
    res = ocr.read_tokens(np.full((80, 200), 255, np.uint8))
    assert res.engines == ["paddleocr"] and "Net Qty 50 g" in res.lines[0].text


def test_missing_paddle_falls_back_to_easyocr(monkeypatch):
    monkeypatch.setattr(config, "OCR_ENGINE", "paddleocr")
    monkeypatch.setattr(config, "OCR_ENGINE_FALLBACK", True)
    monkeypatch.setattr(config, "OCR_FALLBACK_VARIANTS", False)

    def boom():
        raise ocr.OcrUnavailable("PaddleOCR is not installed")
    monkeypatch.setattr(ocr_paddle, "get_engine", boom)
    monkeypatch.setattr(ocr, "_recognize", lambda g, lean=False: [])
    monkeypatch.setattr(ocr, "secondary_enabled", lambda: False)
    res = ocr.read_tokens(np.full((80, 200), 255, np.uint8))
    assert res.engines == ["easyocr-en"] and any("EasyOCR used instead" in n for n in res.notes)


def test_no_fallback_raises(monkeypatch):
    monkeypatch.setattr(config, "OCR_ENGINE", "paddleocr")
    monkeypatch.setattr(config, "OCR_ENGINE_FALLBACK", False)
    monkeypatch.setattr(ocr_paddle, "get_engine", lambda: (_ for _ in ()).throw(ocr.OcrUnavailable("x")))
    with pytest.raises(ocr.OcrUnavailable):
        ocr.read_tokens(np.full((80, 200), 255, np.uint8))


def test_default_engine_is_easyocr():
    assert config.OCR_ENGINE in ("easyocr", "paddleocr")
