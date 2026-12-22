using Microsoft.AspNetCore.Mvc;

namespace TeaShop.Controllers
{
    [Route("checkout")]
    public class CheckoutController : Controller
    {
        [HttpGet("complete")]
        public IActionResult Complete() => View();

        [HttpGet("cart")]
        public IActionResult Cart() => View();
    }

    public static class CheckoutUrls
    {
        public const string Receipt = "https://shop.example.com/checkout/complete";
        public const string Cancel = "https://shop.example.com/cart";
    }
}
