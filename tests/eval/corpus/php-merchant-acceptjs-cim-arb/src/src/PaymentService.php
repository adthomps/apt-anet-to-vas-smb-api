<?php
require 'vendor/autoload.php';
use net\authorize\api\contract\v1 as AnetAPI;
use net\authorize\api\controller as AnetController;

class PaymentService {
  public function charge($opaqueData, $amount, $invoice) {
    $merchantAuthentication = new AnetAPI\MerchantAuthenticationType();
    $merchantAuthentication->setName(getenv('ANET_LOGIN_ID'));
    $merchantAuthentication->setTransactionKey(getenv('ANET_TRANSACTION_KEY'));
    $payment = new AnetAPI\PaymentType();
    $payment->setOpaqueData($opaqueData);
    $tx = new AnetAPI\TransactionRequestType();
    $tx->setTransactionType("authCaptureTransaction");
    $tx->setAmount($amount);
    $tx->setPayment($payment);
    $req = new AnetAPI\CreateTransactionRequest();
    $req->setMerchantAuthentication($merchantAuthentication);
    $req->setTransactionRequest($tx);
    $controller = new AnetController\CreateTransactionController($req);
    return $controller->executeWithApiResponse(\net\authorize\api\constants\ANetEnvironment::PRODUCTION);
  }
  public function refund($transId, $last4, $amount) {
    $tx = new AnetAPI\TransactionRequestType();
    $tx->setTransactionType("refundTransaction");
    $tx->setRefTransId($transId);
    // ...
  }
  public function saveCustomer($email) {
    $req = new AnetAPI\CreateCustomerProfileRequest();
    // CIM profile for returning customers
  }
}
