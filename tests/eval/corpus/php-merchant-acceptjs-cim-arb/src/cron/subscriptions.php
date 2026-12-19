<?php
use net\authorize\api\contract\v1 as AnetAPI;
$subscription = new AnetAPI\ARBSubscriptionType();
$interval = new AnetAPI\PaymentScheduleType\IntervalAType();
$interval->setLength(1); $interval->setUnit("months");
$request = new AnetAPI\ARBCreateSubscriptionRequest();
$request->setSubscription($subscription);
