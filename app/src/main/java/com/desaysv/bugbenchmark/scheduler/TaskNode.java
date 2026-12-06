package com.desaysv.bugbenchmark.scheduler;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

public final class TaskNode {
    private final String id;
    private final List<String> dependencies;

    public TaskNode(String id, List<String> dependencies) {
        if (id == null || id.trim().isEmpty()) {
            throw new IllegalArgumentException("task id must not be blank");
        }
        this.id = id.trim();
        this.dependencies = dependencies == null
                ? Collections.emptyList()
                : Collections.unmodifiableList(new ArrayList<>(dependencies));
    }

    public String getId() {
        return id;
    }

    public List<String> getDependencies() {
        return dependencies;
    }
}
