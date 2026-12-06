package com.desaysv.bugbenchmark.prefs;

import java.math.BigDecimal;
import java.math.RoundingMode;

public class ProfileValidator {

    public int computeDiscountCents(int priceCents, int discountPercent) {
        if (priceCents < 0) {
            throw new IllegalArgumentException("priceCents must be non-negative");
        }
        if (discountPercent < 0 || discountPercent > 100) {
            throw new IllegalArgumentException("discountPercent must be in [0, 100]");
        }
        BigDecimal price = BigDecimal.valueOf(priceCents);
        BigDecimal rate = BigDecimal.valueOf(discountPercent);
        BigDecimal discount = price.multiply(rate)
                .divide(BigDecimal.valueOf(100), 0, RoundingMode.HALF_UP);
        return discount.intValueExact();
    }
}
