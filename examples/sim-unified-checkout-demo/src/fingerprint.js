/** SIM fingerprint helpers. The HMAC key is the merchant Signature Key, decoded from hex. */

export function fingerprintPayload(loginId, sequence, timestamp, amount, currencyCode) {
  const base = `${trimField(loginId)}^${trimField(sequence)}^${trimField(timestamp)}^${trimField(amount)}^`;
  const currency = trimField(currencyCode);
  return currency ? `${base}${currency}` : base;
}

export function decodeSignatureKey(signatureKey) {
  const hex = trimField(signatureKey);
  if (!/^[0-9a-fA-F]+$/.test(hex) || hex.length % 2 !== 0) {
    throw new Error("Signature Key must be an even-length hex string");
  }
  const bytes = new Uint8Array(hex.length / 2);
  for (let index = 0; index < bytes.length; index += 1) {
    bytes[index] = Number.parseInt(hex.slice(index * 2, index * 2 + 2), 16);
  }
  return bytes;
}

export async function signSimFingerprint(signatureKey, payload) {
  const key = await crypto.subtle.importKey(
    "raw",
    decodeSignatureKey(signatureKey),
    { name: "HMAC", hash: "SHA-512" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(payload));
  return bytesToHex(new Uint8Array(signature)).toUpperCase();
}

export function newSequence() {
  const bytes = new Uint8Array(4);
  crypto.getRandomValues(bytes);
  const value = new DataView(bytes.buffer).getUint32(0);
  return String(value === 0 ? 1 : value);
}

export function unixTimestampSeconds(now = Date.now()) {
  return String(Math.floor(now / 1000));
}

function trimField(value) {
  return String(value ?? "").trim();
}

function bytesToHex(bytes) {
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}
