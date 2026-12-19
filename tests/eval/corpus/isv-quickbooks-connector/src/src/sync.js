// Pull settled Authorize.Net batches and post them to QuickBooks Online as deposits.
const ApiContracts = require('authorizenet').APIContracts;
const ApiControllers = require('authorizenet').APIControllers;
const OAuthClient = require('intuit-oauth');
const QBO_BASE = 'https://quickbooks.api.intuit.com/v3/company';

async function syncBatches(merchantAuth, realmId) {
  const req = new ApiContracts.GetSettledBatchListRequest();
  req.setMerchantAuthentication(merchantAuth);
  req.setIncludeStatistics(true);
  const ctrl = new ApiControllers.GetSettledBatchListController(req.getJSON());
  ctrl.execute(() => {
    const resp = new ApiContracts.GetSettledBatchListResponse(ctrl.getResponse());
    // for each batch: getTransactionListRequest then create QBO Deposit
  });
}
module.exports = { syncBatches };
