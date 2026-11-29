"""Load the plugin through ComfyUI's own loader, without starting the server.

This is a smoke test for the real registration path: it registers the node
type and the `WEB_DIRECTORY`, then prints what the server would advertise.

    python tools/load_in_comfyui.py "X:\\ComfyUI"           # or
    set COMFY_ROOT=X:\\ComfyUI && python tools/load_in_comfyui.py

Use the interpreter that comes with ComfyUI (the embedded one for portable
builds), because it must be able to import ComfyUI's own `nodes` module.
"""

import asyncio
import os
import sys

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMFY_ROOT = os.environ.get("COMFY_ROOT") or (sys.argv[1] if len(sys.argv) > 1 else "")

if not COMFY_ROOT or not os.path.isdir(COMFY_ROOT):
    raise SystemExit(
        "give the ComfyUI folder that contains nodes.py, e.g.\n"
        '  python tools/load_in_comfyui.py "X:\\ComfyUI"\n'
        "or set COMFY_ROOT."
    )

os.chdir(COMFY_ROOT)
sys.path.insert(0, COMFY_ROOT)

import nodes  # noqa: E402  (needs the ComfyUI root on sys.path first)

name = "comfyui-resolution-selector"
# nodes.load_custom_node is a coroutine on recent ComfyUI versions.
ok = asyncio.run(nodes.load_custom_node(PLUGIN_DIR, name))
print("load_custom_node ->", ok)

cls = nodes.NODE_CLASS_MAPPINGS.get("ModelResolutionSelector")
print("registered class ->", cls)
print("display name     ->", nodes.NODE_DISPLAY_NAME_MAPPINGS.get("ModelResolutionSelector"))
if cls is None:
    raise SystemExit("node type not registered")

inputs = cls.INPUT_TYPES()["required"]
print("input names      ->", list(inputs))
print("ratio options    ->", len(inputs["ratio"][0]))
print("resolution opts  ->", len(inputs["resolution"][0]))
print("filters          ->", inputs["model_filter"][0][:3])

node = cls()
label = next(v for v in inputs["resolution"][0] if v.startswith("1:1 (Square) · 2048x2048"))
print("sample label     ->", label)
print("pick             ->", node.pick("1:1 (Square)", label, "全部 (All models)", False))
print("pick swapped     ->", node.pick("1:1 (Square)", label, "全部 (All models)", True))
print("RETURN_TYPES     ->", cls.RETURN_TYPES, cls.RETURN_NAMES)

module = next(
    (m for n, m in sys.modules.items() if n.endswith(".nodes") and getattr(m, "__file__", "") == os.path.join(PLUGIN_DIR, "nodes.py")),
    None,
)
print("module           ->", module and module.__name__)
print("WEB_DIRECTORY    ->", getattr(module, "WEB_DIRECTORY", None))
registered = {k: v for k, v in nodes.EXTENSION_WEB_DIRS.items() if "resolution" in k.lower() or "resolution" in v.lower()}
print("EXTENSION_WEB_DIRS ->", registered)
web_dir = os.path.join(PLUGIN_DIR, getattr(module, "WEB_DIRECTORY", "./web"))
print("web files        ->", sorted(os.listdir(web_dir)))
