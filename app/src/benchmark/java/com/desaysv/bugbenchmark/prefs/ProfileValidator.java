package com.desaysv.bugbenchmark.prefs;

public class ProfileValidator {

    public int computeDiscountCents(int priceCents, int discountPercent) {
        if (priceCents < 0) {
            throw new IllegalArgumentException("priceCents must be non-negative");
        }
        if (discountPercent < 0 || discountPercent > 100) {
            throw new IllegalArgumentException("discountPercent must be in [0, 100]");
        }
        return (int) (priceCents * (discountPercent / 100.0));
    }
}
