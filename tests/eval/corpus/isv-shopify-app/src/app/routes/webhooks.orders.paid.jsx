import { authenticate } from "../shopify.server";
// Reconcile paid orders against the merchant's gateway. Many of our merchants still use the
// Authorize.Net gateway configured in Shopify admin (Settings > Payments > third-party providers).
export const action = async ({ request }) => {
  const { payload, shop } = await authenticate.webhook(request);
  for (const tx of payload.transactions || []) {
    if (tx.gateway === "authorize_net") {
      await recordSettlement(shop, tx.authorization, tx.amount, "authorize_net");
    }
  }
  return new Response();
};
