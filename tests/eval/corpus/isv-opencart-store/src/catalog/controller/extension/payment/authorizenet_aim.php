<?php
class ControllerExtensionPaymentAuthorizeNetAim extends Controller {
	public function send() {
		if ($this->config->get('payment_authorizenet_aim_server') == 'live') {
			$url = 'https://secure.authorize.net/gateway/transact.dll';
		} else {
			$url = 'https://test.authorize.net/gateway/transact.dll';
		}
		$data['x_login'] = $this->config->get('payment_authorizenet_aim_login');
		$data['x_tran_key'] = $this->config->get('payment_authorizenet_aim_key');
		$data['x_type'] = 'AUTH_CAPTURE';
	}
}
