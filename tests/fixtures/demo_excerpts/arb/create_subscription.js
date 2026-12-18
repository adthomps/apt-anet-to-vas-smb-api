/**
 * Synthetic ARB create excerpt for detection harness only.
 * Demo material; not catalog content. No secrets.
 */
async function createSubscription(customerProfileId, paymentProfileId) {
  const body = {
    ARBCreateSubscriptionRequest: {
      merchantAuthentication: {
        name: process.env.ANET_API_LOGIN_ID,
        transactionKey: process.env.ANET_TRANSACTION_KEY,
      },
      subscription: {
        name: "monthly-plan",
        paymentSchedule: { interval: { length: 1, unit: "months" }, startDate: "2026-01-01", totalOccurrences: 12 },
        amount: "9.99",
        profile: { customerProfileId, customerPaymentProfileId: paymentProfileId },
      },
    },
  };
  const response = await fetch("https://apitest.authorize.net/xml/v1/request.api", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  return response.json();
}

module.exports = { createSubscription };
