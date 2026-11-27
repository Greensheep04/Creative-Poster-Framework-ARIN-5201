"""A2-side extraction of every A1 field that can inform layout decisions.

The creative director publishes a rich document (``poster.creative-brief@2``).
The shared brief keeps the approved copy, the visual direction, the layout
intent, the palette and the executive summary, and it usually embeds the raw A1
document in ``reference_notes[0].original_a1``.  This module reads all of it and
turns it into one normalized signal set, so the layout planner can use the whole
brief instead of only ``copy`` and ``main_subject``.

Nothing here observes pixels: these are A1 intentions, and every decision keeps
the "planned, not verified" distinction used elsewhere in A2.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from collections.abc import Mapping, Sequence
from typing import Any

_HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
_CJK = re.compile(r"[\u4e00-\u9fff]")


def _text(value: object) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _mapping(value: object) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _strings(value: object) -> tuple[str, ...]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return ()
    return tuple(item.strip() for item in value if isinstance(item, str) and item.strip())


def _notes_original_a1(brief: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The untouched A1 v2 document embedded in ``reference_notes``."""

    notes = brief.get("reference_notes")
    if isinstance(notes, Sequence) and not isinstance(notes, (str, bytes)):
        for note in notes:
            raw = _mapping(note).get("original_a1")
            if isinstance(raw, Mapping):
                return raw
    return None


def _is_raw_a1(brief: Mapping[str, Any]) -> bool:
    return (
        isinstance(brief.get("visual_direction"), Mapping)
        and isinstance(brief.get("concept"), Mapping)
        and isinstance(brief.get("copy"), Mapping)
    )


def _original_a1(brief: Mapping[str, Any]) -> Mapping[str, Any] | None:
    noted = _notes_original_a1(brief)
    if noted is not None:
        return noted
    return brief if _is_raw_a1(brief) else None


def _hexes(value: object) -> list[str]:
    found: list[str] = []
    if isinstance(value, str):
        found.extend(_HEX.findall(value))
    elif isinstance(value, Mapping):
        for item in value.values():
            found.extend(_hexes(item))
    elif isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        for item in value:
            found.extend(_hexes(item))
    return found


def _palette_sources(brief: Mapping[str, Any], raw: Mapping[str, Any] | None) -> list[object]:
    sources: list[object] = []
    for node in (brief.get("palette"), _mapping(brief.get("intent")).get("palette")):
        if node is not None:
            sources.append(node)
    if raw is not None:
        sources.append(raw.get("palette"))
    return sources


def _palette_strings(node: object) -> list[str]:
    if isinstance(node, str):
        return [node]
    if isinstance(node, Mapping):
        colors = node.get("colors")
        if isinstance(colors, Sequence) and not isinstance(colors, (str, bytes)):
            return [item for item in colors if isinstance(item, str)]
    if isinstance(node, Sequence) and not isinstance(node, (str, bytes)):
        return [item for item in node if isinstance(item, str)]
    return []


#: A1 is allowed to name colors ("forest green", "cream"); these are the bases
#: A2 can map deterministically without inventing a brand palette.
_NAMED_BASE = {
    "black": (0, 0, 0),
    "white": (255, 255, 255),
    "gray": (128, 128, 128),
    "grey": (128, 128, 128),
    "silver": (192, 192, 192),
    "cream": (242, 232, 213),
    "ivory": (246, 240, 225),
    "paper": (244, 239, 227),
    "sand": (217, 199, 167),
    "beige": (232, 220, 200),
    "brown": (107, 74, 47),
    "red": (179, 38, 30),
    "maroon": (90, 31, 43),
    "coral": (196, 98, 75),
    "orange": (217, 119, 6),
    "yellow": (224, 180, 0),
    "gold": (201, 162, 39),
    "olive": (107, 107, 58),
    "green": (46, 107, 79),
    "forest": (34, 84, 58),
    "teal": (31, 111, 107),
    "turquoise": (63, 167, 160),
    "mint": (191, 216, 200),
    "sky": (137, 183, 214),
    "blue": (31, 92, 139),
    "ocean": (31, 92, 122),
    "navy": (18, 50, 79),
    "purple": (91, 75, 138),
    "violet": (109, 91, 168),
    "lavender": (185, 174, 203),
    "pink": (201, 123, 148),
    "rose": (198, 120, 128),
    "ink": (17, 20, 24),
    "charcoal": (45, 45, 45),
    "slate": (100, 116, 139),
}
_DARKEN_WORDS = {"deep", "dark", "midnight", "charcoal", "shadow", "slate", "navy"}
_LIGHTEN_WORDS = {
    "light", "pale", "soft", "faded", "pastel", "glowing", "bright", "washed",
    "ice", "icy", "frost", "frosty", "glacial",
}
_MUTED_WORDS = {"muted", "dusty", "greyish", "grayish"}
_WARM_WORDS = {"warm", "hot", "sunlit", "sunny", "heated"}


