"""Regression tests for qualified-vs-absolute avoid conflicts in A2."""

import json
from pathlib import Path

import pytest

from poster_framework import OriginalRequest
from poster_framework.composition import CompositionPlanningPolicy, composition_negative
from poster_framework.layout_errors import LayoutContractError
from poster_framework.layout_fonts import FontFace, FontRegistry
from tests.visual.helpers import fonts

ROOT = Path(__file__).resolve().parents[2]

QUALIFIED = [
    (
        "A human face in the center of a reflective surface",
        "Futuristic sci-fi elements that feel disconnected from human emotion",
    ),
    (
        "A modern house with glowing memory fragments in its walls",
        "individual icons for home, migration, memory",
    ),
    (
        "A hands-on repair scene with people and tools",
        "Framing repair as a financial or economic solution",
    ),
    (
        "A vertical timeline with consumption symbols and plastic bottles",
        "overcrowding with symbols",
    ),
    (
        "A vast ocean surface with a slow rhythmic tide",
        "Generic slogans like 'Save the Ocean'",
    ),
    (
        "A series of city windows with expressions of introspection",
        "explicit facial expressions",
    ),
]

SAMPLES = [
    "examples/creative-director-samples/Qwen3-4B-Instruct-2507/ai-creativity-identity/visual-metaphor.json",
    "examples/creative-director-samples/Qwen3-4B-Instruct-2507/home-migration-memory/visual-metaphor.json",
    "examples/creative-director-samples/Qwen3-4B-Instruct-2507/repair-community-tomorrow/message-led.json",
    "examples/creative-director-samples/Qwen3-4B-Instruct-2507/time-consumption-ocean/message-led.json",
    "examples/creative-director-samples/Qwen3-4B-Instruct-2507/time-consumption-ocean/visual-metaphor.json",
    "examples/creative-director-samples/Qwen3-4B-Instruct-2507/urban-loneliness-connection-windows/message-led.json",
]


@pytest.mark.parametrize("subject,avoid", QUALIFIED)
def test_qualified_avoid_is_deferred_with_a_receipt(subject, avoid):
    negatives, deferred = composition_negative(
        {"visual_direction": {"main_subject": subject, "avoid": [avoid]}}, ""
    )
    assert deferred and deferred[0]["source"] == avoid
    assert avoid.lower() not in negatives.lower()
    assert "watermark" in negatives


@pytest.mark.parametrize("avoid", ["robot", "no robot", "without the robot"])
def test_bare_subject_negation_still_stops_the_run(avoid):
    with pytest.raises(LayoutContractError, match="absolute avoid item"):
        composition_negative(
            {
                "visual_direction": {
                    "main_subject": "A silver robot beside an empty chair",
                    "avoid": [avoid],
                }
            },
            "",
        )


@pytest.mark.parametrize("relative", SAMPLES)
def test_real_a1_conflict_samples_now_plan(relative):
    raw = json.loads((ROOT / relative).read_text(encoding="utf-8"))
    request = OriginalRequest.from_keywords("conflict-" + Path(relative).stem, raw["keywords"])
    f = fonts()
    registry = FontRegistry(
        {
            (family, weight): FontFace(family, weight, face.path, face.index, "test")
            for family, weights in f.families.items()
            for weight, face in weights.items()
        }
    )
    spec, evidence = CompositionPlanningPolicy().plan(raw, request, registry, "noto_sans_sc")
    assert spec["elements"]
    assert evidence["actual_subject_positions"] == "unknown"
    assert evidence["deferred_negative_preferences"]
