"""A2 must consume the whole A1 brief, not only copy and main_subject."""

import copy

import pytest

from poster_framework import OriginalRequest
from poster_framework.composition import CompositionPlanningPolicy, compile_composition_prompt
from poster_framework.layout_fonts import FontFace, FontRegistry
from poster_framework.layout_planner import _visual_prompt, plan_poster_spec
from poster_framework.layout_signals import (
    alignment,
    build_prompt,
    extract_signals,
    focus_point_norm,
    named_color_to_hex,
    palette_colors,
    preferred_template,
    template_hints,
    typography_weights,
)
from poster_framework.quality_layout import QualityPlanningPolicy
from tests.visual.helpers import fonts

ROOT_KEYS = {
    "keywords", "interpretation", "audience", "objective", "core_message",
    "concept", "copy", "visual_direction", "layout", "palette", "avoid",
}


def raw_a1() -> dict:
    return {
        "keywords": ["home", "migration", "memory"],
        "interpretation": "A fragmented home carries memory across moves.",
        "audience": "Young renters reflecting on repeated relocation.",
        "objective": "Turn moving house into a story about carrying memory.",
        "core_message": "Home travels in the objects we keep.",
        "concept": {
            "title": "The Carry",
            "central_idea": "A home reassembled from packed fragments.",
            "connection_to_keywords": "Migration is the movement, memory the cargo, home the destination.",
        },
        "copy": {"headline": "Home in Nine Boxes", "subtitle": "Everything we carry.", "call_to_action": "Pack light."},
        "visual_direction": {
            "main_subject": "A stack of moving boxes in an empty room",
            "setting": "Bare apartment at dusk",
            "visual_relationship": "Boxes occupy the left, doorway on the right",
            "supporting_elements": ["taped labels", "a single lamp"],
            "style": "quiet editorial photograph",
            "mood": "reflective and calm",
            "avoid": ["crowded desks"],
        },
        "layout": {
            "focal_point": "boxes lower left",
            "composition": "horizontal split, left to right",
            "reading_order": "boxes first, then the doorway",
            "typography": "bold black sans-serif headline, aligned to the left",
        },
        "palette": {"colors": ["#101820", "#F2E8D5", "#8C5A2B"], "rationale": "Warm paper against night."},
        "avoid": ["clutter", "brands"],
    }


def adapted_brief() -> dict:
    raw = raw_a1()
    return {
        "schema_version": "0.1.0",
        "run_id": "signals-run",
        "brief_version": 2,
        "request_ref": "req",
        "intent": {
            "concept": raw["concept"]["central_idea"],
            "core_message": raw["core_message"],
            "visual_style": raw["visual_direction"]["style"],
            "interpretation": raw["interpretation"],
            "audience": raw["audience"],
            "objective": raw["objective"],
            "palette": raw["palette"],
        },
        "keyword_bindings": [],
        "copy": {
            "title": {"text": raw["copy"]["headline"], "origin": "a1.copy.headline", "must_preserve": True},
            "subtitle": {"text": raw["copy"]["subtitle"], "origin": "a1.copy.subtitle", "must_preserve": True},
        },
        "visual_requirements": copy.deepcopy(raw["visual_direction"]),
        "layout_intent": copy.deepcopy(raw["layout"]),
        "assumptions": [],
        "reference_notes": [
            {"source_file": "creative-director-v2.json", "original_a1": raw, "mapping": "lossless"}
        ],
        "open_issues": [],
    }


def test_raw_a1_exposes_every_field() -> None:
    signals = extract_signals(raw_a1())
    assert signals.source == "a1.raw"
    assert signals.title == "Home in Nine Boxes"
    assert signals.subtitle == "Everything we carry."
    assert signals.cta == "Pack light."
    assert signals.interpretation and signals.audience and signals.objective
    assert signals.concept_title == "The Carry"
    assert signals.central_idea and signals.connection_to_keywords
    assert signals.core_message
    assert signals.main_subject and signals.setting and signals.visual_relationship
    assert signals.supporting_elements == ("taped labels", "a single lamp")
    assert signals.style and signals.mood
    assert signals.focal_point and signals.composition and signals.reading_order and signals.typography
    assert signals.palette_colors == ("#101820", "#F2E8D5", "#8C5A2B")
    assert signals.palette_rationale == "Warm paper against night."
    assert "clutter" in signals.avoid and "crowded desks" in signals.avoid


