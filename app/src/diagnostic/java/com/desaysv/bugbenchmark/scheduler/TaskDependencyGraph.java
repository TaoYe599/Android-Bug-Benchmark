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
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-033");
        if (rootId == null || !nodes.containsKey(rootId)) {
            throw new IllegalArgumentException("Unknown root task: " + rootId);
        }
        List<String> order = new ArrayList<>();
        Set<String> visited = new HashSet<>();
        dfs(rootId, visited, order);
        return order;
    }

    private void dfs(String id, Set<String> visited, List<String> order) {
        if (visited.contains(id)) {
            return;
        }
        TaskNode node = nodes.get(id);
        if (node == null) {
            throw new IllegalArgumentException("Missing dependency node: " + id);
        }
        for (String dep : node.getDependencies()) {
            dfs(dep, visited, order);
        }
        visited.add(id);
        order.add(id);
    }
}
