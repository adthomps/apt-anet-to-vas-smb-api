<?php
/**
 * Plugin Name: WooCommerce Authorize.Net Gateway
 * Plugin URI: http://www.woocommerce.com/products/authorize-net-cim/
 * Description: Accept credit cards and eChecks in WooCommerce with Authorize.Net, Accept.js, and Customer Information Manager
 * Author: SkyVerge
 * Version: 3.10.2
 * WC requires at least: 3.9.4
 * Woo: 18598:8b61524fe53add7fdd1a8d1b00b9327d
 */
defined( 'ABSPATH' ) or exit;
class WC_Authorize_Net_CIM_Loader {
    public function init_plugin() {
        require_once( plugin_dir_path( __FILE__ ) . 'class-wc-authorize-net-cim.php' );
        wc_authorize_net_cim();
    }
}