def _mix(color: tuple[int, int, int], target: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(round(value * (1 - amount) + other * amount) for value, other in zip(color, target))


def named_color_to_hex(value: str) -> str | None:
    """Map a natural-language color name to a deterministic hex value.

    Only the words in :data:`_NAMED_BASE` are recognized; unknown names return
    ``None`` so the caller keeps the default palette instead of inventing one.
    """

    tokens = [token for token in re.split(r"[^a-z]+", value.lower()) if token]
    bases = [(index, token) for index, token in enumerate(tokens) if token in _NAMED_BASE]
    if not bases:
        return None
    base_index, base = bases[-1]
    color = _NAMED_BASE[base]
    modifiers = tokens[:base_index] + tokens[base_index + 1 :]
    if any(word in _DARKEN_WORDS for word in modifiers):
        color = _mix(color, (0, 0, 0), 0.25)
    if any(word in _LIGHTEN_WORDS for word in modifiers):
        color = _mix(color, (255, 255, 255), 0.25)
    if any(word in _MUTED_WORDS for word in modifiers):
        color = _mix(color, (128, 128, 128), 0.20)
    if any(word in _WARM_WORDS for word in modifiers):
        color = _mix(color, (217, 119, 6), 0.20)
    return "#%02X%02X%02X" % color


def palette_colors(brief: Mapping[str, Any]) -> tuple[str, ...]:
    """Colors from the brief palette, intent palette or raw A1 palette.

    Explicit ``#RRGGBB`` values win; when A1 only names colors, the names are
    mapped through :func:`named_color_to_hex`.
    """

    raw = _original_a1(brief)
    colors: list[str] = []
    names: list[str] = []
    for node in _palette_sources(brief, raw):
        for text in _palette_strings(node):
            hexes = _hexes(text)
            if hexes:
                for color in hexes:
                    normalized = color.upper()
                    if normalized not in colors:
                        colors.append(normalized)
            else:
                names.append(text)
    if not colors:
        for name in names:
            mapped = named_color_to_hex(name)
            if mapped is not None and mapped not in colors:
                colors.append(mapped)
    return tuple(colors)


@dataclass(frozen=True)
class CreativeSignals:
    """Every A1 field A2 can read, normalized and with its source recorded."""

    source: str
    title: str
    subtitle: str | None
    cta: str | None
    keywords: tuple[str, ...]
    interpretation: str | None = None
    audience: str | None = None
    objective: str | None = None
    concept_title: str | None = None
    central_idea: str | None = None
    connection_to_keywords: str | None = None
    core_message: str | None = None
    main_subject: str | None = None
    setting: str | None = None
    visual_relationship: str | None = None
    supporting_elements: tuple[str, ...] = ()
    style: str | None = None
    mood: str | None = None
    focal_point: str | None = None
    composition: str | None = None
    reading_order: str | None = None
    typography: str | None = None
    palette_colors: tuple[str, ...] = ()
    palette_rationale: str | None = None
    avoid: tuple[str, ...] = ()
    raw: Mapping[str, Any] | None = field(default=None, repr=False)

    def decision_record(self) -> dict[str, object]:
        """Deterministic audit record of the A1 fields this plan considered."""

        return {
            "source": self.source,
            "copy": {"title": self.title, "subtitle": self.subtitle, "cta": self.cta},
            "keywords": list(self.keywords),
            "interpretation": self.interpretation,
            "audience": self.audience,
            "objective": self.objective,
            "concept_title": self.concept_title,
            "central_idea": self.central_idea,
            "connection_to_keywords": self.connection_to_keywords,
            "core_message": self.core_message,
            "main_subject": self.main_subject,
            "setting": self.setting,
            "visual_relationship": self.visual_relationship,
            "supporting_elements": list(self.supporting_elements),
            "style": self.style,
            "mood": self.mood,
            "focal_point": self.focal_point,
            "composition": self.composition,
            "reading_order": self.reading_order,
            "typography": self.typography,
            "palette_colors": list(self.palette_colors),
            "palette_rationale": self.palette_rationale,
            "avoid": list(self.avoid),
            "pixel_observation": "none",
        }


def extract_signals(
    brief: Mapping[str, Any],
    *,
    request: Any | None = None,
) -> CreativeSignals:
    """Accept a raw A1 document, an adapted brief or the integrated A2 view."""

    if not isinstance(brief, Mapping):
        raise TypeError("creative signals require a JSON object")
    noted = _notes_original_a1(brief)
    raw = noted if noted is not None else (brief if _is_raw_a1(brief) else None)

    copy = _mapping(brief.get("copy"))
    raw_copy = _mapping(raw.get("copy")) if raw else {}
    title = (
        _text(copy.get("title"))
        or _text(copy.get("headline"))
        or _text(raw_copy.get("headline"))
        or _text(brief.get("headline"))
        or _text(brief.get("title"))
    )
    subtitle = (
        _text(copy.get("subtitle"))
        or _text(raw_copy.get("subtitle"))
        or _text(brief.get("subtitle"))
    )
    cta = (
        _text(copy.get("cta"))
        or _text(copy.get("call_to_action"))
        or _text(raw_copy.get("call_to_action"))
    )

    intent = _mapping(brief.get("intent"))
    raw_intent = _mapping(raw) if raw else {}
    direction = _mapping(raw.get("visual_direction")) if raw else _mapping(
        brief.get("visual_requirements")
    )
    if not direction:
        direction = _mapping(brief.get("visual_direction"))
    layout = _mapping(raw.get("layout")) if raw else _mapping(
        brief.get("layout_intent")
    )
    if not layout:
        layout = _mapping(brief.get("layout"))
    palette = _mapping(raw.get("palette")) if raw else _mapping(
        intent.get("palette") or brief.get("palette")
    )
    concept = _mapping(raw.get("concept")) if raw else {}

    avoid: list[str] = []
    for source in (
        raw.get("avoid") if raw else None,
        direction.get("avoid"),
        _mapping(brief.get("visual_requirements")).get("avoid"),
    ):
        for item in _strings(source):
            if item not in avoid:
                avoid.append(item)

    raw_keywords = _strings(raw.get("keywords")) if raw else ()
    brief_keywords = _strings(brief.get("keywords") or brief.get("keyword_texts"))
    request_keywords = (
        tuple(item.text for item in getattr(request, "keywords", ()) or ())
        if request is not None
        else ()
    )

    if noted is not None:
        source = "brief+original_a1"
    elif raw is not None:
        source = "a1.raw"
    else:
        source = "brief.adapted"

    return CreativeSignals(
        source=source,
        title=title or "",
        subtitle=subtitle,
        cta=cta,
        keywords=raw_keywords or brief_keywords or request_keywords,
        interpretation=_text(intent.get("interpretation"))
        or _text(raw_intent.get("interpretation")),
        audience=_text(intent.get("audience")) or _text(raw_intent.get("audience")),
        objective=_text(intent.get("objective")) or _text(raw_intent.get("objective")),
        concept_title=_text(concept.get("title")),
        central_idea=_text(intent.get("concept"))
        or _text(concept.get("central_idea")),
        connection_to_keywords=_text(concept.get("connection_to_keywords"))
        or _text(intent.get("connection_to_keywords")),
        core_message=_text(intent.get("core_message"))
        or _text(raw_intent.get("core_message")),
        main_subject=_text(direction.get("main_subject")),
        setting=_text(direction.get("setting")),
        visual_relationship=_text(direction.get("visual_relationship")),
        supporting_elements=_strings(direction.get("supporting_elements")),
        style=_text(direction.get("style")) or _text(intent.get("visual_style")),
        mood=_text(direction.get("mood")),
        focal_point=_text(layout.get("focal_point")),
        composition=_text(layout.get("composition")),
        reading_order=_text(layout.get("reading_order")),
        typography=_text(layout.get("typography")),
        palette_colors=palette_colors(brief),
        palette_rationale=_text(palette.get("rationale")),
        avoid=tuple(avoid),
        raw=raw,
    )


def visual_subject(signals: CreativeSignals) -> str:
    """Most concrete subject A1 supplied, falling back to its stated idea."""

    return (
        signals.main_subject
        or signals.central_idea
        or signals.core_message
        or signals.interpretation
        or "、".join(signals.keywords)
    )


def is_cjk(text: str) -> bool:
    return bool(_CJK.search(text))


def _prompt_fragments(signals: CreativeSignals) -> list[tuple[str, str]]:
    """Ordered (kind, fragment) pairs; lower-priority kinds are dropped first."""

    subject = visual_subject(signals)
    if is_cjk(subject):
        fragments = [
            ("subject", subject.rstrip("。.") + "。"),
            ("relationship", f"视觉关系：{signals.visual_relationship}。")
            if signals.visual_relationship
            else None,
            ("setting", f"场景：{signals.setting}。") if signals.setting else None,
            (
                "supporting",
                f"辅助元素：{'、'.join(signals.supporting_elements)}。",
            )
            if signals.supporting_elements
            else None,
            ("style", f"风格：{signals.style}。") if signals.style else None,
            ("mood", f"氛围：{signals.mood}。") if signals.mood else None,
            ("", "为标题留出干净留白，不要生成任何文字、logo 或水印。"),
        ]
    else:
        fragments = [
            ("subject", subject.rstrip(".") + "."),
            ("relationship", f"Visual relationship: {signals.visual_relationship}.")
            if signals.visual_relationship
            else None,
            ("setting", f"Setting: {signals.setting}.") if signals.setting else None,
            (
                "supporting",
                "Supporting elements: " + ", ".join(signals.supporting_elements) + ".",
            )
            if signals.supporting_elements
            else None,
            ("style", f"Style: {signals.style.rstrip('.')}.") if signals.style else None,
            ("mood", f"Mood: {signals.mood.rstrip('.')}.") if signals.mood else None,
            ("", "Leave clean space for typography; no text, logos or watermark."),
        ]
    return [item for item in fragments if item is not None]


def build_prompt(
    signals: CreativeSignals,
    *,
    max_chars: int = 900,
) -> str:
    """Full A1 visual brief as one generation prompt, with a deterministic cap.

    The subject and the no-text instruction always survive; supporting elements,
    mood, setting, relationship and style are dropped in that order when the
    prompt would grow past ``max_chars``.
    """

    fragments = _prompt_fragments(signals)
    drop_order = ("supporting", "mood", "setting", "relationship", "style")

    def render(items: list[tuple[str, str]]) -> str:
        joiner = "" if is_cjk(signals.title or "a") else " "
        return joiner.join(text for _kind, text in items)

    kept = list(fragments)
    for kind in drop_order:
        if len(render(kept)) <= max_chars:
            break
        kept = [item for item in kept if item[0] != kind]
    return render(kept)


def focus_point_norm(signals: CreativeSignals) -> tuple[float, float] | None:
    """Hero crop intention from ``layout.focal_point``; never a detection.

    Returns ``None`` when A1 gives no focal point, so the template's own
    intention stays in force instead of being replaced by an invented centre.
    """

    text = (signals.focal_point or "").lower()
    if not text:
        return None
    x = 0.5
    y = 0.5
    if re.search(r"\bleft\b|左", text) and not re.search(r"left.and.right|左右", text):
        x = 0.35
    elif re.search(r"\bright\b|右", text) and not re.search(r"left.and.right|左右", text):
        x = 0.65
    if re.search(r"\btop\b|\bupper\b|上方|顶部|上部", text):
        y = 0.35
    elif re.search(r"\bbottom\b|\blower\b|下方|底部|下部", text):
        y = 0.65
    return (x, y)


def template_hints(signals: CreativeSignals) -> dict[str, float]:
    """A1 layout wording mapped to a template preference, deterministic."""

    text = " ".join(
        value
        for value in (
            signals.composition,
            signals.reading_order,
            signals.typography,
            signals.visual_relationship,
            signals.mood,
            signals.focal_point,
        )
        if value
    ).lower()
    scores = {"framed_hero_v1": 0.0, "split_stack_v1": 0.0, "full_bleed_v1": 0.0}
    if re.search(
        r"headline (?:at|on) (?:the )?top|headline above|above the (?:image|subject|tree)|"
        r"标题.{0,8}(?:顶部|上方|上部)|文字.{0,6}上方",
        text,
    ):
        scores["framed_hero_v1"] += 6
    if re.search(r"horizontal|left to right|left-to-right|左右|横向|并置", text):
        scores["split_stack_v1"] += 6
    if re.search(
        r"image[-_ ]first|图在上|先看|底部标题|beneath the image|below the image|"
        r"start at (?:the )?bottom|ascending|由下向上|上升",
        text,
    ):
        scores["split_stack_v1"] += 4
    if re.search(r"vertical|timeline|纵向|竖向|时间线", text):
        scores["split_stack_v1"] += 3
    if re.search(r"overlay|叠印|叠字|叠加文字", text) and re.search(
        r"negative space|留白", text
    ):
        scores["full_bleed_v1"] += 8
    if re.search(r"calm|serene|minimal|quiet|宁静|极简|留白", text):
        scores["framed_hero_v1"] += 2
    if re.search(r"dramatic|bold|energetic|强烈|戏剧|动感", text):
        scores["split_stack_v1"] += 1
    return scores


def preferred_template(signals: CreativeSignals, default: str) -> str:
    """Keep the default template unless A1 wording gives a positive signal."""

    scores = template_hints(signals)
    best = max(scores, key=lambda key: scores[key])
    if scores[best] <= 0 or best == default:
        return default
    return best


def alignment(signals: CreativeSignals) -> str | None:
    text = " ".join(
        value
        for value in (signals.typography, signals.reading_order, signals.composition)
        if value
    ).lower()
    if re.search(r"align(?:ed)? to (?:the )?left|left[- ]aligned|左对齐", text):
        return "left"
    if re.search(r"align(?:ed)? to (?:the )?right|right[- ]aligned|右对齐", text):
        return "right"
    if re.search(r"align(?:ed)? (?:to (?:the )?)?cent(?:er|re)|居中|中心对齐", text):
        return "center"
    return None


_WEIGHT_WORDS = (
    ("extrabold|ultrabold|heavy|black", 800),
    ("semibold|demibold|600", 600),
    ("bold|700|粗体|加粗", 700),
    ("medium|500|中等", 500),
    ("light|thin|300|细体", 300),
)


def typography_weights(
    signals: CreativeSignals,
    *,
    title_default: int = 700,
    body_default: int = 400,
) -> tuple[int, int]:
    text = (signals.typography or "").lower()
    weight = None
    for pattern, value in _WEIGHT_WORDS:
        if re.search(pattern, text):
            weight = value
            break
    if weight is None:
        return title_default, body_default
    body = 400 if weight >= 700 else weight
    return weight, body
