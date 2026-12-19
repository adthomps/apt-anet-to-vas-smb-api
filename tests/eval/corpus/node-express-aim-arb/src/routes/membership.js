const express = require('express');
const { ApiContracts, ApiControllers, merchantAuth, endpoint } = require('../lib/anet');
const router = express.Router();

// POST /api/membership  monthly club membership via ARB
router.post('/', (req, res) => {
  const interval = new ApiContracts.PaymentScheduleType.Interval();
  interval.setLength(1);
  interval.setUnit(ApiContracts.ARBSubscriptionUnitEnum.MONTHS);

  const schedule = new ApiContracts.PaymentScheduleType();
  schedule.setInterval(interval);
  schedule.setStartDate(new Date().toISOString().substring(0, 10));
  schedule.setTotalOccurrences(9999);

  const creditCard = new ApiContracts.CreditCardType();
  creditCard.setCardNumber(req.body.cardNumber);
  creditCard.setExpirationDate(req.body.expDate);
  const payment = new ApiContracts.PaymentType();
  payment.setCreditCard(creditCard);

  const sub = new ApiContracts.ARBSubscriptionType();
  sub.setName('Bike Club Monthly');
  sub.setPaymentSchedule(schedule);
  sub.setAmount(req.body.amount);
  sub.setPayment(payment);

  const createRequest = new ApiContracts.ARBCreateSubscriptionRequest();
  createRequest.setMerchantAuthentication(merchantAuth());
  createRequest.setSubscription(sub);

  const ctrl = new ApiControllers.ARBCreateSubscriptionController(createRequest.getJSON());
  ctrl.setEnvironment(endpoint());
  ctrl.execute(() => {
    const response = new ApiContracts.ARBCreateSubscriptionResponse(ctrl.getResponse());
    res.json({ subscriptionId: response.getSubscriptionId() });
  });
});

// DELETE /api/membership/:id  cancel
router.delete('/:id', (req, res) => {
  const cancelRequest = new ApiContracts.ARBCancelSubscriptionRequest();
  cancelRequest.setMerchantAuthentication(merchantAuth());
  cancelRequest.setSubscriptionId(req.params.id);
  const ctrl = new ApiControllers.ARBCancelSubscriptionController(cancelRequest.getJSON());
  ctrl.setEnvironment(endpoint());
  ctrl.execute(() => res.json({ cancelled: true }));
});

module.exports = router;
