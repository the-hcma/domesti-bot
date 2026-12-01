// Visitor mode settings panel (Automations hub).
//
// Desktop: the switch and the device checklist, with Save. Phone widths: a read-only summary of the
// devices that are protected. Visitor mode is changed on a computer only, so no toggle or checklist is
// rendered there. The checklist is grouped by family (family ids sorted), and each family's devices are
// sorted lexicographically by their display label.

import { api, HttpError } from "./api.js";
import { ToastVariant } from "./closed-sets.js";
import { COMPACT_LAYOUT_MQ } from "./layout-media.js";
import { formatDeviceDisplay } from "./rule-summary.js";
import { FAMILY_ACTION_GROUP_LABELS } from "./rules-ui-helpers.js";
import { setSettingsDialogStatus } from "./settings-status.js";
import type { VisitorModeDeviceOut, VisitorModeSettingsOut } from "./types.js";
import { showSuccessToast } from "./ui-toast.js";

export const VISITOR_MODE_PANEL_LEAD =
  "While visitor mode is on, automations will not turn off, pause or close the devices checked below, so lights stay on while you have visitors. Automations that turn things on or open them (the garage, for example) still run, your own taps in the dashboard always work, and notification emails still go out saying what was not done. Visitor mode never switches itself off: turn it off when your visitors leave.";
export const VISITOR_MODE_PANEL_LIGHTS_HINT =
  "Lights are checked until you save your own choice. A light discovered later is checked for you and marked new.";
export const VISITOR_MODE_PANEL_PHONE_NOTE =
  "Visitor mode is changed from a computer. This phone shows its current state only.";

/** One family heading plus its devices, both already sorted for display. */
export interface VisitorModeFamilyGroup {
  devices: VisitorModeDeviceOut[];
  familyId: string;
  label: string;
}

/**
 * Group checklist rows by ``family_id`` (families and devices both ASCII-sorted by their display keys).
 */
export function devicesGroupedByFamily(
  devices: readonly VisitorModeDeviceOut[],
): VisitorModeFamilyGroup[] {
  const byFamily = new Map<string, VisitorModeDeviceOut[]>();
  for (const device of devices) {
    const list = byFamily.get(device.family_id) ?? [];
    list.push(device);
    byFamily.set(device.family_id, list);
  }
  return [...byFamily.keys()].sort().map((familyId) => {
    const groupDevices = [...(byFamily.get(familyId) ?? [])].sort((left, right) => {
      const leftKey = deviceSortKey(left);
      const rightKey = deviceSortKey(right);
      // Plain ``<`` / ``>`` keep the ASCII contract in the docstring (``localeCompare`` is locale collation).
      if (leftKey < rightKey) {
        return -1;
      }
      if (leftKey > rightKey) {
        return 1;
      }
      return 0;
    });
    return {
      devices: groupDevices,
      familyId,
      label: FAMILY_ACTION_GROUP_LABELS[familyId] ?? familyId,
    };
  });
}

/**
 * Mount the panel into ``container``. Phone widths get the read-only variant; when the layout crosses the
 * breakpoint while the panel is open, the other variant is mounted in its place. The listener removes itself on
 * the first change after the container has left the page.
 */
