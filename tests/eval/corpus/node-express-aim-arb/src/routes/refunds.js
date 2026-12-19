const express = require('express');
const { ApiContracts, ApiControllers, merchantAuth, endpoint } = require('../lib/anet');
const router = express.Router();

// POST /api/refunds { transId, last4, expDate, amount }
router.post('/', (req, res) => {
  const creditCard = new ApiContracts.CreditCardType();
  creditCard.setCardNumber(req.body.last4);
  creditCard.setExpirationDate(req.body.expDate);
  const payment = new ApiContracts.PaymentType();
  payment.setCreditCard(creditCard);

  const txnRequest = new ApiContracts.TransactionRequestType();
  txnRequest.setTransactionType(ApiContracts.TransactionTypeEnum.REFUNDTRANSACTION);
  txnRequest.setPayment(payment);
  txnRequest.setAmount(req.body.amount);
  txnRequest.setRefTransId(req.body.transId);

  const createRequest = new ApiContracts.CreateTransactionRequest();
  createRequest.setMerchantAuthentication(merchantAuth());
  createRequest.setTransactionRequest(txnRequest);
  const ctrl = new ApiControllers.CreateTransactionController(createRequest.getJSON());
  ctrl.setEnvironment(endpoint());
  ctrl.execute(() => res.json(ctrl.getResponse()));
});

module.exports = router;
