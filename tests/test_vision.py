from pathlib import Path

import numpy as np
import pytest

from app.vision import YOLO26Detector

SAMPLE = Path(__file__).resolve().parents[1] / "assets" / "samples" / "20000.jpg"
TWO = Path(__file__).resolve().parents[1] / "assets" / "samples" / "dos-billetes.jpg"
TEN = Path(__file__).resolve().parents[1] / "assets" / "samples" / "10000.jpg"


def test_projection_threshold_class_and_normalization():
    rows = np.array(
        [
            [-10, -20, 660, 700, 0.91, 5],
            [0, 0, 640, 640, 0.89, 0],
            [0, 0, 640, 640, 0.99, 99],
        ],
        dtype=np.float32,
    )
    detections = YOLO26Detector._project(rows, 640, 640, 1.0, 0, 0, 0.90)
    assert len(detections) == 1
    detection = detections[0]
    assert detection.denomination == 20_000
    assert detection.class_id == 5
    assert detection.box == (0.0, 0.0, 1.0, 1.0)


@pytest.mark.integration
def test_real_model_detects_twenty_thousand_sample():
    detector = YOLO26Detector()
    result = detector.detect(SAMPLE.read_bytes())
    assert result["status"] == "single"
    assert result["detections"][0]["denomination"] == 20_000
    assert result["detections"][0]["confidence"] >= 0.90
    assert result["inference_ms"] > 0


@pytest.mark.integration
def test_low_confidence_detection_becomes_a_candidate():
    detector = YOLO26Detector()
    result = detector.detect(SAMPLE.read_bytes(), threshold=0.99)
    assert result["detections"] == []
    assert result["candidates"]
    assert result["candidates"][0]["denomination"] == 20_000
    assert 0.55 <= result["candidates"][0]["confidence"] < 0.99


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
