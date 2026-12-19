const express = require('express');
const { vasPost } = require('../lib/vas');
const router = express.Router();
router.post('/', async (req, res) => {
  const r = await vasPost('/rbs/v1/subscriptions', {
    subscriptionInformation: { planId: process.env.VAS_SMB_CLUB_PLAN_ID, name: 'Bike Club Monthly', startDate: new Date().toISOString() },
    paymentInformation: { customer: { id: req.body.tmsCustomerId } }
  });
  res.json({ subscriptionId: r.data.id });
});
module.exports = router;