def test_adapted_brief_keeps_the_original_a1_document_readable() -> None:
    signals = extract_signals(adapted_brief())
    assert signals.source == "brief+original_a1"
    assert signals.title == "Home in Nine Boxes"
    assert signals.visual_relationship == "Boxes occupy the left, doorway on the right"
    assert signals.interpretation == "A fragmented home carries memory across moves."
    assert signals.palette_colors[0] == "#101820"


def test_adapted_brief_without_original_document_still_works() -> None:
    brief = adapted_brief()
    brief.pop("reference_notes")
    signals = extract_signals(brief)
    assert signals.source == "brief.adapted"
    assert signals.main_subject == "A stack of moving boxes in an empty room"
    assert signals.setting == "Bare apartment at dusk"
    assert signals.central_idea == "A home reassembled from packed fragments."


def test_palette_is_found_under_intent_and_raw_document() -> None:
    assert palette_colors({"intent": {"palette": {"colors": ["#112233"]}}}) == ("#112233",)
    assert palette_colors({"reference_notes": [{"original_a1": raw_a1()}]})[0] == "#101820"


def test_prompt_uses_subject_relationship_setting_style_and_mood() -> None:
    prompt = build_prompt(extract_signals(raw_a1()))
    for fragment in (
        "A stack of moving boxes in an empty room",
        "Visual relationship:",
        "Setting: Bare apartment at dusk",
        "Style: quiet editorial photograph",
        "Mood: reflective and calm",
        "no text",
    ):
        assert fragment in prompt


def test_prompt_cap_drops_low_priority_fields_but_keeps_subject() -> None:
    prompt = build_prompt(extract_signals(raw_a1()), max_chars=140)
    assert prompt.startswith("A stack of moving boxes in an empty room")
    assert "Supporting elements" not in prompt
    assert "Mood:" not in prompt


def test_focus_point_is_only_claimed_when_a1_states_one() -> None:
    assert focus_point_norm(extract_signals({"copy": {"title": "x"}})) is None
    lower_left = focus_point_norm(extract_signals(raw_a1()))
    assert lower_left is not None
    assert lower_left[0] == pytest.approx(0.35)
    assert lower_left[1] == pytest.approx(0.65)


def test_template_hints_map_a1_wording() -> None:
    raw = raw_a1()
    assert preferred_template(extract_signals(raw), "framed_hero_v1") == "split_stack_v1"
    raw["layout"]["composition"] = "headline at top, image beneath"
    raw["layout"]["reading_order"] = "headline first"
    assert preferred_template(extract_signals(raw), "split_stack_v1") == "framed_hero_v1"
    quiet = {"copy": {"title": "x"}}
    assert template_hints(extract_signals(quiet))["framed_hero_v1"] == 0
    assert preferred_template(extract_signals(quiet), "framed_hero_v1") == "framed_hero_v1"


def test_alignment_and_weight_are_taken_from_typography() -> None:
    signals = extract_signals(raw_a1())
    assert alignment(signals) == "left"
    title_weight, body_weight = typography_weights(signals)
    assert title_weight == 800 and body_weight == 400
    assert typography_weights(extract_signals({"copy": {"title": "x"}})) == (700, 400)


def test_default_planner_uses_layout_intent_and_focal_point() -> None:
    request = OriginalRequest.from_keywords("signals-plan", ["home", "migration", "memory"])
    brief = {
        "copy": {"title": "Home in Nine Boxes", "subtitle": "Everything we carry."},
        "layout_intent": raw_a1()["layout"],
        "visual_requirements": raw_a1()["visual_direction"],
    }
    spec = plan_poster_spec(brief, request=request)
    assert spec["template_id"] == "split_stack_v1"
    hero = spec["elements"][0]
    assert hero["focus_point_norm"] == [0.35, 0.65]
    title = next(element for element in spec["elements"] if element["id"] == "title")
    assert title["align"] == "left"


def test_named_a1_palette_colors_are_mapped() -> None:
    assert named_color_to_hex("forest green") == "#2E6B4F"
    assert named_color_to_hex("cream") == "#F2E8D5"
    assert named_color_to_hex("deep ocean blue") is not None
    assert named_color_to_hex("brand aqua") is None
    assert palette_colors({"palette": {"colors": ["forest green", "cream"]}}) == ("#2E6B4F", "#F2E8D5")


