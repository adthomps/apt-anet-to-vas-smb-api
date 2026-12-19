using System.Net.Http;
using System.Text;
namespace TeaShop.Services
{
    public class VasGateway
    {
        private readonly HttpClient _http = new HttpClient { BaseAddress = new System.Uri("https://apitest.visaacceptance.com") };
        private readonly JwtSigner _signer;
        public VasGateway(JwtSigner signer) { _signer = signer; }

        public string CreateSession(decimal amount)
        {
            var body = "{\"targetOrigins\":[\"https://shop.example.com\"],\"allowedPaymentTypes\":[\"PANENTRY\"],\"country\":\"US\",\"locale\":\"en_US\",\"data\":{\"orderInformation\":{\"amountDetails\":{\"totalAmount\":\"" + amount + "\",\"currency\":\"USD\"}}}}";
            var req = new HttpRequestMessage(HttpMethod.Post, "/uc/v1/sessions") { Content = new StringContent(body, Encoding.UTF8, "application/json") };
            req.Headers.Add("Authorization", "Bearer " + _signer.Sign("post", "/uc/v1/sessions", body));
            return _http.Send(req).Content.ReadAsStringAsync().Result;
        }
    }
}
