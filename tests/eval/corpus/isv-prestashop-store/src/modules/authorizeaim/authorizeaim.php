<?php
if (!defined('_PS_VERSION_')) { exit; }
class AuthorizeAIM extends PaymentModule
{
    public function __construct()
    {
        $this->name = 'authorizeaim';
        $this->tab = 'payments_gateways';
        $this->version = '2.1.4';
        $this->author = 'PrestaShop';
        parent::__construct();
        $this->displayName = 'Authorize.net AIM (Advanced Integration Method)';
    }
    public function hookPaymentOptions($params) { /* x_login, x_tran_key via Configuration::get('AUTHORIZE_AIM_LOGIN_ID') */ }
}
