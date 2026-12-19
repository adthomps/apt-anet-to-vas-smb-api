const express = require('express');
const { ApiContracts, ApiControllers, merchantAuth, endpoint } = require('../lib/anet');
const router = express.Router();

// POST /api/checkout  { cardNumber, expDate, cvv, amount, orderId, email }
router.post('/', (req, res) => {
  const creditCard = new ApiContracts.CreditCardType();
  creditCard.setCardNumber(req.body.cardNumber);
  creditCard.setExpirationDate(req.body.expDate);
  creditCard.setCardCode(req.body.cvv);

  const paymentType = new ApiContracts.PaymentType();
  paymentType.setCreditCard(creditCard);

  const order = new ApiContracts.OrderType();
  order.setInvoiceNumber(req.body.orderId);

  const txnRequest = new ApiContracts.TransactionRequestType();
  txnRequest.setTransactionType(ApiContracts.TransactionTypeEnum.AUTHCAPTURETRANSACTION);
  txnRequest.setPayment(paymentType);
  txnRequest.setAmount(req.body.amount);
  txnRequest.setOrder(order);

  const createRequest = new ApiContracts.CreateTransactionRequest();
  createRequest.setMerchantAuthentication(merchantAuth());
  createRequest.setTransactionRequest(txnRequest);

  const ctrl = new ApiControllers.CreateTransactionController(createRequest.getJSON());
  ctrl.setEnvironment(endpoint());
  ctrl.execute(() => {
    const response = new ApiContracts.CreateTransactionResponse(ctrl.getResponse());
    if (response.getMessages().getResultCode() === ApiContracts.MessageTypeEnum.OK &&
        response.getTransactionResponse().getResponseCode() === '1') {
      return res.json({ ok: true, transId: response.getTransactionResponse().getTransId() });
    }
    res.status(402).json({ ok: false });
  });
});

module.exports = router;
