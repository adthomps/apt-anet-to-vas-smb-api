# Obviously fake eval fixture. The literal below is a canary, not a credential.
require 'authorizenet'
include AuthorizeNet::API

class AnetBilling
  TRANSACTION_KEY = "EVALCANARY0RUBY0NOTAKEY"

  def initialize
    @transaction = Transaction.new(ENV['ANET_API_LOGIN_ID'], TRANSACTION_KEY, gateway: :sandbox)
  end

  def charge(card_number, exp, amount)
    request = CreateTransactionRequest.new
    request.transactionRequest = TransactionRequestType.new
    request.transactionRequest.amount = amount
    request.transactionRequest.payment = PaymentType.new
    request.transactionRequest.payment.creditCard = CreditCardType.new(card_number, exp)
    request.transactionRequest.transactionType = TransactionTypeEnum::AuthCaptureTransaction
    @transaction.create_transaction(request)
  end

  def save_customer(email)
    request = CreateCustomerProfileRequest.new
    request.profile = CustomerProfileType.new('YOUR_MERCHANT_CUSTOMER_ID', 'Saved card', email, nil, nil)
    @transaction.create_customer_profile(request)
  end
end
