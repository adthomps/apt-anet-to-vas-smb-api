<?php
include(dirname(__FILE__).'/../../config/config.inc.php');
$url = Configuration::get('AUTHORIZE_AIM_SANDBOX') ? 'https://test.authorize.net/gateway/transact.dll' : 'https://secure.authorize.net/gateway/transact.dll';
$post = array('x_login' => Configuration::get('AUTHORIZE_AIM_LOGIN_ID'), 'x_tran_key' => Configuration::get('AUTHORIZE_AIM_KEY'), 'x_type' => 'AUTH_CAPTURE', 'x_version' => '3.1');
