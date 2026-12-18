const express = require('express');
const app = express();
app.post('/pay', async (req, res) => {
  const body = {
    createCustomerProfileRequest: {
      merchantAuthentication: { name: process.env.ANET_LOGIN, transactionKey: process.env.ANET_KEY },
      profile: { merchantCustomerId: req.body.customerId, paymentProfiles: { payment: { opaqueData: req.body } } }
    }
  };
  const r = await fetch('https://apitest.authorize.net/xml/v1/request.api', { method: 'POST', body: JSON.stringify(body) });
  res.json(await r.json());
});
app.listen(8080);
