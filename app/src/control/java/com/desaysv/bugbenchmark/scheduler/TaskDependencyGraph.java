package com.desaysv.bugbenchmark.scheduler;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class TaskDependencyGraph {
    private final Map<String, TaskNode> nodes = new HashMap<>();

    public void addNode(TaskNode node) {
        if (node == null) {
            throw new IllegalArgumentException("node must not be null");
        }
        nodes.put(node.getId(), node);
    }

    public List<String> resolveExecutionOrder(String rootId) {
        if (rootId == null || !nodes.containsKey(rootId)) {
            throw new IllegalArgumentException("Unknown root task: " + rootId);
        }
        List<String> order = new ArrayList<>();
        Set<String> visited = new HashSet<>();
        Set<String> activeStack = new HashSet<>();
        dfs(rootId, visited, activeStack, order);
        return order;
    }

    private void dfs(String id, Set<String> visited, Set<String> activeStack, List<String> order) {
        if (activeStack.contains(id)) {
            throw new IllegalStateException("Cyclic task dependency detected at: " + id);
        }
        if (visited.contains(id)) {
            return;
        }
        TaskNode node = nodes.get(id);
        if (node == null) {
            throw new IllegalArgumentException("Missing dependency node: " + id);
        }
        activeStack.add(id);
        for (String dep : node.getDependencies()) {
            dfs(dep, visited, activeStack, order);
        }
        activeStack.remove(id);
        visited.add(id);
        order.add(id);
    }
}
