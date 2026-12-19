<?php
// Relay response from Authorize.Net SIM
$code = $_POST['x_response_code'];
$md5 = $_POST['x_MD5_Hash'];
if ($code == 1) { echo "Thank you for your order " . htmlspecialchars($_POST['x_trans_id']); }
else { echo "Payment declined: " . htmlspecialchars($_POST['x_response_reason_text']); }
