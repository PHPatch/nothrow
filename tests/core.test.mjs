import assert from "node:assert/strict";
import test from "node:test";
import { filterSlips, formatTime, ledGameBuckets, summarySentence } from "../web/core.js";

test("formats replay time as minutes and zero-padded seconds", () => {
  assert.equal(formatTime(0), "0:00");
  assert.equal(formatTime(545), "9:05");
  assert.equal(formatTime(1574), "26:14");
  assert.equal(formatTime(-1), "0:00");
});

test("summary uses singular game and minute wording", () => {
  assert.equal(
    summarySentence({ name: "Northgate", games_led: 1, led_lost: 1, slips: 1, lead_minutes: 14 }),
    "Northgate led 1 game and lost 1 of them. A lead slipped once every 14 minutes.",
  );
});

test("empty team summary makes the lack of slips clear", () => {
  assert.equal(
    summarySentence({ name: "Northgate", games_led: 0, led_lost: 0, slips: 0, lead_minutes: 0 }),
    "Northgate did not lead any games. No leads slipped.",
  );
  assert.equal(
    summarySentence({ name: "Stonefield", games_led: 2, led_lost: 0, slips: 0, lead_minutes: 18 }),
    "Stonefield led 2 games and lost 0 of them. No leads slipped.",
  );
});

test("filters by kind and games we lost without mutating the list", () => {
  const slips = [
    { kind: "fight", won: false },
    { kind: "objective", won: true },
    { kind: "fight", won: true },
  ];
  assert.deepEqual(filterSlips(slips, "fight", true), [{ kind: "fight", won: false }]);
  assert.deepEqual(filterSlips(slips, "all", true), [slips[0]]);
  assert.deepEqual(filterSlips([], "fight"), []);
  assert.equal(slips.length, 3);
});

test("led-game buckets combine wins and losses and handle an empty team", () => {
  assert.deepEqual(ledGameBuckets({ led_games_by_slips: {
    won: { "0": 2, "1": 1, "2+": 0 },
    lost: { "0": 1, "1": 0, "2+": 3 },
  } }), [
    { bucket: "0", count: 3, won: 2, lost: 1 },
    { bucket: "1", count: 1, won: 1, lost: 0 },
    { bucket: "2+", count: 3, won: 0, lost: 3 },
  ]);
  assert.deepEqual(ledGameBuckets({}), [
    { bucket: "0", count: 0, won: 0, lost: 0 },
    { bucket: "1", count: 0, won: 0, lost: 0 },
    { bucket: "2+", count: 0, won: 0, lost: 0 },
  ]);
});