import { app } from "../../scripts/app.js";

/**
 * Front-end half of "Model Resolution Selector".
 *
 * Layer order on the node: ratio -> model_filter -> resolution.
 *
 * The Python side ships one flat combo with every bucket of every ratio (so
 * API / headless prompts keep validating).  Here we narrow that combo to the
 * selected ratio, optionally to one model family, and keep the two layers in
 * sync when the user picks a resolution that belongs to another ratio.
 *
 * Two renderers have to be kept happy:
 *   - legacy canvas nodes read `widget.options.values` directly;
 *   - the Vue node renderer (frontend 1.5x+) renders from a Pinia widget store,
 *     so a plain `widget.options.values = ...` write is invisible to it.  The
 *     class setter `widget.options = {...}` re-registers the option object in
 *     that store, which is what makes the dropdown re-render.
 *
 * Label contract (produced by resolutions.py, do not change one side only):
 *     "<ratio> · <w>x<h> · <mp>MP · <tag> | <tag>"
 */
const NODE_CLASS = "ModelResolutionSelector";
const SEP_FIELD = " · ";
const SEP_TAG = " | ";

const ratioOf = (label) => {
  if (typeof label !== "string") return "";
  const i = label.indexOf(SEP_FIELD);
  return i < 0 ? "" : label.slice(0, i);
};

const tagsOf = (label) => {
  if (typeof label !== "string") return [];
  const i = label.lastIndexOf(SEP_FIELD);
  if (i < 0) return [];
  return label
    .slice(i + SEP_FIELD.length)
    .split(SEP_TAG)
    .map((tag) => tag.trim())
    .filter(Boolean);
};

const tagMatches = (tag, model) => tag === model || tag.startsWith(model + " ");

function widgetValues(widget) {
  if (!widget || !widget.options) return null;
  const values = widget.options.values;
  if (typeof values === "function") {
    try {
      return values();
    } catch (error) {
      return null;
    }
  }
  return Array.isArray(values) ? values : null;
}

function sameValues(a, b) {
  if (!a || a.length !== b.length) return false;
  for (let i = 0; i < a.length; i += 1) {
    if (a[i] !== b[i]) return false;
  }
  return true;
}

function syncLegacySelect(widget, values) {
  const el = widget.inputEl;
  if (!el || el.tagName !== "SELECT") return;
  el.innerHTML = "";
  for (const value of values) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    el.appendChild(option);
  }
  el.value = widget.value;
}

function applyComboValues(widget, values) {
  if (!widget || !values.length) return;
  const current = widgetValues(widget);
  if (!sameValues(current, values)) {
    const options = { ...(widget.options || {}) };
    options.values = values;
    try {
      // BaseWidget's setter hands the new option object to the reactive widget
      // store; without it the Vue dropdown keeps rendering the stale list.
      widget.options = options;
    } catch (error) {
      widget.options = widget.options || {};
      widget.options.values = values;
    }
    syncLegacySelect(widget, values);
  }
  if (!values.includes(widget.value)) {
    widget.value = values[0];
  }
}

function candidatesFor(state, ratioLabel, modelLabel) {
  const inRatio = state.allLabels.filter((label) => ratioOf(label) === ratioLabel);
  const pool = inRatio.length ? inRatio : state.allLabels;
  if (!modelLabel || modelLabel === state.allModel) return pool;
  const narrowed = pool.filter((label) =>
    tagsOf(label).some((tag) => tagMatches(tag, modelLabel))
  );
  // A ratio nobody documents for that model: better to show everything for
  // the ratio than to leave the user with an empty combo.
  return narrowed.length ? narrowed : pool;
}

function refresh(node, options = {}) {
  const state = node.__mrs;
  if (!state) return;
  const { ratioW, resolutionW, modelW } = state;
  if (!ratioW || !resolutionW) return;

  if (options.syncRatio) {
    const committedRatio = ratioOf(resolutionW.value);
    if (committedRatio && committedRatio !== ratioW.value) {
      // Loading a workflow (or an API prompt) can restore the two layers out
      // of sync; the committed resolution wins, the ratio follows it.
      state.syncing = true;
      try {
        ratioW.value = committedRatio;
      } finally {
        state.syncing = false;
      }
    }
  }

  const list = candidatesFor(state, ratioW.value, modelW ? modelW.value : state.allModel);
  state.lastList = list;
  applyComboValues(resolutionW, list);
  node.setDirtyCanvas?.(true, true);
}

function install(node) {
  const widgets = node.widgets ?? [];
  const find = (name) => widgets.find((widget) => widget.name === name);
  const ratioW = find("ratio");
  const resolutionW = find("resolution");
  const modelW = find("model_filter");
  if (!ratioW || !resolutionW) return;

  const allLabels = widgetValues(resolutionW) ?? [];
  const allModels = widgetValues(modelW) ?? [];
  node.__mrs = {
    ratioW,
    resolutionW,
    modelW,
    // Snapshot of the full list shipped by the server, so narrowing never
    // erodes what later ratio switches can show.
    allLabels: [...allLabels],
    allModel: allModels[0] ?? "全部 (All models)",
    lastList: [...allLabels],
    syncing: false,
  };

  const hook = (widget, syncRatio) => {
    if (!widget) return;
    const original = widget.callback;
    widget.callback = function (value, ...rest) {
      const result = original?.apply(this, [value, ...rest]);
      if (!node.__mrs?.syncing) refresh(node, { syncRatio });
      return result;
    };
  };

  hook(ratioW, false);
  hook(modelW, false);
  hook(resolutionW, true);

  // Safety net: some call paths change a widget value without invoking its
  // callback, but all of them funnel through onWidgetChanged.
  const onWidgetChanged = node.onWidgetChanged;
  node.onWidgetChanged = function (name, ...rest) {
    const result = onWidgetChanged?.apply(this, [name, ...rest]);
    if (!node.__mrs?.syncing && (name === "ratio" || name === "model_filter" || name === "resolution")) {
      refresh(node, { syncRatio: name === "resolution" });
    }
    return result;
  };

  refresh(node, { syncRatio: true });
}

app.registerExtension({
  name: "comfyui-resolution-selector.ModelResolutionSelector",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== NODE_CLASS) return;

    const onNodeCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const result = onNodeCreated?.apply(this, arguments);
      try {
        install(this);
      } catch (error) {
        console.warn("[resolution-selector] install failed", error);
      }
      return result;
    };

    const onConfigure = nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure = function (info) {
      const result = onConfigure?.apply(this, arguments);
      try {
        // Widget options are restored from the workflow, re-apply the filter.
        if (!this.__mrs) install(this);
        else refresh(this, { syncRatio: true });
      } catch (error) {
        console.warn("[resolution-selector] configure failed", error);
      }
      return result;
    };
  },
});
