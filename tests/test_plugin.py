"""Self contained checks for the Model Resolution Selector.

Run with plain Python (no pytest needed):

    python tests/test_plugin.py

The package folder name contains dashes, so it is loaded through
importlib instead of a normal import.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INIT = os.path.join(ROOT, "__init__.py")

FIELDS = " · "
TAGS = " | "
SIZE_RE = re.compile(r"(\d+)\s*[x×*]\s*(\d+)")

FLUX3_MAX_SIDE = 6256
FLUX3_MAX_AREA = 16822272
FLUX2_MAX_AREA = 4 * 1024 * 1024


def load_package():
    spec = importlib.util.spec_from_file_location("mrs_plugin", INIT, submodule_search_locations=[ROOT])
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def js_side_filter(labels, ratio, model):
    """Mirror of candidatesFor() in web/model_resolution_selector.js."""
    in_ratio = [label for label in labels if label.split(FIELDS)[0] == ratio]
    if model == "全部 (All models)":
        return in_ratio
    narrowed = [label for label in in_ratio if any(tag == model or tag.startswith(model + " ") for tag in labels_tags(label))]
    return narrowed or in_ratio


def labels_tags(label):
    body = label.split(FIELDS)[-1]
    return [tag.strip() for tag in body.split(TAGS) if tag.strip()]


def test_table_shape(resolutions):
    assert len(resolutions.RATIO_LABELS) == 17, resolutions.RATIO_LABELS
    assert len(set(resolutions.RATIO_LABELS)) == len(resolutions.RATIO_LABELS)
    total = 0
    for ratio in resolutions.RATIO_LABELS:
        entries = resolutions.TABLE[ratio]
        total += len(entries)
        # every ratio needs a real ladder, not just one official bucket
        assert 10 <= len(entries) <= 40, (ratio, len(entries))
        for entry in entries:
            assert entry.ratio == ratio
            assert entry.width > 0 and entry.height > 0
            assert entry.width % 4 == 0 and entry.height % 4 == 0, entry
            # documented buckets keep the model card's exact numbers
            # (Qwen-Image 1.0 ships e.g. 1472x1140), derived rows are 16 aligned
            if not any(tag.endswith("官方") for tag in entry.tags):
                assert entry.width % 16 == 0 and entry.height % 16 == 0, entry
            assert entry.tags, entry
    assert total == len(resolutions.ALL_LABELS)
    assert total >= 300, total


def test_ratio_fidelity(resolutions):
    """Computed rows must stay within 4% of the requested ratio.

    Documented buckets are copied verbatim from the model cards, so they are
    exempt (Qwen-Image 1.0 ships e.g. 1140x1472 for 3:4, not an exact 3:4)."""
    checked = 0
    for ratio, entries in resolutions.TABLE.items():
        w_r, h_r = resolutions.RATIO_TO_WH[ratio]
        target = w_r / h_r
        for entry in entries:
            if any(tag.endswith("官方") for tag in entry.tags):
                continue
            got = entry.width / entry.height
            checked += 1
            assert abs(got - target) / target < 0.04, (ratio, entry.label, got, target)
    assert checked > 300, checked


def test_family_budgets(resolutions):
    """No derived row may leave its family's documented size / area budget."""
    for family in resolutions.FAMILIES:
        rows = [e for e in resolutions.ALL_RESOLUTIONS if family.tag in e.tags]
        assert rows, family.tag
        for entry in rows:
            long_side = max(entry.width, entry.height)
            assert min(entry.width, entry.height) >= family.min_side, (family.tag, entry.label)
            assert entry.width % family.stride == 0 and entry.height % family.stride == 0, (family.tag, entry.label)
            if family.max_side is not None:
                assert long_side <= family.max_side, (family.tag, entry.label)
            if family.max_area is not None:
                assert entry.width * entry.height <= family.max_area, (family.tag, entry.label)


def test_ladder_spread(resolutions):
    """每档比例都要有一串阶梯，而不是只有一两个官方桶。"""
    for ratio in resolutions.RATIO_LABELS:
        entries = resolutions.TABLE[ratio]
        areas = [e.megapixels for e in entries]
        assert areas == sorted(areas), ratio
        assert min(areas) <= 0.7, (ratio, min(areas))
        assert any(0.9 <= area <= 2.2 for area in areas), (ratio, areas[:3])
        long_sides = [max(e.width, e.height) for e in entries]
        assert max(long_sides) >= 2048, (ratio, max(long_sides))



