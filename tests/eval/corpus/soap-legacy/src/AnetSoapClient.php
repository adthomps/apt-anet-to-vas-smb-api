<?php
// Obviously fake eval fixture: legacy Authorize.Net SOAP API client (retired), placeholders only.
class AnetSoapClient {
    const WSDL = 'https://apitest.authorize.net/soap/v1/Service.asmx?WSDL';
    public function charge($profileId, $paymentProfileId, $amount) {
        $client = new SoapClient(self::WSDL);
        $auth = array('name' => 'YOUR_LOGIN_ID', 'transactionKey' => 'YOUR_TRANSACTION_KEY');
        return $client->CreateCustomerProfileTransaction(array(
            'merchantAuthentication' => $auth,
            'transaction' => array('profileTransAuthCapture' => array(
                'amount' => $amount,
                'customerProfileId' => $profileId,
                'customerPaymentProfileId' => $paymentProfileId,
            )),
        ));
    }
}
