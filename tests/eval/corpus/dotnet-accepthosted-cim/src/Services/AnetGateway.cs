using AuthorizeNet.Api.Contracts.V1;
using AuthorizeNet.Api.Controllers;
using AuthorizeNet.Api.Controllers.Bases;
using Microsoft.Extensions.Configuration;

namespace TeaShop.Services
{
    public class AnetGateway
    {
        private readonly IConfiguration _cfg;
        public AnetGateway(IConfiguration cfg)
        {
            _cfg = cfg;
            ApiOperationBase<ANetApiRequest, ANetApiResponse>.RunEnvironment =
                _cfg["AuthorizeNet:Environment"] == "PRODUCTION"
                    ? AuthorizeNet.Environment.PRODUCTION
                    : AuthorizeNet.Environment.SANDBOX;
            ApiOperationBase<ANetApiRequest, ANetApiResponse>.MerchantAuthentication =
                new merchantAuthenticationType
                {
                    name = _cfg["AuthorizeNet:ApiLoginId"],
                    ItemElementName = ItemChoiceType.transactionKey,
                    Item = _cfg["AuthorizeNet:TransactionKey"]
                };
        }

        // Accept Hosted: returns token for the hosted payment form
        public string GetHostedPaymentToken(decimal amount, string customerProfileId)
        {
            var settings = new settingType[]
            {
                new settingType { settingName = settingNameEnum.hostedPaymentReturnOptions.ToString(),
                    settingValue = "{\"showReceipt\": false, \"url\": \"" + _cfg["AuthorizeNet:ReturnUrl"] + "\", \"cancelUrl\": \"" + _cfg["AuthorizeNet:CancelUrl"] + "\"}" },
                new settingType { settingName = settingNameEnum.hostedPaymentCustomerOptions.ToString(),
                    settingValue = "{\"showEmail\": true, \"requiredEmail\": true, \"addPaymentProfile\": true}" },
                new settingType { settingName = settingNameEnum.hostedPaymentIFrameCommunicatorUrl.ToString(),
                    settingValue = "{\"url\": \"https://shop.example.com/iframeCommunicator.html\"}" }
            };
            var txn = new transactionRequestType
            {
                transactionType = transactionTypeEnum.authCaptureTransaction.ToString(),
                amount = amount,
                profile = customerProfileId == null ? null : new customerProfilePaymentType { customerProfileId = customerProfileId }
            };
            var request = new getHostedPaymentPageRequest { transactionRequest = txn, hostedPaymentSettings = settings };
            var controller = new getHostedPaymentPageController(request);
            controller.Execute();
            var response = controller.GetApiResponse();
            return response?.messages.resultCode == messageTypeEnum.Ok ? response.token : null;
        }

        // CIM: create a customer profile at signup
        public string CreateCustomerProfile(string email, string merchantCustomerId)
        {
            var profile = new customerProfileType { email = email, merchantCustomerId = merchantCustomerId };
            var request = new createCustomerProfileRequest { profile = profile, validationMode = validationModeEnum.none };
            var controller = new createCustomerProfileController(request);
            controller.Execute();
            return controller.GetApiResponse()?.customerProfileId;
        }

        // CIM: charge a saved card ("Buy again")
        public string ChargeSavedCard(string customerProfileId, string paymentProfileId, decimal amount)
        {
            var txn = new transactionRequestType
            {
                transactionType = transactionTypeEnum.authCaptureTransaction.ToString(),
                amount = amount,
                profile = new customerProfilePaymentType
                {
                    customerProfileId = customerProfileId,
                    paymentProfile = new paymentProfile { paymentProfileId = paymentProfileId }
                }
            };
            var controller = new createTransactionController(new createTransactionRequest { transactionRequest = txn });
            controller.Execute();
            return controller.GetApiResponse()?.transactionResponse?.transId;
        }

        // CIM: list saved cards for "My account"
        public getCustomerProfileResponse GetProfile(string customerProfileId)
        {
            var controller = new getCustomerProfileController(new getCustomerProfileRequest { customerProfileId = customerProfileId });
            controller.Execute();
            return controller.GetApiResponse();
        }

        public void DeletePaymentProfile(string customerProfileId, string paymentProfileId)
        {
            var controller = new deleteCustomerPaymentProfileController(new deleteCustomerPaymentProfileRequest
            { customerProfileId = customerProfileId, customerPaymentProfileId = paymentProfileId });
            controller.Execute();
        }

        public string Void(string transId)
        {
            var txn = new transactionRequestType { transactionType = transactionTypeEnum.voidTransaction.ToString(), refTransId = transId };
            var controller = new createTransactionController(new createTransactionRequest { transactionRequest = txn });
            controller.Execute();
            return controller.GetApiResponse()?.transactionResponse?.transId;
        }
    }
}
