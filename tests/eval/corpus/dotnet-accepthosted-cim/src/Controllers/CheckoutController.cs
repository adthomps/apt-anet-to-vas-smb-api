using Microsoft.AspNetCore.Mvc;
using TeaShop.Services;

namespace TeaShop.Controllers
{
    [Route("checkout")]
    public class CheckoutController : Controller
    {
        private readonly AnetGateway _gw;
        public CheckoutController(AnetGateway gw) { _gw = gw; }

        [HttpGet("pay")]
        public IActionResult Pay(decimal total, string profileId)
        {
            ViewBag.Token = _gw.GetHostedPaymentToken(total, profileId);
            ViewBag.FormUrl = "https://test.authorize.net/payment/payment";
            return View();
        }

        [HttpPost("buy-again")]
        public IActionResult BuyAgain(string profileId, string paymentProfileId, decimal total)
            => Json(new { transId = _gw.ChargeSavedCard(profileId, paymentProfileId, total) });

        [HttpGet("complete")]
        public IActionResult Complete() => View();
    }
}
