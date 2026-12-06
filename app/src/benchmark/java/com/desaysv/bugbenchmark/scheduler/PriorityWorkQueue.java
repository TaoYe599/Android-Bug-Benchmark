package com.desaysv.bugbenchmark.scheduler;

import java.util.PriorityQueue;

public class PriorityWorkQueue {
    private final PriorityQueue<Integer> queue = new PriorityQueue<>();

    public void offer(int priority) {
        queue.offer(priority);
    }

    public Integer poll() {
        return queue.poll();
    }

    public Integer peek() {
        return queue.peek();
    }

    public int size() {
        return queue.size();
    }
}
