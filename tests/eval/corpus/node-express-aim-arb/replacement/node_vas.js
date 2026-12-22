const crypto = require('crypto');
const jwt = require('jsonwebtoken');
const BASE = process.env.VAS_SMB_RUN_ENVIRONMENT; // https://apitest.visaacceptance.com
// MLE shapes: encryptedRequest and encryptedResponse. RSA-OAEP-256. Do not copy crypto samples.
async function vasPost(path, body) {
  const payload = JSON.stringify(body);
  const digest = crypto.createHash('sha256').update(payload).digest('base64');
  const token = jwt.sign({ digest, digestAlgorithm: 'SHA-256', 'request-method': 'post', 'request-resource-path': path, 'v-c-jwt-version': '2', iss: process.env.VAS_SMB_MERCHANT_ID },
    Buffer.from(process.env.VAS_SMB_SECRET_KEY, 'base64'), { algorithm: 'HS256', keyid: process.env.VAS_SMB_API_KEY_ID, expiresIn: 120 });
  const r = await fetch(BASE + path, { method: 'POST', headers: { 'content-type': 'application/json', Authorization: 'Bearer ' + token }, body: payload });
  return { status: r.status, data: await r.json() };
}
module.exports = { vasPost };
