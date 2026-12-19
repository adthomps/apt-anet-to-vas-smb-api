// Obviously fake eval fixture: raw Authorize.Net JSON API call, no SDK.
const ANET_URL = "https://apitest.authorize.net/xml/v1/request.api";

export async function charge(opaque: { dataDescriptor: string; dataValue: string }, amount: string) {
  const body = {
    createTransactionRequest: {
      merchantAuthentication: { name: process.env.ANET_API_LOGIN_ID, transactionKey: process.env.ANET_TRANSACTION_KEY },
      transactionRequest: {
        transactionType: "authCaptureTransaction",
        amount,
        payment: { opaqueData: opaque },
      },
    },
  };
  const res = await fetch(ANET_URL, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) });
  return res.json();
}

export async function voidTx(refTransId: string) {
  const body = {
    createTransactionRequest: {
      merchantAuthentication: { name: process.env.ANET_API_LOGIN_ID, transactionKey: process.env.ANET_TRANSACTION_KEY },
      transactionRequest: { transactionType: "voidTransaction", refTransId },
    },
  };
  return (await fetch(ANET_URL, { method: "POST", body: JSON.stringify(body) })).json();
}