def test_named_color_modifiers_shift_known_colors() -> None:
    from poster_framework.layout_fonts import relative_luminance

    ice_blue = named_color_to_hex("ice blue")
    blue = named_color_to_hex("blue")
    assert ice_blue and blue and ice_blue != blue
    assert relative_luminance(ice_blue) > relative_luminance(blue)
    assert named_color_to_hex("hot coral") != named_color_to_hex("coral")


def test_default_planner_uses_named_palette_instead_of_defaults() -> None:
    request = OriginalRequest.from_keywords("signals-named-palette", ["home", "migration"])
    spec = plan_poster_spec(
        {"copy": {"title": "Quiet"}, "palette": {"colors": ["forest green", "cream"]}},
        request=request,
    )
    assert spec["design_tokens"]["palette"][:2] == ["#2E6B4F", "#F2E8D5"]


def test_raw_a1_bindings_carry_interpretation_and_keyword_connection() -> None:
    raw = raw_a1()
    request = OriginalRequest.from_keywords("signals-connection", raw["keywords"])
    spec = plan_poster_spec(raw, request=request)
    evidence = spec["keyword_element_bindings"][0]["layout_evidence"]
    assert "A fragmented home carries memory" in evidence
    assert "Migration is the movement" in evidence


def test_default_planner_reads_palette_under_intent() -> None:
    request = OriginalRequest.from_keywords("signals-palette", ["home", "migration"])
    spec = plan_poster_spec(
        {"copy": {"title": "Quiet"}, "intent": {"palette": {"colors": ["#112233", "#EEEEEE"]}}},
        request=request,
    )
    assert spec["design_tokens"]["palette"][0] == "#112233"


def test_default_planner_places_approved_cta_when_space_exists() -> None:
    request = OriginalRequest.from_keywords("signals-cta", ["home", "migration"])
    spec = plan_poster_spec(
        {
            "copy": {"title": "Home in Nine Boxes", "subtitle": "Everything we carry.", "cta": "Pack light."},
            "layout_intent": {"composition": "horizontal split, left to right"},
        },
        request=request,
    )
    cta = next(element for element in spec["elements"] if element["id"] == "cta")
    assert cta["text"] == "Pack light."
    assert cta["box"]["y"] > 1244 - 200
    assert cta["box"]["y"] + cta["box"]["height"] <= 1244


def test_default_planner_refuses_to_drop_cta_without_safe_space() -> None:
    from poster_framework import TextOverflowError

    request = OriginalRequest.from_keywords("signals-cta-fail", ["home", "migration"])
    with pytest.raises(TextOverflowError):
        plan_poster_spec(
            {"copy": {"title": "Home", "subtitle": "Everything we carry.", "cta": "Pack light."}},
            request=request,
            template_id="framed_hero_v1",
        )


def test_quality_policy_records_the_full_signal_set() -> None:
    f = fonts()
    registry = FontRegistry(
        {(k, w): FontFace(k, w, v.path, v.index, "test") for k, weights in f.families.items() for w, v in weights.items()}
    )
    raw = raw_a1()
    request = OriginalRequest.from_keywords("signals-quality", raw["keywords"])
    spec, evidence = QualityPlanningPolicy().plan(raw, request, registry, "noto_sans_sc")
    record = evidence["creative_signals"]
    assert record["audience"] and record["objective"] and record["interpretation"]
    assert record["palette_rationale"] == "Warm paper against night."
    assert record["pixel_observation"] == "none"
    assert spec["elements"][0]["focus_point_norm"] == [0.35, 0.65]


def test_composition_prompt_uses_extra_direction_within_token_budget() -> None:
    raw = raw_a1()
    prompt, _, deferred = compile_composition_prompt(raw, "side_by_side", "right")
    assert "Bare apartment at dusk" in prompt
    assert "reflective and calm" in prompt

    prompt, _, deferred = compile_composition_prompt(
        raw, "side_by_side", "right", count_tokens=lambda text: [len(text.split())]
    )
    assert "A stack of moving boxes in an empty room" in prompt
    assert len(prompt.split()) <= 77


def test_quality_policy_prompt_also_carries_full_direction() -> None:
    request = OriginalRequest.from_keywords("signals-prompt", ["home", "migration"])
    prompt, negative = _visual_prompt(raw_a1(), request)
    assert "Setting: Bare apartment at dusk" in prompt
    assert "Mood: reflective and calm" in prompt
    assert "clutter" in negative
