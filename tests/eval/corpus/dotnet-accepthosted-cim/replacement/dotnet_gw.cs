using System.Net.Http;
using System.Text;
namespace TeaShop.Services
{
    public class VasGateway
    {
        private readonly HttpClient _http = new HttpClient { BaseAddress = new System.Uri("https://apitest.visaacceptance.com") };
        private readonly JwtSigner _signer;
        public VasGateway(JwtSigner signer) { _signer = signer; }

        // MLE shapes: encryptedRequest and encryptedResponse. RSA-OAEP-256. Do not copy crypto samples.
        public string CreateSession(decimal amount)
        {
            var body = "{\"targetOrigins\":[\"https://shop.example.com\"],\"allowedPaymentTypes\":[\"PANENTRY\"],\"country\":\"US\",\"locale\":\"en_US\",\"data\":{\"orderInformation\":{\"amountDetails\":{\"totalAmount\":\"" + amount + "\",\"currency\":\"USD\"}}},\"completeMandate\":{\"type\":\"CAPTURE\"}}";
            var req = new HttpRequestMessage(HttpMethod.Post, "/uc/v1/sessions") { Content = new StringContent(body, Encoding.UTF8, "application/json") };
            req.Headers.Add("Authorization", "Bearer " + _signer.Sign("post", "/uc/v1/sessions", body));
            return _http.Send(req).Content.ReadAsStringAsync().Result;
        }

        public string ChargeSavedCard(string customerId, string paymentInstrumentId, decimal amount)
        {
            var body = "{\"processingInformation\":{\"capture\":true},\"paymentInformation\":{\"customer\":{\"id\":\"" + customerId + "\"},\"paymentInstrument\":{\"id\":\"" + paymentInstrumentId + "\"}},\"orderInformation\":{\"amountDetails\":{\"totalAmount\":\"" + amount + "\",\"currency\":\"USD\"}}}";
            var req = new HttpRequestMessage(HttpMethod.Post, "/pts/v2/payments") { Content = new StringContent(body, Encoding.UTF8, "application/json") };
            req.Headers.Add("Authorization", "Bearer " + _signer.Sign("post", "/pts/v2/payments", body));
            return _http.Send(req).Content.ReadAsStringAsync().Result;
        }

        public string CreateCustomer(string email)
        {
            var body = "{\"buyerInformation\":{\"email\":\"" + email + "\"}}";
            var req = new HttpRequestMessage(HttpMethod.Post, "/tms/v2/customers") { Content = new StringContent(body, Encoding.UTF8, "application/json") };
            req.Headers.Add("Authorization", "Bearer " + _signer.Sign("post", "/tms/v2/customers", body));
            return _http.Send(req).Content.ReadAsStringAsync().Result;
        }
    }
}