export async function mountVisitorModeSettingsPanel(
  container: HTMLElement,
): Promise<void> {
  const layout = window.matchMedia(COMPACT_LAYOUT_MQ);
  let mountedCompact = layout.matches;
  let mountGeneration = 0;

  const mountVariant = async (compact: boolean): Promise<void> => {
    mountedCompact = compact;
    const generation = ++mountGeneration;
    // A variant still loading when the layout changes must not write into the container its replacement owns.
    const isCurrent = (): boolean => generation === mountGeneration;
    container.replaceChildren();
    const status = document.createElement("p");
    status.className = "settings-dialog-status";
    status.hidden = true;
    const showStatusMessage = (
      message: string,
      tone: ToastVariant = ToastVariant.Info,
    ): void => {
      setSettingsDialogStatus(status, message, tone);
    };

    const lead = document.createElement("p");
    lead.className = "settings-dialog-lead";
    lead.textContent = VISITOR_MODE_PANEL_LEAD;

    const summary = document.createElement("p");
    summary.className = "visitor-mode-summary";
    container.append(lead, summary, status);

    if (compact) {
      await mountReadOnly(container, summary, showStatusMessage, isCurrent);
      return;
    }
    await mountEditable(container, summary, showStatusMessage, isCurrent);
  };

  const onLayoutChange = (): void => {
    if (!container.isConnected) {
      layout.removeEventListener("change", onLayoutChange);
      return;
    }
    if (layout.matches !== mountedCompact) {
      void mountVariant(layout.matches);
    }
  };
  layout.addEventListener("change", onLayoutChange);
  await mountVariant(layout.matches);
}

function describeCount(settings: VisitorModeSettingsOut): string {
  const count = settings.protected_device_count;
  const devices = count === 1 ? "1 device" : `${String(count)} devices`;
  return settings.enabled
    ? `Visitor mode is on. Automations will not turn off ${devices}.`
    : `Visitor mode is off. ${devices} would be left on if you turned it on.`;
}

function deviceSortKey(device: VisitorModeDeviceOut): string {
  return `${formatDeviceDisplay(device.device_id, device.label)}\0${device.id}`;
}

function formatError(err: unknown): string {
  if (err instanceof HttpError) {
    return err.detail;
  }
  return err instanceof Error ? err.message : "Unexpected error";
}

async function mountEditable(
  container: HTMLElement,
  summary: HTMLElement,
  showStatusMessage: (message: string, tone?: ToastVariant) => void,
  isCurrent: () => boolean,
): Promise<void> {
  const form = document.createElement("form");
  form.className = "visitor-mode-form";
  form.noValidate = true;

  const enabledRow = document.createElement("label");
  enabledRow.className = "settings-dialog-checkbox";
  const enabledCb = document.createElement("input");
  enabledCb.type = "checkbox";
  enabledRow.append(enabledCb, document.createTextNode("Visitor mode is on"));

  const devicesField = document.createElement("fieldset");
  devicesField.className = "settings-dialog-fieldset";
  const legend = document.createElement("legend");
  legend.textContent = "Devices automations will not turn off";
  const hint = document.createElement("p");
  hint.className = "settings-dialog-help";
  hint.textContent = VISITOR_MODE_PANEL_LIGHTS_HINT;
  const deviceList = document.createElement("div");
  deviceList.className = "visitor-mode-device-list";
  devicesField.append(legend, hint, deviceList);

  const actions = document.createElement("div");
  actions.className = "settings-dialog-actions";
  const saveBtn = document.createElement("button");
  saveBtn.type = "submit";
  saveBtn.className = "btn";
  saveBtn.textContent = "Save";
  actions.append(saveBtn);

  form.append(enabledRow, devicesField, actions);
  container.append(form);
  saveBtn.disabled = true;
  enabledCb.disabled = true;

  let deviceChecks = new Map<string, HTMLInputElement>();
  let busy = false;
  let loaded = false;

  const syncBusy = (): void => {
    saveBtn.disabled = busy;
    enabledCb.disabled = busy;
    for (const cb of deviceChecks.values()) {
      cb.disabled = busy;
    }
  };

  const render = (settings: VisitorModeSettingsOut): void => {
    enabledCb.checked = settings.enabled;
    summary.textContent = describeCount(settings);
    deviceChecks = new Map();
    deviceList.replaceChildren();
    const groups = devicesGroupedByFamily(settings.devices);
    for (const group of groups) {
      const section = document.createElement("div");
      section.className = "visitor-mode-family-group";
      section.dataset["family"] = group.familyId;
      const heading = document.createElement("h4");
      heading.className = "visitor-mode-family-group-title";
      heading.textContent = group.label;
      section.append(heading);
      for (const device of group.devices) {
        const row = document.createElement("label");
        row.className = "settings-dialog-checkbox";
        const cb = document.createElement("input");
        cb.type = "checkbox";
        cb.checked = device.selected;
        deviceChecks.set(device.id, cb);
        row.append(cb, document.createTextNode(rowText(device)));
        section.append(row);
      }
      deviceList.append(section);
    }
    if (settings.devices.length === 0) {
      const empty = document.createElement("p");
      empty.className = "settings-dialog-help";
      empty.textContent =
        "No devices have been discovered yet. Open this tab again once the dashboard shows your devices.";
      deviceList.append(empty);
    }
    syncBusy();
  };

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!loaded) {
      return;
    }
    const selectedIds = [...deviceChecks.entries()]
      .filter(([, cb]) => cb.checked)
      .map(([id]) => id);
    busy = true;
    syncBusy();
    showStatusMessage("Saving…", ToastVariant.Info);
    void api
      .putVisitorModeSettings({
        enabled: enabledCb.checked,
        selected_device_ids: selectedIds,
        // The rows on screen, so a device that appeared while the checklist was open is not taken as unchecked.
        shown_device_ids: [...deviceChecks.keys()],
      })
      .then((saved) => {
        render(saved);
        showStatusMessage("Saved.", ToastVariant.Success);
        showSuccessToast(
          saved.enabled ? "Visitor mode is on." : "Visitor mode is off.",
        );
      })
      .catch((err: unknown) => {
        showStatusMessage(`Save failed: ${formatError(err)}`, ToastVariant.Error);
      })
      .finally(() => {
        busy = false;
        syncBusy();
      });
  });

  try {
    const settings = await api.fetchVisitorModeSettings();
    if (!isCurrent()) {
      return;
    }
    render(settings);
    loaded = true;
  } catch (err) {
    if (!isCurrent()) {
      return;
    }
    showStatusMessage(
      `Could not load visitor mode: ${formatError(err)}`,
      ToastVariant.Error,
    );
  }
}

