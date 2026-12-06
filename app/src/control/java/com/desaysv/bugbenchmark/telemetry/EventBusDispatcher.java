package com.desaysv.bugbenchmark.telemetry;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/**
 * Topic-based in-process event dispatcher supporting dynamic subscribe/unsubscribe.
 */
public class EventBusDispatcher {
    public interface EventListener {
        void onEvent(String topic, String payload);
    }

    private final Map<String, List<EventListener>> subscribers = new HashMap<>();

    public synchronized void subscribe(String topic, EventListener listener) {
        String cleanTopic = requireTopic(topic);
        if (listener == null) {
            throw new IllegalArgumentException("listener must not be null");
        }
        subscribers.computeIfAbsent(cleanTopic, k -> new ArrayList<>()).add(listener);
    }

    public synchronized boolean unsubscribe(String topic, EventListener listener) {
        String cleanTopic = requireTopic(topic);
        if (listener == null) {
            return false;
        }
        List<EventListener> list = subscribers.get(cleanTopic);
        return list != null && list.remove(listener);
    }

    public synchronized int publish(String topic, String payload) {
        String cleanTopic = requireTopic(topic);
        List<EventListener> list = subscribers.get(cleanTopic);
        if (list == null || list.isEmpty()) {
            return 0;
        }
        List<EventListener> snapshot = new ArrayList<>(list);
        int delivered = 0;
        for (EventListener listener : snapshot) {
            listener.onEvent(cleanTopic, payload == null ? "" : payload);
            delivered++;
        }
        return delivered;
    }

    public synchronized int subscriberCount(String topic) {
        String cleanTopic = requireTopic(topic);
        List<EventListener> list = subscribers.get(cleanTopic);
        return list == null ? 0 : list.size();
    }

    private static String requireTopic(String topic) {
        if (topic == null || topic.trim().isEmpty()) {
            throw new IllegalArgumentException("topic must not be blank");
        }
        return topic.trim();
    }
}
