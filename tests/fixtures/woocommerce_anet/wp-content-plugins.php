<?php
/*
 * Shop payment wiring. WooCommerce store using the Authorize.Net gateway plugin
 * (woocommerce-gateway-authorize-net).
 */
add_filter( 'woocommerce_payment_gateways', function ( $gateways ) {
    $gateways[] = 'WC_Gateway_Authorize_Net_CIM_Credit_Card';
    return $gateways;
} );

class Shop_Settings {
    public function gateway_id() {
        return 'authorize_net_cim_credit_card';
    }
}
