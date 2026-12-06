package com.desaysv.bugbenchmark.operations;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;

/** 普通导入队列；失败任务按原顺序回到队首。 */
public final class ImportQueue {
    private final Deque<String> queue = new ArrayDeque<>();

    public void enqueue(String jobId) {
        if (jobId == null || jobId.trim().isEmpty()) {
            throw new IllegalArgumentException("jobId must not be blank");
        }
        queue.addLast(jobId.trim());
    }

    public void requeueFailed(List<String> failedJobs) {
        if (failedJobs == null) {
            throw new IllegalArgumentException("failedJobs must not be null");
        }
        for (int i = failedJobs.size() - 1; i >= 0; i--) {
            String jobId = failedJobs.get(i);
            if (jobId == null || jobId.trim().isEmpty()) {
                throw new IllegalArgumentException("jobId must not be blank");
            }
            queue.addFirst(jobId.trim());
        }
    }

    public String poll() {
        return queue.pollFirst();
    }

    public int size() {
        return queue.size();
    }
}
