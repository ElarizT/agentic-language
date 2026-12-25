# Invoices are wrong in six ways

Support collected these from customers. All of the code is in `billing.py`.

1. **Tax rounding.** Half a cent of tax must round up: 5% of $2.50 is $0.13, not $0.12.
2. **Usage rounding.** Metered lines have the same problem: 2.5 units at $0.05 is $0.13, not $0.12.
3. **Tax and coupons.** Tax must be charged on what is left after the coupon, not on the full subtotal.
4. **Fees.** Coupons discount services only. Lines with `kind="fee"` are never discounted.
5. **Coupon cap.** A fixed coupon can never be worth more than the services it applies to.
6. **Proration.** `prorate` assumes every month has 30 days. Use the real length of the month that `start` is in.
