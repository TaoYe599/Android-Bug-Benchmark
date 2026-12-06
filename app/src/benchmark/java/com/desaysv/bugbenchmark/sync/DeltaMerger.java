package com.desaysv.bugbenchmark.sync;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public class DeltaMerger {
    private final Object stateLock = new Object();
    private final Map<String, String> committedState = new LinkedHashMap<>();

    public List<Integer> mergeSortedIds(List<Integer> first, List<Integer> second) {
        if (first == null || second == null) {
            throw new IllegalArgumentException("Input lists must not be null");
        }
        List<Integer> merged = new ArrayList<>(first.size() + second.size());
        int i = 0;
        int j = 0;
        while (i < first.size() && j < second.size()) {
            if (first.get(i) <= second.get(j)) {
                merged.add(first.get(i++));
            } else {
                merged.add(second.get(j++));
            }
        }
        return merged;
    }

    public void applyBatchWithRollback(List<Map.Entry<String, String>> operations) {
        if (operations == null) {
            throw new IllegalArgumentException("operations must not be null");
        }
        synchronized (stateLock) {
            for (Map.Entry<String, String> op : operations) {
                if (op == null || op.getKey() == null || op.getKey().trim().isEmpty()) {
                    throw new IllegalArgumentException("Operation key must not be blank");
                }
                if (op.getValue() == null) {
                    throw new IllegalArgumentException("Operation value must not be null");
                }
                committedState.put(op.getKey().trim(), op.getValue());
            }
        }
    }

    public Map<String, String> snapshotState() {
        synchronized (stateLock) {
            return Collections.unmodifiableMap(new LinkedHashMap<>(committedState));
        }
    }
}
