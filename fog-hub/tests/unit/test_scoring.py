"""Tests unitaires pour le moteur de scoring du fog-hub (pure Python, sans vidéo)."""

import pytest
from fog_hub.domain.scoring import (
    DEFAULT_REASON_WEIGHTS,
    classify,
    compute_score,
)


def test_score_zero_no_reasons():
    assert compute_score([], DEFAULT_REASON_WEIGHTS) == 0


def test_score_clamped_at_100():
    all_reasons = list(DEFAULT_REASON_WEIGHTS.keys())
    score = compute_score(all_reasons, DEFAULT_REASON_WEIGHTS)
    assert score == 100


def test_score_loitering_night():
    score = compute_score(["loitering_near_car", "night"], DEFAULT_REASON_WEIGHTS)
    assert score == 20 + 15


def test_score_fight_critical():
    score = compute_score(["fight"], DEFAULT_REASON_WEIGHTS)
    assert score == 50
    assert classify(score) == "suspect"


def test_score_vehicle_theft_critical():
    score = compute_score(["vehicle_theft", "night"], DEFAULT_REASON_WEIGHTS)
    assert score == 75
    assert classify(score) == "critical"


def test_classify_boundaries():
    assert classify(0) == "info"
    assert classify(29) == "info"
    assert classify(30) == "suspect"
    assert classify(59) == "suspect"
    assert classify(60) == "critical"
    assert classify(100) == "critical"

