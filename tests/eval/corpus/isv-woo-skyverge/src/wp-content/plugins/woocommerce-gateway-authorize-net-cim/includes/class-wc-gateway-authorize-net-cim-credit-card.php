<?php
defined( 'ABSPATH' ) or exit;
use SkyVerge\WooCommerce\PluginFramework\v5_10_12 as Framework;
class WC_Gateway_Authorize_Net_CIM_Credit_Card extends WC_Gateway_Authorize_Net_CIM {
    public function __construct() {
        parent::__construct(
            WC_Authorize_Net_CIM::CREDIT_CARD_GATEWAY_ID, // 'authorize_net_cim_credit_card'
            wc_authorize_net_cim(),
            array(
                'method_title' => __( 'Authorize.Net Credit Card', 'woocommerce-gateway-authorize-net-cim' ),
                'supports' => array( self::FEATURE_TOKENIZATION, self::FEATURE_ADD_PAYMENT_METHOD, 'subscriptions' ),
            )
        );
    }
    public function get_api() {
        return new WC_Authorize_Net_CIM_API( $this->get_id(), $this->get_environment(), $this->get_api_login_id(), $this->get_api_transaction_key() );
    }
    public function enqueue_scripts() {
        wp_enqueue_script( 'wc-authorize-net-accept-js', 'https://js.authorize.net/v1/Accept.js' );
    }
}
