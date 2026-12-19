<?php
$sig = $_SERVER['HTTP_X_ANET_SIGNATURE'];
$payload = file_get_contents('php://input');
$hash = strtoupper(hash_hmac('sha512', $payload, getenv('ANET_SIGNATURE_KEY')));
$event = json_decode($payload, true);
if ($event['eventType'] == 'net.authorize.payment.authcapture.created') { mark_paid($event['payload']['id']); }
