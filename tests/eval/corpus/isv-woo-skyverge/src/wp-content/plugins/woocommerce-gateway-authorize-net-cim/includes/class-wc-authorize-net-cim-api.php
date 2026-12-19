<?php
class WC_Authorize_Net_CIM_API extends Framework\SV_WC_API_Base {
    const PRODUCTION_ENDPOINT = 'https://api2.authorize.net/xml/v1/request.api';
    const TEST_ENDPOINT = 'https://apitest.authorize.net/xml/v1/request.api';
    public function create_customer_profile( $order ) { /* createCustomerProfileRequest */ }
    public function credit_card_charge( $order ) { /* createTransactionRequest authCaptureTransaction */ }
}
