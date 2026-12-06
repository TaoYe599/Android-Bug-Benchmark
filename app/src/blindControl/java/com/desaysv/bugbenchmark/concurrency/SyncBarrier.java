package com.desaysv.bugbenchmark.concurrency;

import java.util.concurrent.BrokenBarrierException;
import java.util.concurrent.CyclicBarrier;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** 可在一轮超时后继续使用的双人同步屏障。 */
public final class SyncBarrier {
    private final CyclicBarrier barrier = new CyclicBarrier(2);

    public int awaitTurn(long timeoutMillis) throws InterruptedException, TimeoutException, BrokenBarrierException {
        if (timeoutMillis < 0) {
            throw new IllegalArgumentException("timeoutMillis must be non-negative");
        }
        try {
            return barrier.await(timeoutMillis, TimeUnit.MILLISECONDS);
        } catch (TimeoutException e) {
            barrier.reset();
            throw e;
        }
    }
}