def test_labels(resolutions):
    labels = resolutions.ALL_LABELS
    assert len(labels) == len(set(labels)), "duplicate labels would break the combo box"
    for label in labels:
        head, _, rest = label.partition(FIELDS)
        assert head in resolutions.RATIO_TO_WH, label
        assert rest, label
        match = SIZE_RE.search(label)
        entry = resolutions.LABEL_INDEX[label]
        assert match and (int(match.group(1)), int(match.group(2))) == (entry.width, entry.height), label
        assert any(tag == head or True for tag in labels_tags(label))
        assert labels_tags(label), label


def test_flux_caps(resolutions):
    for label, entry in resolutions.LABEL_INDEX.items():
        tags = entry.tags
        if any(tag.startswith("FLUX.3") for tag in tags):
            assert max(entry.width, entry.height) <= FLUX3_MAX_SIDE, label
            assert entry.width * entry.height <= FLUX3_MAX_AREA, label
        if any(tag.startswith("FLUX.2") for tag in tags):
            assert entry.width * entry.height <= FLUX2_MAX_AREA, label
        if any(tag.startswith("MOSS") for tag in tags):
            assert entry.width % 16 == 0 and entry.height % 16 == 0, label


def test_sdxl_official_buckets(resolutions):
    expected = {
        (1024, 1024): "1:1 (Square)",
        (1152, 896): "4:3 (Standard)",
        (896, 1152): "3:4 (Portrait Standard)",
        (1216, 832): "3:2 (Photo)",
        (832, 1216): "2:3 (Portrait Photo)",
        (1536, 640): "16:9 (Widescreen)",
        (640, 1536): "9:16 (Portrait Widescreen)",
        (1344, 768): "7:4 (SDXL Wide)",
        (768, 1344): "4:7 (SDXL Tall)",
    }
    for (width, height), ratio in expected.items():
        hit = [e for e in resolutions.TABLE[ratio] if (e.width, e.height) == (width, height)]
        assert hit, f"SDXL bucket {width}x{height} missing from {ratio}"
        assert any(tag.startswith("SDXL") for tag in hit[0].tags), hit[0].label


def test_qwen_buckets(resolutions):
    qwen21 = {
        "1:1 (Square)": (2048, 2048),
        "4:3 (Standard)": (2400, 1792),
        "3:4 (Portrait Standard)": (1792, 2400),
        "3:2 (Photo)": (2528, 1696),
        "2:3 (Portrait Photo)": (1696, 2528),
        "16:9 (Widescreen)": (2752, 1536),
        "9:16 (Portrait Widescreen)": (1536, 2752),
    }
    qwen10 = {
        "1:1 (Square)": (1328, 1328),
        "16:9 (Widescreen)": (1664, 928),
        "9:16 (Portrait Widescreen)": (928, 1664),
        "4:3 (Standard)": (1472, 1140),
        "3:4 (Portrait Standard)": (1140, 1472),
        "3:2 (Photo)": (1584, 1056),
        "2:3 (Portrait Photo)": (1056, 1584),
    }
    for table, prefix in ((qwen21, "Qwen-Image 2.1"), (qwen10, "Qwen-Image 1.0")):
        for ratio, (width, height) in table.items():
            hit = [e for e in resolutions.TABLE[ratio] if (e.width, e.height) == (width, height)]
            assert hit, f"{prefix} bucket {width}x{height} missing from {ratio}"
            assert any(tag.startswith(prefix) for tag in hit[0].tags), hit[0].label


