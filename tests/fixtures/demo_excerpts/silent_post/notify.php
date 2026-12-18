<?php
/**
 * Synthetic Silent Post receiver excerpt for detection harness only.
 * Demo material; not catalog content. No secrets.
 */
$silent_post_url = 'https://merchant.example/anet/silent-post';
// Authorize.Net Silent Post posts x_* fields to the merchant URL.
$trans_id = $_POST['x_trans_id'] ?? '';
$response_code = $_POST['x_response_code'] ?? '';
$amount = $_POST['x_amount'] ?? '';
error_log('silent post received ' . $trans_id . ' code=' . $response_code . ' amount=' . $amount);
echo 'OK';
