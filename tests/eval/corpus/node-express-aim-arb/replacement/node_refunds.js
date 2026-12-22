const express = require('express');
const { vasPost } = require('../lib/vas');
const router = express.Router();

// POST /api/refunds { transId, amount } for a payment already taken on VAS.
router.post('/', async (req, res) => {
  const r = await vasPost('/pts/v2/payments/' + req.body.transId + '/refunds', {
    orderInformation: { amountDetails: { totalAmount: req.body.amount, currency: 'USD' } }
  });
  res.json({ id: r.data.id, status: r.data.status });
});
module.exports = router;
