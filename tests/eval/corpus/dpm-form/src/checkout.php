<?php
// Obviously fake eval fixture: Direct Post Method form, card fields on the merchant page.
$login = getenv('ANET_LOGIN_ID');
$amount = $_GET['amount'];
$seq = rand(1, 1000);
$ts = time();
$fp = hash_hmac('sha512', $login . '^' . $seq . '^' . $ts . '^' . $amount . '^', hex2bin(getenv('ANET_SIGNATURE_KEY')));
?>
<form method="post" action="https://test.authorize.net/gateway/transact.dll">
  <input type="hidden" name="x_login" value="<?php echo $login; ?>" />
  <input type="hidden" name="x_amount" value="<?php echo $amount; ?>" />
  <input type="hidden" name="x_fp_sequence" value="<?php echo $seq; ?>" />
  <input type="hidden" name="x_fp_timestamp" value="<?php echo $ts; ?>" />
  <input type="hidden" name="x_fp_hash" value="<?php echo $fp; ?>" />
  <input type="hidden" name="x_relay_response" value="TRUE" />
  <input type="hidden" name="x_relay_url" value="https://shop.example.com/relay.php" />
  Card: <input type="text" name="x_card_num" />
  Exp: <input type="text" name="x_exp_date" />
  CVV: <input type="text" name="x_card_code" />
  <input type="submit" value="Pay" />
</form>
