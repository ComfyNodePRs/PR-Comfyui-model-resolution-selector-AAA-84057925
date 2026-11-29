"""Regenerate docs/resolution-table.txt and print a few stats.

    python tools/dump_table.py

Pure Python, no ComfyUI import needed (the plugin package is loaded through
importlib so the dash in the folder name does not matter).
"""

from __future__ import annotations

import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("mrs_plugin", os.path.join(ROOT, "__init__.py"), submodule_search_locations=[ROOT])
package = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = package
spec.loader.exec_module(package)
resolutions = sys.modules["mrs_plugin.resolutions"]

lines = []
total = 0
for ratio in resolutions.RATIO_LABELS:
    entries = resolutions.TABLE[ratio]
    total += len(entries)
    lines.append("{}   ({} 条)".format(ratio, len(entries)))
    for entry in entries:
        lines.append("    {:>5}x{:<5}  {:>6.2f}MP  {}".format(entry.width, entry.height, entry.megapixels, " | ".join(entry.tags)))
    lines.append("")

path = os.path.join(ROOT, "docs", "resolution-table.txt")
with open(path, "w", encoding="utf-8", newline="\n") as handle:
    handle.write("\n".join(lines))

print("ratios={} entries={} labels={}".format(len(resolutions.RATIO_LABELS), total, len(resolutions.ALL_LABELS)))
for model in resolutions.MODEL_FILTERS:
    counts = [len(resolutions.candidates(ratio, model)) for ratio in resolutions.RATIO_LABELS]
    print("  {:<20} min={:<3} max={:<3} total={}".format(model, min(counts), max(counts), sum(counts)))
print()
print("2:3 (Portrait Photo) / Qwen-Image 2.1:")
for entry in resolutions.candidates("2:3 (Portrait Photo)", "Qwen-Image 2.1"):
    print("  {:>5}x{:<5} {:>6.2f}MP  {}".format(entry.width, entry.height, entry.megapixels, " | ".join(entry.tags)))
print()
print("2:3 (Portrait Photo) / 全部:")
for entry in resolutions.candidates("2:3 (Portrait Photo)"):
    print("  {:>5}x{:<5} {:>6.2f}MP  {}".format(entry.width, entry.height, entry.megapixels, " | ".join(entry.tags)))
