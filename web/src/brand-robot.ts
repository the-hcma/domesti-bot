// The robot mascot in the dashboard header, and the "visitors" variant of it.
//
// Both are drawn in the same 24x24 box and rendered at the same size (``.brand-mark-svg``), so switching
// between them never moves the header. The visitors variant is the same robot with two smaller robots
// standing behind it, shown while visitor mode is on.

const SVG_NS = "http://www.w3.org/2000/svg";

/** Class on the ``<svg>`` while visitor mode is on; tests and CSS can tell the two icons apart. */
export const BRAND_ROBOT_VISITORS_CLASS = "brand-mark-svg-visitors";

/** Accessible label when the visitors robot stands in for About on a phone. */
export const BRAND_ROBOT_VISITORS_ABOUT_LABEL = "Visitor mode is on — About domesti-bot";

/** Accessible label for the decorative desktop robot while visitor mode is on. */
export const BRAND_ROBOT_VISITORS_STATUS_LABEL = "Visitor mode is on";

/**
 * Build the 30x30 header robot.
 *
 * With ``visitors`` set, the robot is drawn smaller in front of two more robots, which are the cue that
 * visitor mode is on.
 */
export function createBrandRobotSvg(visitors: boolean): SVGSVGElement {
  const svg = createSvgElement("svg", {
    class: visitors ? `brand-mark-svg ${BRAND_ROBOT_VISITORS_CLASS}` : "brand-mark-svg",
    height: "30",
    viewBox: "0 0 24 24",
    width: "30",
    "aria-hidden": "true",
  });
  if (!visitors) {
    svg.append(...createRobotParts(false));
    return svg;
  }
  // Back robots first, so the front one covers them. Each ``translate``/``scale`` pair keeps the robot
  // inside the 24x24 box: the back robots peek out on either side and above the front one.
  svg.append(
    createRobotGroup("translate(-0.9 3.4) scale(0.62)", true, false),
    createRobotGroup("translate(10.9 3.4) scale(0.62)", true, false),
    createRobotGroup("translate(2.4 5.1) scale(0.8)", false, true),
  );
  return svg;
}

function createRobotGroup(transform: string, dimmed: boolean, opaqueHead: boolean): SVGGElement {
  const group = createSvgElement("g", { transform });
  if (dimmed) {
    group.setAttribute("opacity", "0.6");
  }
  group.append(...createRobotParts(opaqueHead));
  return group;
}

function createRobotParts(opaqueHead: boolean): SVGElement[] {
  const body = createSvgElement("rect", {
    class: "brand-mark-bm-body",
    height: "10",
    rx: "2.5",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "stroke-width": "1.2",
    width: "13",
    x: "5.5",
    y: "12.8",
  });
  const apron = createSvgElement("path", {
    class: "brand-mark-bm-apron",
    d: "M6 13.2 L18 13.2 L17.2 20.8 Q12 22.4 6.8 20.8 Z",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "stroke-width": "1.05",
  });
  const waist = createSvgElement("path", {
    class: "brand-mark-bm-waist",
    d: "M7.5 18.5h9",
    "stroke-linecap": "round",
    "stroke-width": "1.05",
  });
  const neck = createSvgElement("rect", {
    class: "brand-mark-bm-neck",
    height: "2.4",
    rx: "0.9",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "stroke-width": "0.9",
    width: "5.2",
    x: "9.4",
    y: "11.4",
  });
  const head = createSvgElement("rect", {
    class: "brand-mark-bm-head",
    fill: "none",
    height: "9.05",
    rx: "3.2",
    "stroke-linecap": "round",
    "stroke-linejoin": "round",
    "stroke-width": "1.2",
    width: "14.4",
    x: "4.8",
    y: "3.35",
  });
  if (opaqueHead) {
    // The head is an outline in the plain robot; in front of other robots it must hide them. The inline
    // style beats the class rule that sets ``fill: none``.
    head.setAttribute("style", "fill: var(--bg)");
  }
  const antennaRod = createSvgElement("line", {
    class: "brand-mark-bm-antenna-rod",
    "stroke-linecap": "round",
    "stroke-width": "1.15",
    x1: "12",
    x2: "12",
    y1: "3.35",
    y2: "0.65",
  });
  const antennaBall = createSvgElement("circle", {
    class: "brand-mark-bm-antenna-ball",
    cx: "12",
    cy: "0.55",
    r: "0.85",
    "stroke-width": "0.55",
  });
  const eyeLeft = createSvgElement("circle", {
    class: "brand-mark-bm-eye",
    cx: "9.15",
    cy: "7.05",
    r: "1.22",
  });
  const eyeRight = createSvgElement("circle", {
    class: "brand-mark-bm-eye",
    cx: "14.85",
    cy: "7.05",
    r: "1.22",
  });
  const mouth = createSvgElement("path", {
    class: "brand-mark-bm-mouth",
    d: "M8.15 9.35 Q12 11.05 15.85 9.35",
  });
  return [body, apron, waist, neck, head, antennaRod, antennaBall, eyeLeft, eyeRight, mouth];
}

function createSvgElement<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attributes: Record<string, string>,
): SVGElementTagNameMap[K] {
  const element = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attributes)) {
    element.setAttribute(name, value);
  }
  return element;
}
