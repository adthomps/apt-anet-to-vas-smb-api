import {
  fingerprintPayload,
  newSequence,
  signSimFingerprint,
  unixTimestampSeconds,
} from "./fingerprint.js";

const SANDBOX_GATEWAY = "https://test.authorize.net/gateway/transact.dll";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/health") {
      return json({
        ok: true,
        sandbox: true,
        gateway: gatewayUrl(env),
        secretsConfigured: secretsReady(env),
      });
    }

    if (url.pathname === "/api/sim-checkout" && request.method === "POST") {
      return simCheckout(env);
    }

    return env.ASSETS.fetch(request);
  },
};

async function simCheckout(env) {
  if (!secretsReady(env)) {
    return json(
      {
        error: "Sandbox secrets are not configured",
        required: ["ANET_API_LOGIN_ID", "ANET_SIGNATURE_KEY"],
      },
      503,
    );
  }

  const gateway = gatewayUrl(env);
  if (gateway !== SANDBOX_GATEWAY) {
    return json({ error: "This demo posts only to the Authorize.Net sandbox SIM URL" }, 500);
  }

  const amount = String(env.DEMO_AMOUNT || "1.00").trim();
  if (!/^\d+\.\d{2}$/.test(amount)) {
    return json({ error: "DEMO_AMOUNT must be a two-decimal amount with no currency symbol" }, 500);
  }

  const loginId = String(env.ANET_API_LOGIN_ID).trim();
  const sequence = newSequence();
  const timestamp = unixTimestampSeconds();
  const payload = fingerprintPayload(loginId, sequence, timestamp, amount);
  const fingerprint = await signSimFingerprint(env.ANET_SIGNATURE_KEY, payload);

  console.log(
    JSON.stringify({
      event: "sim_checkout_prepared",
      sequence,
      amount,
      gateway,
    }),
  );

  return json({
    action: gateway,
    fields: {
      x_login: loginId,
      x_version: "3.1",
      x_show_form: "PAYMENT_FORM",
      x_method: "CC",
      x_type: "AUTH_CAPTURE",
      x_amount: amount,
      x_fp_sequence: sequence,
      x_fp_timestamp: timestamp,
      x_fp_hash: fingerprint,
      x_relay_response: "FALSE",
    },
  });
}

function secretsReady(env) {
  return Boolean(String(env.ANET_API_LOGIN_ID || "").trim() && String(env.ANET_SIGNATURE_KEY || "").trim());
}

function gatewayUrl(env) {
  return String(env.SIM_GATEWAY_URL || SANDBOX_GATEWAY).trim();
}

function json(body, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
    },
  });
}
