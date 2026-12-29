import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { ruleSkipDetailText } from "../.test-build/rule-skip-detail.mjs";

describe("ruleSkipDetailText", () => {
  it("explains a vacation-mode hold", () => {
    assert.equal(
      ruleSkipDetailText({
        last_skip_detail: "Vacation mode is on; set run_during_vacation on the rule to run it while away",
        last_skip_reason: "vacation_mode",
      }),
      "Vacation mode is on; set run_during_vacation on the rule to run it while away",
    );
  });

  it("explains a visitor-mode skip", () => {
    assert.equal(
      ruleSkipDetailText({ last_skip_detail: "Kitchen lamp stayed on", last_skip_reason: "visitor_mode" }),
      "Kitchen lamp stayed on",
    );
  });

  it("explains a late-arrival grace with its end time", () => {
    assert.equal(
      ruleSkipDetailText({
        last_skip_detail: "Any device clear 10m+: not met (Everything Presence One (arrival grace until 2026-12-29 00:07:00 EST (2026-12-29 05:07:00 UTC)))",
        last_skip_reason: "arrival_grace",
      }),
      "Any device clear 10m+: not met (Everything Presence One (arrival grace until 2026-12-29 00:07:00 EST (2026-12-29 05:07:00 UTC)))",
    );
  });

  it("says nothing for other reasons or an empty detail", () => {
    assert.equal(ruleSkipDetailText({ last_skip_detail: "remaining_s=273", last_skip_reason: "cooldown" }), null);
    assert.equal(ruleSkipDetailText({ last_skip_detail: "", last_skip_reason: "vacation_mode" }), null);
    assert.equal(ruleSkipDetailText({ last_skip_detail: null, last_skip_reason: null }), null);
  });
});