def test_model_filters_are_meaningful(resolutions):
    """每个模型过滤都要有内容，而且窄预算的模型要被真正收窄。"""
    for model in resolutions.MODEL_FILTERS[1:]:
        per_ratio = []
        for ratio in resolutions.RATIO_LABELS:
            narrowed = js_side_filter(resolutions.ALL_LABELS, ratio, model)
            every = js_side_filter(resolutions.ALL_LABELS, ratio, "全部 (All models)")
            # 过滤结果必须至少有一条（JS 端空列表会回退成全量）
            assert narrowed, (model, ratio)
            # 过滤后的每一行都必须真的带该模型的标签
            for label in narrowed:
                assert any(tag == model or tag.startswith(model + " ") for tag in labels_tags(label)), (model, label)
            per_ratio.append(len(narrowed))
        # SD1.5 的预算最紧（1.2MP / 1536 短边），其它模型每档比例都该有足够多的选择
        if model == "SD1.5":
            assert min(per_ratio) >= 3, (model, per_ratio)
        else:
            assert min(per_ratio) >= 8, (model, per_ratio)

    # SD1.5 的预算最小，随便挑一个比例都必须明显少于全量
    for ratio in resolutions.RATIO_LABELS:
        sd15 = js_side_filter(resolutions.ALL_LABELS, ratio, "SD1.5")
        every = js_side_filter(resolutions.ALL_LABELS, ratio, "全部 (All models)")
        assert len(sd15) < len(every), (ratio, len(sd15), len(every))
        # 而且 SD1.5 的每一档都要落在 1.2MP 内
        for label in sd15:
            entry = resolutions.LABEL_INDEX[label]
            assert entry.width * entry.height <= 1_200_000, label

    # Qwen-Image 2.1 在竖幅 2:3 上不能只剩一个官方桶（这正是用户反馈的问题）
    qwen23 = js_side_filter(resolutions.ALL_LABELS, "2:3 (Portrait Photo)", "Qwen-Image 2.1")
    assert len(qwen23) >= 8, len(qwen23)


def test_node_roundtrip(plugin):
    node_cls = plugin.NODE_CLASS_MAPPINGS["ModelResolutionSelector"]
    inputs = node_cls.INPUT_TYPES()["required"]
    # Layer order on the node: ratio -> model -> resolution (then the swap toggle).
    assert list(inputs) == ["ratio", "model_filter", "resolution", "swap_w_h"], list(inputs)
    ratio_options = inputs["ratio"][0]
    resolution_options = inputs["resolution"][0]
    assert ratio_options == plugin.resolutions.RATIO_LABELS if hasattr(plugin, "resolutions") else True
    assert resolution_options == plugin.nodes.ALL_LABELS
    assert inputs["resolution"][1]["default"] in resolution_options

    node = node_cls()
    for label in resolution_options:
        entry = plugin.nodes.LABEL_INDEX[label]
        width, height = node.pick(entry.ratio, label, "全部 (All models)", False)
        assert (width, height) == (entry.width, entry.height), label
        swapped = node.pick(entry.ratio, label, "全部 (All models)", True)
        assert swapped == (entry.height, entry.width), label

    # unknown but numeric label still wins, so old workflows keep working
    assert node.pick("1:1 (Square)", "1:1 (Square) · 1080x1080 · 1.11MP · 老版标签", "全部 (All models)", False) == (1080, 1080)
    # garbage falls back to the smallest bucket of the ratio
    fallback = plugin.nodes.resolve("???", "16:9 (Widescreen)")
    assert fallback == (min(e.width for e in plugin.resolutions.TABLE["16:9 (Widescreen)"]), 512)


def main():
    package = load_package()
    resolutions = sys.modules["mrs_plugin.resolutions"]
    plugin = package
    package.resolutions = resolutions
    package.nodes = sys.modules["mrs_plugin.nodes"]

    checks = [
        ("table shape", lambda: test_table_shape(resolutions)),
        ("labels", lambda: test_labels(resolutions)),
        ("ratio fidelity", lambda: test_ratio_fidelity(resolutions)),
        ("family budgets", lambda: test_family_budgets(resolutions)),
        ("ladder spread", lambda: test_ladder_spread(resolutions)),
        ("flux caps", lambda: test_flux_caps(resolutions)),
        ("sdxl buckets", lambda: test_sdxl_official_buckets(resolutions)),
        ("qwen buckets", lambda: test_qwen_buckets(resolutions)),
        ("model filters", lambda: test_model_filters_are_meaningful(resolutions)),
        ("node roundtrip", lambda: test_node_roundtrip(plugin)),
    ]
    failures = 0
    for name, check in checks:
        try:
            check()
        except AssertionError as error:
            failures += 1
            print(f"FAIL  {name}: {error}")
        else:
            print(f"ok    {name}")

    print(
        "\nratios={} entries={} filters={}".format(
            len(resolutions.RATIO_LABELS), len(resolutions.ALL_LABELS), len(resolutions.MODEL_FILTERS) - 1
        )
    )
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
