from pathlib import Path

import numpy as np
import pytest

from app.box_detector import letterbox
from app.classifier import crop_normalized, square_pad_resize

SAMPLE = Path(__file__).resolve().parents[1] / "assets" / "samples" / "20000.jpg"
TWO = Path(__file__).resolve().parents[1] / "assets" / "samples" / "dos-billetes.jpg"
TEN = Path(__file__).resolve().parents[1] / "assets" / "samples" / "10000.jpg"


def test_crop_normalized_clips_to_image_bounds():
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    crop = crop_normalized(image, (0.0, 0.0, 1.0, 1.0), pad=0.15)
    assert crop.shape == (100, 200, 3)


def test_square_pad_resize_keeps_aspect_and_gray_padding():
    crop = np.full((50, 100, 3), 200, dtype=np.uint8)
    square = square_pad_resize(crop, size=256)
    assert square.shape == (256, 256, 3)
    assert tuple(square[0, 0]) == (114, 114, 114)
    assert tuple(square[128, 128]) == (200, 200, 200)


def test_letterbox_returns_normalized_chw_tensor():
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    tensor, scale, pad_x, pad_y = letterbox(image)
    assert tensor.shape == (1, 3, 640, 640)
    assert tensor.dtype == np.float32
    assert 0.0 <= float(tensor.min()) <= float(tensor.max()) <= 1.0
    assert scale == pytest.approx(3.2)
    assert pad_x == 0
    assert pad_y == 160


@pytest.mark.integration
def test_two_stage_classifies_two_banknotes():
    from app.two_stage import TwoStageDetector

    detector = TwoStageDetector()
    result = detector.detect(TWO.read_bytes())
    denominations = {item["denomination"] for item in result["detections"]}
    assert denominations == {5_000, 100_000}
    assert all(item["confidence"] >= 0.90 for item in result["detections"])
    assert all(item["classifier_confidence"] > 0.90 for item in result["detections"])


@pytest.mark.integration
def test_two_stage_close_up_still_meets_threshold():
    from app.two_stage import TwoStageDetector

    detector = TwoStageDetector()
    result = detector.detect(SAMPLE.read_bytes())
    assert result["status"] == "single"
    assert result["detections"][0]["denomination"] == 20_000
    assert result["detections"][0]["confidence"] >= 0.90


@pytest.mark.integration
def test_two_stage_ten_thousand_sample():
    from app.two_stage import TwoStageDetector

    detector = TwoStageDetector()
    result = detector.detect(TEN.read_bytes())
    assert result["status"] == "single"
    assert result["detections"][0]["denomination"] == 10_000
    assert result["detections"][0]["confidence"] >= 0.90
