package com.desaysv.bugbenchmark.scheduler;

import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.function.Consumer;

public class BatchExecutor {
    private final ConcurrentLinkedQueue<Runnable> queue = new ConcurrentLinkedQueue<>();

    public static class AsyncJobHandle {
        private final Object lock = new Object();
        private boolean finished = false;
        private String result;
        private Consumer<String> listener;

        public void complete(String value) {
            Consumer<String> toNotify;
            synchronized (lock) {
                finished = true;
                result = value;
                toNotify = listener;
            }
            if (toNotify != null) {
                toNotify.accept(value);
            }
        }

        public void setListener(Consumer<String> listener) {
            if (listener == null) {
                throw new IllegalArgumentException("listener must not be null");
            }
            boolean alreadyFinished;
            String value;
            synchronized (lock) {
                this.listener = listener;
                alreadyFinished = finished;
                value = result;
            }
            if (alreadyFinished) {
                listener.accept(value);
            }
        }
    }

    public void enqueue(Runnable work) {
        if (work == null) {
            throw new IllegalArgumentException("work must not be null");
        }
        queue.offer(work);
    }

    public int drainWithBudget(long maxMillis) {
        if (maxMillis < 0) {
            throw new IllegalArgumentException("maxMillis must be non-negative");
        }
        long start = System.currentTimeMillis();
        int executed = 0;
        while (!queue.isEmpty()) {
            long elapsed = System.currentTimeMillis() - start;
            if (elapsed >= maxMillis) {
                break;
            }
            Runnable job = queue.poll();
            if (job == null) {
                break;
            }
            job.run();
            executed++;
        }
        return executed;
    }

    public AsyncJobHandle submitWithCallback(Callable<String> task) {
        if (task == null) {
            throw new IllegalArgumentException("task must not be null");
        }
        AsyncJobHandle handle = new AsyncJobHandle();
        ExecutorService exec = Executors.newSingleThreadExecutor();
        exec.submit(() -> {
            try {
                handle.complete(task.call());
            } catch (Exception e) {
                handle.complete("ERROR:" + e.getClass().getSimpleName());
            } finally {
                exec.shutdown();
            }
        });
        return handle;
    }

    public String runIsolatedJob(Callable<String> task) throws ExecutionException, InterruptedException {
        if (task == null) {
            throw new IllegalArgumentException("task must not be null");
        }
        ExecutorService exec = Executors.newSingleThreadExecutor();
        try {
            Future<String> future = exec.submit(task);
            return future.get();
        } finally {
            exec.shutdown();
        }
    }
}
