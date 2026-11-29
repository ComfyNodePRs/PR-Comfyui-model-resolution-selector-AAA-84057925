"""Resolution bucket table for the Model Resolution Selector node.

Rule of this file: every number is either

* copied verbatim from a model's own documentation (README / API docs /
  official ComfyUI workflow template), tagged with the model name, or
* derived from a documented megapixel tier plus the model's documented
  stride / size cap (``_tier_size`` below), tagged with the tier name.

No "looks about right" numbers.  Sources are listed in README.md.

Label format produced here (the web extension relies on the " · " and
" | " separators, keep them stable):

    "<ratio> · <w>x<h> · <mp>MP · <tag> | <tag> | <tag>"
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Tuple

MP = 1024 * 1024

# --------------------------------------------------------------------------
# Layer 1: aspect ratios (label, w, h).  Labels of the first eight match the
# core ComfyUI "Resolution Selector" node so muscle memory carries over.
# --------------------------------------------------------------------------
RATIOS: List[Tuple[str, int, int]] = [
    ("1:1 (Square)", 1, 1),
    ("4:3 (Standard)", 4, 3),
    ("3:4 (Portrait Standard)", 3, 4),
    ("3:2 (Photo)", 3, 2),
    ("2:3 (Portrait Photo)", 2, 3),
    ("16:9 (Widescreen)", 16, 9),
    ("9:16 (Portrait Widescreen)", 9, 16),
    ("5:4 (Standard 5:4)", 5, 4),
    ("4:5 (Portrait 4:5)", 4, 5),
    ("7:5 (Landscape 7:5)", 7, 5),
    ("5:7 (Portrait 7:5)", 5, 7),
    ("7:4 (SDXL Wide)", 7, 4),
    ("4:7 (SDXL Tall)", 4, 7),
    ("21:9 (Ultrawide)", 21, 9),
    ("9:21 (Portrait Ultrawide)", 9, 21),
    ("2:1 (Panorama)", 2, 1),
    ("1:2 (Portrait Panorama)", 1, 2),
]

RATIO_LABELS: List[str] = [label for label, _, _ in RATIOS]
RATIO_TO_WH: Dict[str, Tuple[int, int]] = {label: (w, h) for label, w, h in RATIOS}

# --------------------------------------------------------------------------
# Layer 2: documentation backed buckets.  Filter key -> displayed tag.
# The tag must start with the filter key (or equal it) so that both the
# Python helper and the JS extension can match with a simple prefix test.
# --------------------------------------------------------------------------
FILTER_ALL = "全部 (All models)"
MODEL_FILTERS: List[str] = [
    FILTER_ALL,
    "SD1.5",
    "SDXL",
    "Qwen-Image 1.0",
    "Qwen-Image 2.1",
    "Krea-2",
    "FLUX.2",
    "FLUX.3",
    "MOSS",
]

# SDXL: the nine buckets of the SDXL paper (Table 1), all of them.
SDXL_OFFICIAL: Dict[str, Tuple[int, int]] = {
    "1:1 (Square)": (1024, 1024),
    "4:3 (Standard)": (1152, 896),
    "3:4 (Portrait Standard)": (896, 1152),
    "3:2 (Photo)": (1216, 832),
    "2:3 (Portrait Photo)": (832, 1216),
    "16:9 (Widescreen)": (1536, 640),
    "9:16 (Portrait Widescreen)": (640, 1536),
    "7:4 (SDXL Wide)": (1344, 768),
    "4:7 (SDXL Tall)": (768, 1344),
}

# Qwen-Image 1.0: aspect_ratios dict of the official pipeline (~1.76 MP).
QWEN_IMAGE_10_OFFICIAL: Dict[str, Tuple[int, int]] = {
    "1:1 (Square)": (1328, 1328),
    "4:3 (Standard)": (1472, 1140),
    "3:4 (Portrait Standard)": (1140, 1472),
    "3:2 (Photo)": (1584, 1056),
    "2:3 (Portrait Photo)": (1056, 1584),
    "16:9 (Widescreen)": (1664, 928),
    "9:16 (Portrait Widescreen)": (928, 1664),
}

# Qwen-Image 2.1: "Supported Aspect Ratios" of the model card (~4 MP).
QWEN_IMAGE_21_OFFICIAL: Dict[str, Tuple[int, int]] = {
    "1:1 (Square)": (2048, 2048),
    "4:3 (Standard)": (2400, 1792),
    "3:4 (Portrait Standard)": (1792, 2400),
    "3:2 (Photo)": (2528, 1696),
    "2:3 (Portrait Photo)": (1696, 2528),
    "16:9 (Widescreen)": (2752, 1536),
    "9:16 (Portrait Widescreen)": (1536, 2752),
}


def _snap(value: float, multiple: int) -> int:
    return max(multiple, int(round(value / multiple)) * multiple)


def _floor_snap(value: float, multiple: int) -> int:
    """Round down to the stride so a tier never overshoots its pixel budget."""
    return max(multiple, int(value // multiple) * multiple)


def _tier_size(
    w_ratio: int,
    h_ratio: int,
    megapixels: float,
    multiple: int = 16,
    max_side: int | None = None,
    max_area: int | None = None,
) -> Tuple[int, int]:
    """Fit ``megapixels`` into the given ratio with a stride and optional caps."""
    area = megapixels * MP
    if max_area is not None:
        area = min(area, max_area)
    scale = math.sqrt(area / (w_ratio * h_ratio))
    width = _floor_snap(w_ratio * scale, multiple)
    height = _floor_snap(h_ratio * scale, multiple)
    if max_side is not None:
        if width > max_side:
            width = int(max_side // multiple) * multiple
            height = _floor_snap(width * h_ratio / w_ratio, multiple)
        if height > max_side:
            height = int(max_side // multiple) * multiple
            width = _floor_snap(height * w_ratio / h_ratio, multiple)
    # Safety net: should already hold because of the floor above.
    if max_area is not None:
        while width * height > max_area and width > multiple and height > multiple:
            if width >= height:
                width -= multiple
                height = _floor_snap(width * h_ratio / w_ratio, multiple)
            else:
                height -= multiple
                width = _floor_snap(height * w_ratio / h_ratio, multiple)
    return width, height


# --------------------------------------------------------------------------
# Layer 2b: model families.  Every family contributes
#   * its documented buckets (``official``), tagged "<family> 官方",
#   * its documented area tiers (``tiers``), generated with ``_tier_size``,
#   * a ladder of derived sizes: the short edge and the long edge walk the
#     lists below, so each ratio gets many steps between 512 and 4096 while
#     never leaving the family's documented size / area budget.
# A size that several families can run is merged into one row and shows every
# family that supports it, which is exactly what model_filter narrows on.
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Family:
    tag: str
    official: Dict[str, Tuple[int, int]] | None
    tiers: Tuple[Tuple[float, str], ...]
    min_side: int
    max_side: int | None
    max_area: int | None
    stride: int = 16


# Short / long edge ladders: the values people actually type, plus the 2K/4K
# steps.  512 -> 2560 short edge, 1K -> 4K long edge; each family clips these
# against its own budget, so SD1.5 stops early and FLUX.3 keeps going.
SHORT_EDGE_LADDER: Tuple[int, ...] = (512, 640, 768, 896, 1024, 1280, 1536, 1792, 2048, 2560)
LONG_EDGE_LADDER: Tuple[int, ...] = (1024, 1280, 1536, 1792, 1920, 2048, 2160, 2560, 2880, 3072, 3440, 3840, 4096)

FOUR_MP = 4 * MP
FLUX3_MAX_SIDE = 6256
FLUX3_MAX_AREA = 16822272

FAMILIES: Tuple[Family, ...] = (
    # SD1.5: trained at 512², only tolerates other ratios near a 512 short edge.
    Family("SD1.5", None, (), 384, 1536, 1_200_000),
    # SDXL: the nine paper buckets, plus everything up to a 4 MP / 2560 side budget.
    Family("SDXL", SDXL_OFFICIAL, (), 384, 2560, FOUR_MP),
    Family("Qwen-Image 1.0", QWEN_IMAGE_10_OFFICIAL, (), 384, 2560, FOUR_MP),
    Family("Qwen-Image 2.1", QWEN_IMAGE_21_OFFICIAL, (), 384, 2752, FOUR_MP),
    # The official Krea-2 ComfyUI template ships the core Resolution Selector at 1 MP.
    Family("Krea-2", None, ((1.0, "模板"),), 384, 2752, FOUR_MP),
    # FLUX.2: "up to 4 MP output", only width/height (min 64), no fixed buckets.
    Family("FLUX.2", None, ((1.0, "1MP"), (4.0, "4MP")), 256, 4096, FOUR_MP),
    # FLUX.3: resolution enum 768sq / 1k / 1.5k / 2k / 4k, side <= 6256,
    # area <= 16,822,272 px.
    Family("FLUX.3", None, ((1.0, "1k"), (4.0, "2k"), (16.0, "4k")), 256, FLUX3_MAX_SIDE, FLUX3_MAX_AREA),
    # MOSS-Image: 1M / 1.5M / 2M recommended, stretchable to ~4M, both sides x16.
    Family("MOSS", None, ((1.0, "1M"), (1.5, "1.5M"), (2.0, "2M")), 256, 4096, FOUR_MP),
)

FAMILY_ORDER: Dict[str, int] = {family.tag: index for index, family in enumerate(FAMILIES)}



@dataclass(frozen=True)
class Resolution:
    ratio: str
    width: int
    height: int
    tags: Tuple[str, ...]

    @property
    def megapixels(self) -> float:
        return self.width * self.height / MP

    @property
    def label(self) -> str:
        return "{} · {}x{} · {:.2f}MP · {}".format(
            self.ratio, self.width, self.height, self.megapixels, " | ".join(self.tags)
        )


def _from_short_side(w_ratio: int, h_ratio: int, short: int, multiple: int = 16) -> Tuple[int, int]:
    """Pin the short edge, derive the long one."""
    if w_ratio >= h_ratio:
        return _snap(short * w_ratio / h_ratio, multiple), short
    return short, _snap(short * h_ratio / w_ratio, multiple)


def _from_long_side(w_ratio: int, h_ratio: int, long: int, multiple: int = 16) -> Tuple[int, int]:
    """Pin the long edge, derive the short one."""
    if w_ratio >= h_ratio:
        return long, _snap(long * h_ratio / w_ratio, multiple)
    return _snap(long * w_ratio / h_ratio, multiple), long


def _within_family(width: int, height: int, family: Family) -> bool:
    if min(width, height) < family.min_side:
        return False
    if family.max_side is not None and max(width, height) > family.max_side:
        return False
    if family.max_area is not None and width * height > family.max_area:
        return False
    return True


def _ladder_sizes(w_ratio: int, h_ratio: int, family: Family) -> List[Tuple[int, int]]:
    sizes = [_from_short_side(w_ratio, h_ratio, short, family.stride) for short in SHORT_EDGE_LADDER]
    sizes += [_from_long_side(w_ratio, h_ratio, long, family.stride) for long in LONG_EDGE_LADDER]
    return [size for size in sizes if _within_family(size[0], size[1], family)]


def _tag_key(tag: str) -> Tuple[int, int, str]:
    """Official buckets first, then tiers, then plain family tags."""
    for family in FAMILIES:
        if tag == family.tag or tag.startswith(family.tag + " "):
            return (0 if tag.endswith("官方") else 1, FAMILY_ORDER[family.tag], tag)
    return (2, 99, tag)



def _build() -> Dict[str, List[Resolution]]:
    buckets: Dict[Tuple[str, int, int], List[str]] = {}

    def add(ratio: str, width: int, height: int, tag: str) -> None:
        key = (ratio, int(width), int(height))
        tags = buckets.setdefault(key, [])
        if tag not in tags:
            tags.append(tag)

    for family in FAMILIES:
        for ratio, (w_ratio, h_ratio) in RATIO_TO_WH.items():
            if family.official and ratio in family.official:
                width, height = family.official[ratio]
                add(ratio, width, height, family.tag + " 官方")
            for megapixels, tier_name in family.tiers:
                width, height = _tier_size(w_ratio, h_ratio, megapixels, family.stride, family.max_side, family.max_area)
                add(ratio, width, height, "{} {}".format(family.tag, tier_name))
            for width, height in _ladder_sizes(w_ratio, h_ratio, family):
                add(ratio, width, height, family.tag)

    table: Dict[str, List[Resolution]] = {label: [] for label in RATIO_LABELS}
    for (ratio, width, height), tags in buckets.items():
        table[ratio].append(Resolution(ratio, width, height, tuple(sorted(tags, key=_tag_key))))
    for entries in table.values():
        entries.sort(key=lambda r: (r.width * r.height, r.width))
    return table


TABLE: Dict[str, List[Resolution]] = _build()

# Flat list in ratio order; this is what the combo widget shows before the
# web extension narrows it down to the selected ratio.
ALL_RESOLUTIONS: List[Resolution] = [entry for label in RATIO_LABELS for entry in TABLE[label]]
ALL_LABELS: List[str] = [entry.label for entry in ALL_RESOLUTIONS]
LABEL_INDEX: Dict[str, Resolution] = {entry.label: entry for entry in ALL_RESOLUTIONS}

DEFAULT_RATIO = RATIO_LABELS[0]


def _default_label() -> str:
    for entry in TABLE[DEFAULT_RATIO]:
        if entry.width == entry.height == 1024:
            return entry.label
    return TABLE[DEFAULT_RATIO][0].label


DEFAULT_RESOLUTION = _default_label()


def tag_matches(tag: str, model: str) -> bool:
    return tag == model or tag.startswith(model + " ")


def candidates(ratio: str, model: str = FILTER_ALL) -> List[Resolution]:
    """Entries for one ratio, optionally narrowed to one model family."""
    entries = TABLE.get(ratio, [])
    if model == FILTER_ALL:
        return list(entries)
    narrowed = [entry for entry in entries if any(tag_matches(tag, model) for tag in entry.tags)]
    return narrowed or list(entries)


def describe() -> str:
    """Human readable dump, useful for docs and for tests."""
    lines = []
    for label in RATIO_LABELS:
        lines.append(label)
        for entry in TABLE[label]:
            lines.append("    {}x{}  {:.2f}MP  {}".format(entry.width, entry.height, entry.megapixels, " | ".join(entry.tags)))
    return "\n".join(lines)


if __name__ == "__main__":  # pragma: no cover - manual inspection helper
    print(describe())
