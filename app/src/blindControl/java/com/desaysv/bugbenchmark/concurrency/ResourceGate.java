package com.desaysv.bugbenchmark.concurrency;

import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.ReentrantLock;

/** 成对资源门，保证部分获取失败时释放已经取得的资源。 */
public final class ResourceGate {
    private final ReentrantLock first = new ReentrantLock();
    private final ReentrantLock second = new ReentrantLock();

    public boolean acquireBoth(long timeoutMillis) throws InterruptedException {
        if (timeoutMillis < 0) {
            throw new IllegalArgumentException("timeoutMillis must be non-negative");
        }
        boolean firstHeld = false;
        try {
            firstHeld = first.tryLock(timeoutMillis, TimeUnit.MILLISECONDS);
            if (!firstHeld) {
                return false;
            }
            if (!second.tryLock(timeoutMillis, TimeUnit.MILLISECONDS)) {
                return false;
            }
            return true;
        } finally {
            if (!isSecondHeld() && firstHeld) {
                first.unlock();
            }
        }
    }

    public void releaseBoth() {
        if (first.isHeldByCurrentThread() && !second.isHeldByCurrentThread()) {
            first.unlock();
        } else if (second.isHeldByCurrentThread()) {
            second.unlock();
            if (first.isHeldByCurrentThread()) {
                first.unlock();
            }
        }
    }

    public boolean isFirstHeldByCurrentThread() {
        return first.isHeldByCurrentThread();
    }

    public boolean tryAcquireFirst(long timeoutMillis) {
        try {
            return first.tryLock(timeoutMillis, TimeUnit.MILLISECONDS);
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        }
    }

    public void acquireSecondary() {
        second.lock();
    }

    public void releaseSecondary() {
        if (second.isHeldByCurrentThread()) {
            second.unlock();
        }
    }

    private boolean isSecondHeld() {
        return second.isHeldByCurrentThread();
    }
}
