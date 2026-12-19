<?php
// Obviously fake eval fixture: the Authorize.Net modules are installed but disabled.
return [
    'modules' => [
        'Magento_Store' => 1,
        'Magento_Checkout' => 1,
        'Magento_Payment' => 1,
        'Magento_Braintree' => 1,
        'Magento_AuthorizenetAcceptjs' => 0,
        'Magento_AuthorizenetCardinal' => 0,
    ],
];
