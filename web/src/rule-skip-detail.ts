// Which recorded skip a rule card or the inspector explains (pure, so it is tested without a DOM).

import { RuleSkipReason } from "./closed-sets.js";

/**
 * The text that says why a rule left devices alone, or null when there is nothing to say: a visitor-mode skip
 * on its last fire, the vacation-mode hold, or the late-arrival grace that held an EP1 "clear" rule.
 */
export function ruleSkipDetailText(rule: {
  last_skip_detail?: string | null;
  last_skip_reason?: string | null;
}): string | null {
  if (
    rule.last_skip_reason !== RuleSkipReason.ArrivalGrace &&
    rule.last_skip_reason !== RuleSkipReason.VisitorMode &&
    rule.last_skip_reason !== RuleSkipReason.VacationMode
  ) {
    return null;
  }
  if (rule.last_skip_detail == null || rule.last_skip_detail === "") {
    return null;
  }
  return rule.last_skip_detail;
}
