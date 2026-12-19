const ApiContracts = require('authorizenet').APIContracts;
const ApiControllers = require('authorizenet').APIControllers;
const SDKConstants = require('authorizenet').Constants;

function merchantAuth() {
  const auth = new ApiContracts.MerchantAuthenticationType();
  auth.setName(process.env.ANET_API_LOGIN_ID);
  auth.setTransactionKey(process.env.ANET_TRANSACTION_KEY);
  return auth;
}

function endpoint() {
  return process.env.ANET_ENV === 'production'
    ? SDKConstants.endpoint.production
    : SDKConstants.endpoint.sandbox;
}

module.exports = { ApiContracts, ApiControllers, merchantAuth, endpoint };
