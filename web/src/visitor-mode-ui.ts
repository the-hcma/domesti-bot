// Visitor mode on the dashboard: header toggle, banner and the phone header icon.
//
// The switch and the device checklist are desktop-only controls; the phone shows
// the state (visitors icon in place of the robot, a banner) and nothing to edit.

const SVG_NS = "http://www.w3.org/2000/svg";

export const VISITOR_MODE_ABOUT_NOTICE = "Visitor mode is on.";
export const VISITOR_MODE_ABOUT_NOTICE_DETAIL =
  "Automations will not turn off the devices chosen in Automations → Visitor mode.";
export const VISITOR_MODE_CHOOSE_LABEL = "Choose devices…";
export const VISITOR_MODE_TOGGLE_LABEL = "Visitor mode";

/** Last visitor mode summary the dashboard rendered, read by the About dialog. */
export class VisitorModeView {
  enabled = false;
  protectedDeviceCount = 0;
}

export function createVisitorModeBanner(
  protectedDeviceCount: number,
  onChooseDevices: (() => void) | null,
): HTMLElement {
  const banner = document.createElement("aside");
  banner.className = "visitor-mode-banner";
  banner.setAttribute("role", "status");

  const text = document.createElement("p");
  text.className = "visitor-mode-banner-message";
  text.textContent = visitorModeBannerMessage(protectedDeviceCount);
  banner.append(text);

  if (onChooseDevices !== null) {
    const choose = document.createElement("button");
    choose.type = "button";
    choose.className = "visitor-mode-banner-btn";
    choose.textContent = VISITOR_MODE_CHOOSE_LABEL;
    choose.addEventListener("click", onChooseDevices);
    banner.append(choose);
  }
  return banner;
}

export function createVisitorModeHeaderToggle(options: {
  enabled: boolean;
  disabled: boolean;
  onChooseDevices: () => void;
  onToggle: (next: boolean) => void;
}): HTMLElement {
  const wrap = document.createElement("div");
  wrap.className = "visitor-mode-toggle";

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "visitor-mode-toggle-btn";
  toggle.setAttribute("role", "switch");
  toggle.setAttribute("aria-checked", options.enabled ? "true" : "false");
  toggle.dataset["on"] = options.enabled ? "true" : "false";
  toggle.disabled = options.disabled;
  toggle.title = options.enabled
    ? "Visitor mode is on: automations will not turn off the chosen devices"
    : "Turn on visitor mode so automations leave the chosen devices on";
  toggle.append(createVisitorsIcon(18), document.createTextNode(VISITOR_MODE_TOGGLE_LABEL));
  toggle.addEventListener("click", () => {
    // Disabled until the dashboard re-renders after the write, so a second click cannot send a value
    // computed from the same snapshot.
    toggle.disabled = true;
    options.onToggle(!options.enabled);
  });

  const choose = document.createElement("button");
  choose.type = "button";
  choose.className = "visitor-mode-choose-link";
  choose.textContent = VISITOR_MODE_CHOOSE_LABEL;
  choose.addEventListener("click", options.onChooseDevices);

  wrap.append(toggle, choose);
  return wrap;
}

/** Two people (head and shoulders), stroke-only so it follows the surrounding text color. */
export function createVisitorsIcon(size: number): SVGElement {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("class", "visitors-icon");
  svg.setAttribute("width", String(size));
  svg.setAttribute("height", String(size));
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.8");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  for (const d of [
    "M9 11a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4Z",
    "M2.8 20c0-3.3 2.8-5.8 6.2-5.8s6.2 2.5 6.2 5.8",
    "M16.2 4.9a3 3 0 0 1 0 5.8",
    "M18 14.6c1.9.7 3.2 2.5 3.2 5.4",
  ]) {
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  return svg;
}

export function visitorModeBannerMessage(protectedDeviceCount: number): string {
  const devices =
    protectedDeviceCount === 1
      ? "1 device"
      : `${String(protectedDeviceCount)} devices`;
  return `Visitor mode is on: automations will not turn off, pause or close ${devices}. Turn it off when your visitors leave.`;
}

export const visitorModeView = new VisitorModeView();
