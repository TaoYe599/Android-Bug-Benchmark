package com.desaysv.bugbenchmark.scheduler;

import java.util.PriorityQueue;

public class PriorityWorkQueue {
    private final PriorityQueue<Integer> queue = new PriorityQueue<>();

    public synchronized void offer(int priority) {
        queue.offer(priority);
    }

    public synchronized Integer poll() {
        return queue.poll();
    }

    public synchronized Integer peek() {
        return queue.peek();
    }

    public synchronized int size() {
        return queue.size();
    }
}
