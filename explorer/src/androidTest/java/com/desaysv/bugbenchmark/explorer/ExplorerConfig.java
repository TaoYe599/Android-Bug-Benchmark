package com.desaysv.bugbenchmark.explorer;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.regex.PatternSyntaxException;

/** Strict, target-independent configuration. No benchmark-specific fields are accepted. */
public final class ExplorerConfig {
    public static final int MAX_CONFIG_CHARS = 32_768;
    private static final Set<String> ALLOWED = Set.of(
            "package_prefixes", "target_package", "method_patterns", "seed", "max_calls", "max_depth",
            "budget_seconds", "safe_mode", "max_events");
    private static final List<String> FORBIDDEN = List.of(
            "truth", "ground", "defect", "answer", "verification", "oracle", "expected");

    public final List<String> packagePrefixes;
    public final List<Pattern> methodPatterns;
    public final long seed;
    public final int maxCalls;
    public final int maxDepth;
    public final double budgetSeconds;
    public final boolean safeMode;
    public final int maxEvents;

    private ExplorerConfig(List<String> prefixes, List<Pattern> patterns, long seed,
                           int maxCalls, int maxDepth, double budgetSeconds, boolean safeMode,
                           int maxEvents) {
        this.packagePrefixes = Collections.unmodifiableList(prefixes);
        this.methodPatterns = Collections.unmodifiableList(patterns);
        this.seed = seed;
        this.maxCalls = maxCalls;
        this.maxDepth = maxDepth;
        this.budgetSeconds = budgetSeconds;
        this.safeMode = safeMode;
        this.maxEvents = maxEvents;
    }

    public static ExplorerConfig parse(String text) throws org.json.JSONException {
        if (text == null || text.isEmpty() || text.length() > MAX_CONFIG_CHARS) {
            throw new IllegalArgumentException("Configuration is empty or exceeds 32768 characters.");
        }
        JSONObject root = new JSONObject(text);
        rejectKeys(root, "config");
        Set<String> keys = new HashSet<>();
        root.keys().forEachRemaining(keys::add);
        Set<String> unknown = new HashSet<>(keys);
        unknown.removeAll(ALLOWED);
        if (!unknown.isEmpty()) {
            throw new IllegalArgumentException("Unknown configuration keys: " + unknown);
        }
        List<String> prefixes = stringArray(root, "package_prefixes", true, 64, 200);
        for (String prefix : prefixes) {
            if (!prefix.matches("[A-Za-z_$][A-Za-z0-9_$]*(\\.[A-Za-z_$][A-Za-z0-9_$]*)*")) {
                throw new IllegalArgumentException("Invalid package prefix: " + prefix);
            }
        }
        List<Pattern> patterns = new ArrayList<>();
        for (String expression : stringArray(root, "method_patterns", false, 64, 200)) {
            try {
                patterns.add(Pattern.compile(expression));
            } catch (PatternSyntaxException exc) {
                throw new IllegalArgumentException("Invalid method pattern: " + expression, exc);
            }
        }
        Object seedValue = root.opt("seed");
        if (seedValue != null && !(seedValue instanceof Integer) && !(seedValue instanceof Long)) {
            throw new IllegalArgumentException("seed must be an integer.");
        }
        long seed = seedValue == null ? 0L : ((Number) seedValue).longValue();
        int maxCalls = integer(root, "max_calls", 100);
        int maxDepth = integer(root, "max_depth", 1);
        int maxEvents = integer(root, "max_events", 50_000);
        Object budgetValue = root.opt("budget_seconds");
        if (budgetValue != null && !(budgetValue instanceof Number)) {
            throw new IllegalArgumentException("budget_seconds must be numeric.");
        }
        double budgetSeconds = budgetValue == null ? 60.0D : ((Number) budgetValue).doubleValue();
        if (maxCalls < 1 || maxCalls > 100_000_000 || maxDepth < 1 || maxDepth > 16
                || maxEvents < 1 || maxEvents > 1_000_000
                || !Double.isFinite(budgetSeconds) || budgetSeconds < 0.1D
                || budgetSeconds > 86_400.0D) {
            throw new IllegalArgumentException("Configuration numeric limit is invalid.");
        }
        Object safeValue = root.opt("safe_mode");
        if (safeValue != null && !(safeValue instanceof Boolean)) {
            throw new IllegalArgumentException("safe_mode must be boolean.");
        }
        return new ExplorerConfig(prefixes, patterns, seed, maxCalls, maxDepth,
                budgetSeconds, safeValue == null || (Boolean) safeValue, maxEvents);
    }

    private static int integer(JSONObject root, String key, int defaultValue) {
        Object value = root.opt(key);
        if (value == null) return defaultValue;
        if (!(value instanceof Integer) && !(value instanceof Long)) {
            throw new IllegalArgumentException(key + " must be an integer.");
        }
        long number = ((Number) value).longValue();
        if (number < Integer.MIN_VALUE || number > Integer.MAX_VALUE) {
            throw new IllegalArgumentException(key + " is outside integer range.");
        }
        return (int) number;
    }

    private static List<String> stringArray(JSONObject root, String key, boolean required,
                                            int maxItems, int maxLength) throws org.json.JSONException {
        JSONArray array = root.optJSONArray(key);
        if (array == null) {
            if (required) throw new IllegalArgumentException(key + " must be a non-empty array.");
            return Collections.emptyList();
        }
        if (required && array.length() == 0 || array.length() > maxItems) {
            throw new IllegalArgumentException(key + " has an invalid item count.");
        }
        List<String> result = new ArrayList<>();
        for (int i = 0; i < array.length(); i++) {
            Object item = array.get(i);
            if (!(item instanceof String) || ((String) item).isEmpty()
                    || ((String) item).length() > maxLength) {
                throw new IllegalArgumentException(key + " contains an invalid string.");
            }
            String value = (String) item;
            rejectValue(value, key + "[" + i + "]");
            if (!result.contains(value)) result.add(value);
        }
        return result;
    }

    private static void rejectKeys(JSONObject object, String path) throws org.json.JSONException {
        Set<String> keys = new HashSet<>();
        object.keys().forEachRemaining(keys::add);
        for (String key : keys) {
            rejectValue(key, path + "." + key);
            Object value = object.opt(key);
            if (value instanceof JSONObject) rejectKeys((JSONObject) value, path + "." + key);
            if (value instanceof JSONArray) rejectArrayValues((JSONArray) value, path + "." + key);
        }
    }

    private static void rejectArrayValues(JSONArray array, String path) throws org.json.JSONException {
        for (int i = 0; i < array.length(); i++) {
            Object value = array.get(i);
            if (value instanceof JSONObject) rejectKeys((JSONObject) value, path + "[" + i + "]");
            if (value instanceof JSONArray) rejectArrayValues((JSONArray) value, path + "[" + i + "]");
            if (value instanceof String) rejectValue((String) value, path + "[" + i + "]");
        }
    }

    private static void rejectValue(String value, String path) {
        String normalized = value.toLowerCase().replace("-", "").replace("_", "");
        for (String token : FORBIDDEN) {
            if (normalized.contains(token)) {
                throw new IllegalArgumentException("Forbidden answer/validation field at " + path);
            }
        }
    }
}
