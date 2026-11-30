import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { visitorModeBannerMessage } from "../.test-build/visitor-mode-ui.mjs";

describe("visitorModeBannerMessage", () => {
  it("names a single protected device in the singular", () => {
    assert.match(visitorModeBannerMessage(1), /\b1 device\./);
  });

  it("counts several protected devices in the plural", () => {
    assert.match(visitorModeBannerMessage(5), /\b5 devices\./);
  });

  it("says visitor mode is on and that it is turned off by hand", () => {
    const message = visitorModeBannerMessage(2);
    assert.ok(message.startsWith("Visitor mode is on"));
    assert.match(message, /Turn it off when your visitors leave/);
  });
});
