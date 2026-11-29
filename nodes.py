"""Node definition: Model Resolution Selector (ratio -> official bucket)."""

from __future__ import annotations

import re
from typing import Tuple

from .resolutions import (
    ALL_LABELS,
    DEFAULT_RATIO,
    DEFAULT_RESOLUTION,
    FILTER_ALL,
    MODEL_FILTERS,
    RATIO_LABELS,
    TABLE,
    Resolution,
    candidates,
    LABEL_INDEX,
)

_SIZE_RE = re.compile(r"(\d+)\s*[x×*]\s*(\d+)")


def _fallback(ratio: str) -> Tuple[int, int]:
    entries = TABLE.get(ratio) or [Resolution(DEFAULT_RATIO, 1024, 1024, ("fallback",))]
    entry = entries[0]
    return entry.width, entry.height


def resolve(resolution: str, ratio: str) -> Tuple[int, int]:
    """Turn a resolution label into (width, height).

    The label always carries "WxH", so a stale label from an older workflow
    still yields the pixels the user picked, even if the table changed.
    """
    entry = LABEL_INDEX.get(resolution)
    if entry is not None:
        return entry.width, entry.height
    match = _SIZE_RE.search(str(resolution))
    if match:
        width, height = int(match.group(1)), int(match.group(2))
        if width > 0 and height > 0:
            return width, height
    return _fallback(ratio)


class ModelResolutionSelector:
    """Pick a ratio, then a resolution bucket that a model officially recommends."""

    DESCRIPTION = (
        "第一层选图片比例，第二层选分辨率；分辨率旁标注该尺寸是哪个模型官方推荐的档位。"
        "输出可直接接 Empty Latent Image 的 width / height。"
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "ratio": (
                    list(RATIO_LABELS),
                    {
                        "default": DEFAULT_RATIO,
                        "tooltip": "第一层：图片比例。切换后第二层只显示该比例下的分辨率。",
                    },
                ),
                "model_filter": (
                    list(MODEL_FILTERS),
                    {
                        "default": FILTER_ALL,
                        "tooltip": "第二层：只看某个模型家族的官方档位；选「全部」显示所有模型。",
                    },
                ),
                "resolution": (
                    list(ALL_LABELS),
                    {
                        "default": DEFAULT_RESOLUTION,
                        "tooltip": "第三层：该比例下（可再按模型过滤）各模型官方推荐的宽高，右侧标注来源。",
                    },
                ),
                "swap_w_h": (
                    "BOOLEAN",
                    {
                        "default": False,
                        "tooltip": "交换宽高，用于需要在同比例下换个朝向时。",
                    },
                ),
            }
        }

    RETURN_TYPES = ("INT", "INT")
    RETURN_NAMES = ("width", "height")
    FUNCTION = "pick"
    CATEGORY = "utils/resolution"

    def pick(self, ratio: str, resolution: str, model_filter: str, swap_w_h: bool):
        width, height = resolve(resolution, ratio)
        if swap_w_h:
            width, height = height, width
        return (int(width), int(height))

    @classmethod
    def IS_CHANGED(cls, ratio: str, resolution: str, model_filter: str, swap_w_h: bool):
        # Pure function of the widgets; no need to re-run downstream nodes
        # when nothing changed, but a label swap must invalidate the cache.
        return f"{ratio}|{resolution}|{model_filter}|{int(bool(swap_w_h))}"


NODE_CLASS_MAPPINGS = {"ModelResolutionSelector": ModelResolutionSelector}
NODE_DISPLAY_NAME_MAPPINGS = {"ModelResolutionSelector": "分辨率选择器 · Model Resolution Selector"}

__all__ = [
    "ModelResolutionSelector",
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "candidates",
    "resolve",
]