async function mountReadOnly(
  container: HTMLElement,
  summary: HTMLElement,
  showStatusMessage: (message: string, tone?: ToastVariant) => void,
  isCurrent: () => boolean,
): Promise<void> {
  const note = document.createElement("p");
  note.className = "settings-dialog-help";
  note.textContent = VISITOR_MODE_PANEL_PHONE_NOTE;
  container.append(note);
  try {
    const settings = await api.fetchVisitorModeSettings();
    if (!isCurrent()) {
      return;
    }
    summary.textContent = describeCount(settings);
    const protectedRows = settings.devices.filter((device) => device.selected);
    if (protectedRows.length > 0) {
      const list = document.createElement("div");
      list.className = "visitor-mode-device-list";
      for (const group of devicesGroupedByFamily(protectedRows)) {
        const section = document.createElement("div");
        section.className = "visitor-mode-family-group";
        section.dataset["family"] = group.familyId;
        const heading = document.createElement("h4");
        heading.className = "visitor-mode-family-group-title";
        heading.textContent = group.label;
        section.append(heading);
        const items = document.createElement("ul");
        items.className = "visitor-mode-family-device-list";
        for (const device of group.devices) {
          const item = document.createElement("li");
          item.textContent = rowText(device);
          items.append(item);
        }
        section.append(items);
        list.append(section);
      }
      container.append(list);
    }
  } catch (err) {
    if (!isCurrent()) {
      return;
    }
    showStatusMessage(
      `Could not load visitor mode: ${formatError(err)}`,
      ToastVariant.Error,
    );
  }
}

function rowText(device: VisitorModeDeviceOut): string {
  const name = formatDeviceDisplay(device.device_id, device.label);
  if (!device.available) {
    return `${name} (not currently on the network)`;
  }
  return device.is_new ? `${name} (new)` : name;
}
