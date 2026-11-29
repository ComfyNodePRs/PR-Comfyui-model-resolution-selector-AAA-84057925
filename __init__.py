"""ComfyUI Model Resolution Selector.

Two layer resolution picker: aspect ratio first, then every official
resolution bucket published for that ratio by the supported model families.

The node only outputs plain INT width / height, so it can drive
EmptyLatentImage, EmptySD3LatentImage, or any other size input.
"""

from .nodes import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

WEB_DIRECTORY = "./web"

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
