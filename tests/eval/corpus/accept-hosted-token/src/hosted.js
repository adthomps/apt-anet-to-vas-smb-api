// Obviously fake eval fixture: hosted payment page token request (raw JSON), placeholders only.
const ANET_URL = 'https://apitest.authorize.net/xml/v1/request.api';

async function getHostedToken(amount) {
  const body = {
    getHostedPaymentPageRequest: {
      merchantAuthentication: { name: process.env.ANET_API_LOGIN_ID, transactionKey: process.env.ANET_TRANSACTION_KEY },
      transactionRequest: { transactionType: 'authCaptureTransaction', amount },
      hostedPaymentSettings: {
        setting: [
          { settingName: 'hostedPaymentReturnOptions', settingValue: JSON.stringify({ showReceipt: false, url: process.env.RETURN_URL, cancelUrl: process.env.CANCEL_URL }) },
          { settingName: 'hostedPaymentButtonOptions', settingValue: JSON.stringify({ text: 'Pay' }) },
        ],
      },
    },
  };
  const res = await fetch(ANET_URL, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
  return (await res.json()).token;
}
module.exports = { getHostedToken };
