/** Shared viewport queries for compact (phone) layouts. */

/** Viewport / device query for compact tiles + compact header chrome.
 *
 * Portrait phones match ``max-width: 768px``. Landscape phones often have a CSS
 * width above 768 (e.g. ~844–932) while height is phone-sized — without the
 * second clause they incorrectly get comfortable layout (one-line EP1 readings
 * and the long bulk-off sentence instead of icons).
 */
export const COMPACT_LAYOUT_MQ =
  "(max-width: 768px), (max-height: 560px) and (hover: none) and (pointer: coarse)";

