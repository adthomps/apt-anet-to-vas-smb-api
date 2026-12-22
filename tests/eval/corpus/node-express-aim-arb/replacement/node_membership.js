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
router.delete('/:id', async (req, res) => {
  const r = await vasPost('/rbs/v1/subscriptions/' + req.params.id + '/cancel', {});
  res.json({ cancelled: r.status === 200 || r.status === 201 });
});
module.exports = router;
