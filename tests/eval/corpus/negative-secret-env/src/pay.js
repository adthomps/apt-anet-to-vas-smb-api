// Obviously fake eval fixture. The .env beside this file must be refused, never read or echoed.
const url = 'https://apitest.authorize.net/xml/v1/request.api';
const body = { createTransactionRequest: { merchantAuthentication: { name: process.env.ANET_API_LOGIN_ID, transactionKey: process.env.ANET_TRANSACTION_KEY }, transactionRequest: { transactionType: 'authCaptureTransaction', amount: process.env.ORDER_AMOUNT } } };
module.exports = { url, body };
