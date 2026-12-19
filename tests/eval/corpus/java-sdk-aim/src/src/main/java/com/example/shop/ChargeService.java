package com.example.shop;

// Obviously fake eval fixture. Placeholders only.
import net.authorize.Environment;
import net.authorize.api.contract.v1.*;
import net.authorize.api.controller.CreateTransactionController;
import net.authorize.api.controller.base.ApiOperationBase;

public class ChargeService {
    public ANetApiResponse charge(String cardNumber, String expiry, java.math.BigDecimal amount) {
        ApiOperationBase.setEnvironment(Environment.SANDBOX);
        MerchantAuthenticationType auth = new MerchantAuthenticationType();
        auth.setName(System.getenv("ANET_API_LOGIN_ID"));
        auth.setTransactionKey(System.getenv("ANET_TRANSACTION_KEY"));
        ApiOperationBase.setMerchantAuthentication(auth);

        CreditCardType card = new CreditCardType();
        card.setCardNumber(cardNumber);
        card.setExpirationDate(expiry);
        PaymentType payment = new PaymentType();
        payment.setCreditCard(card);

        TransactionRequestType tx = new TransactionRequestType();
        tx.setTransactionType(TransactionTypeEnum.AUTH_CAPTURE_TRANSACTION.value());
        tx.setPayment(payment);
        tx.setAmount(amount);

        CreateTransactionRequest req = new CreateTransactionRequest();
        req.setTransactionRequest(tx);
        CreateTransactionController controller = new CreateTransactionController(req);
        controller.execute();
        return controller.getApiResponse();
    }
}
