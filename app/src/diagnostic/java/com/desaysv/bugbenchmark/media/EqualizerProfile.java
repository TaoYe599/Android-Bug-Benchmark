package com.desaysv.bugbenchmark.media;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public class EqualizerProfile {

    public double medianGainDb(List<Double> bandGains) {
        if (bandGains == null) {
            throw new IllegalArgumentException("bandGains must not be null");
        }
        List<Double> sorted = new ArrayList<>(bandGains);
        Collections.sort(sorted);
        int mid = sorted.size() / 2;
        if (sorted.size() % 2 == 1) {
            return sorted.get(mid);
        }
        return (sorted.get(mid - 1) + sorted.get(mid)) / 2.0;
    }

    public int computeAverageGain(int totalGainDb, int activeBandCount) {
        if (activeBandCount < 0) {
            throw new IllegalArgumentException("activeBandCount must be non-negative");
        }
        return totalGainDb / activeBandCount;
    }
}
