package com.desaysv.bugbenchmark.concurrency;

import java.util.concurrent.atomic.AtomicBoolean;

/** 同一工作只允许一个执行者领取，并且无论成功或失败都会进入终态。 */
public final class WorkClaim {
    private final AtomicBoolean claimed = new AtomicBoolean();
    private final AtomicBoolean finished = new AtomicBoolean();

    public boolean execute(Runnable work) {
        if (work == null) {
            throw new IllegalArgumentException("work must not be null");
        }
        if (!claimed.compareAndSet(false, true)) {
            return false;
        }
        try {
            work.run();
            return true;
        } finally {
            finished.set(true);
        }
    }

    public boolean isFinished() {
        return finished.get();
    }
}
