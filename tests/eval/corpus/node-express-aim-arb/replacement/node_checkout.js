const express = require('express');
const { vasPost } = require('../lib/vas');
const router = express.Router();

// POST /api/checkout { transientToken, amount, orderId }
router.post('/', async (req, res) => {
  const body = {
    clientReferenceInformation: { code: req.body.orderId },
    processingInformation: { capture: true },
    tokenInformation: { transientTokenJwt: req.body.transientToken },
    orderInformation: { amountDetails: { totalAmount: req.body.amount, currency: 'USD' } }
  };
  const r = await vasPost('/pts/v2/payments', body);
  if (r.status === 201 && r.data.status === 'AUTHORIZED') return res.json({ ok: true, id: r.data.id });
  res.status(402).json({ ok: false, status: r.data.status });
});
module.exports = router;
