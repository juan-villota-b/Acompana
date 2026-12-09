import cv2
import numpy as np
import pytest

from app.ocr import SpanishOcr

HEADER = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"


def tsv_row(word, confidence):
    return f"5\t1\t1\t1\t1\t1\t0\t0\t20\t10\t{confidence}\t{word}\n"


def test_tsv_rejects_meaningless_artifacts():
    payload = HEADER + tsv_row("a", 80) + tsv_row("$", 20)
    assert SpanishOcr._parse_tsv(payload)["text"] == ""


def test_tsv_rejects_short_noise_words():
    payload = HEADER + tsv_row("Sr", 70) + tsv_row("ÓN", 60) + tsv_row("2", 50) + tsv_row("ES", 55)
    assert SpanishOcr._parse_tsv(payload)["text"] == ""


def test_tsv_accepts_short_amount_and_reports_confidence():
    payload = HEADER + tsv_row("20000", 96) + tsv_row("PESOS", 90)
    result = SpanishOcr._parse_tsv(payload)
    assert result["text"] == "20000 PESOS"
    assert result["confidence"] == 93


@pytest.mark.integration
def test_real_ocr_reads_printed_spanish_text():
    image = np.full((300, 1000, 3), 255, np.uint8)
    cv2.putText(image, "BANCO DE LA REPUBLICA", (25, 100), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 3)
    cv2.putText(image, "20000 PESOS", (25, 210), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    ok, encoded = cv2.imencode(".jpg", image)
    assert ok
    result = SpanishOcr().read(encoded.tobytes())
    assert "BANCO DE LA REPUBLICA" in result["text"]
    assert "20000 PESOS" in result["text"]
    assert result["confidence"] >= 30
