package com.desaysv.bugbenchmark.operations;

/** 只重试暂时失败，永久失败立即返回给调用方。 */
public final class RetryDispatcher {
    public interface Operation {
        void run();
    }

    public static final class TransientFailure extends RuntimeException {
        public TransientFailure(String message) {
            super(message);
        }
    }

    public static final class PermanentFailure extends RuntimeException {
        public PermanentFailure(String message) {
            super(message);
        }
    }

    public int runUntilTransientClears(Operation operation, int maxAttempts) {
        if (operation == null || maxAttempts <= 0) {
            throw new IllegalArgumentException("operation and positive maxAttempts are required");
        }
        for (int attempt = 1; attempt <= maxAttempts; attempt++) {
            try {
                operation.run();
                return attempt;
            } catch (RuntimeException ignored) {
                if (attempt == maxAttempts) {
                    throw ignored;
                }
            }
        }
        throw new IllegalStateException("unreachable retry state");
    }
}
