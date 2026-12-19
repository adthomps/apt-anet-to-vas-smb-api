require('dotenv').config();
const express = require('express');
const bodyParser = require('body-parser');
const checkout = require('./routes/checkout');
const membership = require('./routes/membership');
const refunds = require('./routes/refunds');

const app = express();
app.use(bodyParser.json());
app.use('/api/checkout', checkout);
app.use('/api/membership', membership);
app.use('/api/refunds', refunds);
app.listen(process.env.PORT || 3000);
