// Visitor mode on the dashboard.
//
// The dashboard only signals the mode: the header robot becomes the visitors robot (``brand-robot.ts``)
// and the About dialog says so. The switch and the device checklist live in Automations → Visitors
// (``visitor-mode-settings-panel.ts``), nowhere else.

export const VISITOR_MODE_ABOUT_NOTICE = "Visitor mode is on.";
export const VISITOR_MODE_ABOUT_NOTICE_DETAIL =
  "Automations will not turn off the devices chosen in Automations → Visitors.";

/** Last visitor mode state the dashboard rendered, read by the About dialog. */
export class VisitorModeView {
  enabled = false;
}

export const visitorModeView = new VisitorModeView();
