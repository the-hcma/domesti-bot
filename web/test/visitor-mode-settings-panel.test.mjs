import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { devicesGroupedByFamily } from "../.test-build/visitor-mode-settings-panel.mjs";

function device(partial) {
  return {
    available: true,
    compact_icon: null,
    is_light: false,
    is_new: false,
    kind: "switch",
    selected: true,
    ...partial,
  };
}

describe("devicesGroupedByFamily", () => {
  it("groups by family_id with families and devices sorted lexicographically", () => {
    const groups = devicesGroupedByFamily([
      device({
        device_id: "aa:bb:cc:dd:ee:02",
        family_id: "tailwind",
        id: "tailwind:aa:bb:cc:dd:ee:02",
        label: "Garage",
      }),
      device({
        device_id: "aa:bb:cc:dd:ee:01",
        family_id: "kasa",
        id: "kasa:aa:bb:cc:dd:ee:01",
        label: "Zulu lamp",
      }),
      device({
        device_id: "aa:bb:cc:dd:ee:03",
        family_id: "kasa",
        id: "kasa:aa:bb:cc:dd:ee:03",
        label: "Alpha plug",
      }),
      device({
        device_id: "aa:bb:cc:dd:ee:04",
        family_id: "sonos",
        id: "sonos:aa:bb:cc:dd:ee:04",
        label: "Kitchen",
      }),
    ]);

    assert.deepEqual(
      groups.map((group) => group.familyId),
      ["kasa", "sonos", "tailwind"],
    );
    assert.deepEqual(
      groups.map((group) => group.label),
      ["Lights & plugs", "Sonos speakers", "Garage doors"],
    );
    assert.deepEqual(
      groups[0].devices.map((row) => row.label),
      ["Alpha plug", "Zulu lamp"],
    );
  });

  it("falls back to the raw family id when no group label is registered", () => {
    const groups = devicesGroupedByFamily([
      device({
        device_id: "tv-1",
        family_id: "vizio",
        id: "vizio:tv-1",
        label: "Den TV",
      }),
    ]);
    assert.equal(groups[0].label, "vizio");
  });
});
