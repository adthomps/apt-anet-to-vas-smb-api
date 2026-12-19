<?php
// Simple hosted payment form using Authorize.Net SIM
$loginID = getenv('ANET_LOGIN_ID');
$transactionKey = getenv('ANET_TRANSACTION_KEY');
$amount = $_POST['amount'];
$sequence = rand(1, 1000);
$timeStamp = time();
$fingerprint = hash_hmac("md5", $loginID . "^" . $sequence . "^" . $timeStamp . "^" . $amount . "^", $transactionKey);
?>
<form method="post" action="https://secure.authorize.net/gateway/transact.dll">
<input type="hidden" name="x_login" value="<?php echo $loginID; ?>" />
<input type="hidden" name="x_amount" value="<?php echo $amount; ?>" />
<input type="hidden" name="x_fp_sequence" value="<?php echo $sequence; ?>" />
<input type="hidden" name="x_fp_timestamp" value="<?php echo $timeStamp; ?>" />
<input type="hidden" name="x_fp_hash" value="<?php echo $fingerprint; ?>" />
<input type="hidden" name="x_show_form" value="PAYMENT_FORM" />
<input type="hidden" name="x_relay_response" value="TRUE" />
<input type="hidden" name="x_relay_url" value="https://shop.example.com/relay.php" />
<input type="submit" value="Pay now" />
</form>
