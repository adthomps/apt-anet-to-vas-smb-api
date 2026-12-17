import assert from "node:assert/strict";
import test from "node:test";
import { createHmac } from "node:crypto";
import {
  decodeSignatureKey,
  fingerprintPayload,
  signSimFingerprint,
} from "../src/fingerprint.js";

const EXAMPLE_KEY =
  "72207A5E14B41DD15E473510AF35F5F0972FD6E5D421532C36B47A126F30512CA230F0F73C45D5FAC07D8A8C3265AE20B220FAB37B667491FCD5D1C11B8E0F5B";

test("fingerprint payload keeps the required field order and trailing caret", () => {
  assert.equal(fingerprintPayload("authnettest", "789", "67897654", "10.50"), "authnettest^789^67897654^10.50^");
  assert.equal(
    fingerprintPayload("authnettest", "789", "67897654", "10.50", "USD"),
    "authnettest^789^67897654^10.50^USD",
  );
});

test("signature key is decoded from hex before HMAC-SHA512", async () => {
  const payload = fingerprintPayload("authnettest", "789", "67897654", "10.50");
  const expected = createHmac("sha512", Buffer.from(EXAMPLE_KEY, "hex")).update(payload, "utf8").digest("hex").toUpperCase();
  const actual = await signSimFingerprint(EXAMPLE_KEY, payload);
  assert.equal(actual, expected);
  assert.equal(decodeSignatureKey(EXAMPLE_KEY).byteLength, EXAMPLE_KEY.length / 2);
});

test("a non-hex signature key is rejected", () => {
  assert.throws(() => decodeSignatureKey("not-a-hex-key"), /hex string/);
});
