package com.desaysv.bugbenchmark.explorer;

import android.os.SystemClock;

import java.io.BufferedWriter;
import java.io.File;
import java.lang.reflect.Array;
import java.lang.reflect.Constructor;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.math.BigDecimal;
import java.math.BigInteger;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Random;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import org.json.JSONArray;
import org.json.JSONObject;

/** Budgeted generic calls. Observations are candidates, never truth verdicts. */
public final class RuntimeExplorer {
    private static final long CALL_TIMEOUT_MILLIS = 750;
    private static final int MAX_PARAMETERS = 8;
    private static final Set<Class<?>> WRAPPERS = Set.of(
            Boolean.class, Byte.class, Short.class, Integer.class, Long.class,
            Float.class, Double.class, Character.class);

    public static final class Stats {
        public int calls;
        public int completed;
        public int exceptions;
        public int timeouts;
        public int skipped;
        public int eventsLogged;
        public int eventsTruncated;
        public long eventsTotal;
        public boolean aborted;
        public String stopReason = "BUDGET_REACHED";
    }

    private final ExplorerConfig config;
    private final Random random;
    private final long startNanos;
    private final long deadlineNanos;
    private final BufferedWriter writer;
    private final Stats stats = new Stats();
    private final List<JSONObject> eventSample = new ArrayList<>();
    private ExecutorService executor = newExecutor();

    public RuntimeExplorer(ExplorerConfig config, long seed, long startNanos,
                           long deadlineNanos, BufferedWriter writer) {
        this.config = config;
        this.random = new Random(seed);
        this.startNanos = startNanos;
        this.deadlineNanos = deadlineNanos;
        this.writer = writer;
    }

    private ExecutorService newExecutor() {
        return Executors.newSingleThreadExecutor(runnable -> {
            Thread thread = new Thread(runnable, "reference-explorer-call");
            thread.setDaemon(true);
            return thread;
        });
    }

    public Stats run(List<DexInventory.Entry> entries) throws Exception {
        List<DexInventory.Entry> order = new ArrayList<>(entries);
        try {
            while (hasBudget()) {
                order.sort(Comparator.comparing(entry -> entry.clazz.getName()));
                // Sorting before shuffling makes each pass independent of DexFile enumeration order.
                Collections.shuffle(order, random);
                for (DexInventory.Entry entry : order) {
                    if (!hasBudget()) break;
                    exploreClass(entry);
                }
            }
            if (stats.calls >= config.maxCalls) stats.stopReason = "CALL_LIMIT_REACHED";
            else if (stats.aborted) stats.stopReason = "TARGET_CALL_TIMEOUT";
            else if (stats.calls == 0) stats.stopReason = "NO_EXECUTABLE_CANDIDATES";
            else stats.stopReason = "BUDGET_REACHED";
        } finally {
            flushEvents();
            if (stats.timeouts > 0) executor.shutdownNow();
            else executor.shutdown();
        }
        return stats;
    }

    private void exploreClass(DexInventory.Entry entry) throws Exception {
        Class<?> clazz = entry.clazz;
        if (clazz.isInterface() || clazz.isAnnotation() || clazz.isEnum() || clazz.isArray()) {
            stats.skipped++;
            return;
        }
        List<Executable> executable = new ArrayList<>();
        for (Method method : entry.methods) executable.add(new Executable(method));
        for (Constructor<?> constructor : entry.constructors) executable.add(new Executable(constructor));
        if (executable.isEmpty()) {
            stats.skipped++;
            return;
        }
        Collections.shuffle(executable, random);
        Object instance = null;
        boolean instanceRequired = executable.stream().anyMatch(item -> !item.isStatic && !item.isConstructor);
        if (instanceRequired) {
            Constructor<?> constructor = null;
            for (Constructor<?> candidate : entry.constructors) {
                if (canConstruct(candidate.getParameterTypes())) {
                    constructor = candidate;
                    break;
                }
            }
            if (constructor == null) {
                recordSkip(entry, "", "NO_GENERIC_CONSTRUCTOR");
                // Static methods remain independently executable.
            } else {
                Object[] arguments = arguments(constructor.getParameterTypes(), 0);
                InvocationOutcome outcome = invoke(entry, new Executable(constructor), null, arguments, 0);
                if (outcome.value instanceof Throwable || outcome.value == null) {
                    recordSkip(entry, "", "CONSTRUCTION_FAILED");
                    // Do not use a partially constructed target after an exception/timeout.
                } else {
                    instance = outcome.value;
                }
            }
        }
        for (Executable method : executable) {
            if (!hasBudget()) break;
            if (!method.isStatic && !method.isConstructor && instance == null) continue;
            Object target = method.isStatic ? null : instance;
            int depth = method.isConstructor ? 1 : config.maxDepth;
            for (int step = 0; step < depth && hasBudget(); step++) {
                Class<?>[] parameters = method.parameterTypes;
                if (!canConstruct(parameters)) {
                    recordSkip(entry, method.name, "UNSUPPORTED_PARAMETER_TYPE");
                    break;
                }
                Object[] arguments = arguments(parameters, step);
                InvocationOutcome outcome = invoke(entry, method, target, arguments, step);
                if (outcome.value instanceof Throwable) break;
            }
        }
    }

    private InvocationOutcome invoke(DexInventory.Entry entry, Executable method, Object target,
                                     Object[] arguments, int sequenceIndex) throws Exception {
        stats.calls++;
        long callStart = SystemClock.elapsedRealtimeNanos();
        Callable<Object> task = () -> {
            try {
                return method.isConstructor
                        ? ((Constructor<?>) method.member).newInstance(arguments)
                        : ((Method) method.member).invoke(target, arguments);
            } catch (InvocationTargetException exc) {
                return exc.getCause() == null ? exc : exc.getCause();
            }
        };
        Future<Object> future = executor.submit(task);
        Object value;
        String outcome;
        String errorType = "";
        String errorMessage = "";
        String stackTrace = "";
        try {
            long remainingMillis = Math.max(1L, TimeUnit.NANOSECONDS.toMillis(deadlineNanos - SystemClock.elapsedRealtimeNanos()));
            value = future.get(Math.min(CALL_TIMEOUT_MILLIS, remainingMillis), TimeUnit.MILLISECONDS);
            if (value instanceof Throwable) {
                Throwable error = (Throwable) value;
                outcome = "EXCEPTION";
                errorType = error.getClass().getName();
                errorMessage = bounded(error.getMessage(), 2_000);
                stackTrace = bounded(stackTrace(error), 2_000);
                stats.exceptions++;
            } else {
                outcome = "RETURNED";
                stats.completed++;
            }
        } catch (TimeoutException exc) {
            future.cancel(true);
            executor.shutdownNow();
            try {
                if (!executor.awaitTermination(2, TimeUnit.SECONDS)) {
                    stats.aborted = true;
                }
            } catch (InterruptedException interrupted) {
                stats.aborted = true;
                Thread.currentThread().interrupt();
            }
            if (!stats.aborted) {
                executor = newExecutor();
            }
            value = new TimeoutException("Call exceeded per-call timeout or remaining budget.");
            outcome = "TIMEOUT";
            errorType = TimeoutException.class.getName();
            errorMessage = bounded(exc.getMessage(), 2_000);
            stats.timeouts++;
        } catch (ExecutionException exc) {
            Throwable error = exc.getCause() == null ? exc : exc.getCause();
            value = error;
            outcome = "EXCEPTION";
            errorType = error.getClass().getName();
            errorMessage = bounded(error.getMessage(), 2_000);
            stackTrace = bounded(stackTrace(error), 2_000);
            stats.exceptions++;
        } catch (InterruptedException exc) {
            Thread.currentThread().interrupt();
            future.cancel(true);
            value = exc;
            outcome = "TIMEOUT";
            errorType = InterruptedException.class.getName();
            stats.timeouts++;
        }
        long elapsedMillis = TimeUnit.NANOSECONDS.toMillis(callStart - startNanos);
        JSONObject record = new JSONObject();
        record.put("evidence_kind", "RUNTIME");
        record.put("sequence_index", sequenceIndex);
        record.put("sequence_kind", sequenceIndex == 0 ? "SINGLE_CALL" : "SHORT_SEQUENCE");
        record.put("call_index", stats.calls);
        record.put("elapsed_ms", elapsedMillis);
        record.put("call_elapsed_ms", TimeUnit.NANOSECONDS.toMillis(SystemClock.elapsedRealtimeNanos() - callStart));
        record.put("target_class", entry.clazz.getName());
        record.put("target_method", method.name);
        record.put("descriptor", method.name + ":" + DexInventory.descriptor(method.parameterTypes,
                method.isConstructor ? Void.TYPE : method.returnType));
        record.put("outcome", outcome);
        record.put("return_type", method.isConstructor ? entry.clazz.getName()
                : method.returnType.getName());
        record.put("return_value", describe(value));
        record.put("exception_type", errorType);
        record.put("message", errorMessage);
        record.put("stack_trace", stackTrace);
        record.put("timeout", value instanceof TimeoutException);
        record.put("candidate", value instanceof Throwable);
        record.put("verdict", "UNASSESSED");
        JSONArray argumentRecords = new JSONArray();
        for (Object argument : arguments) argumentRecords.put(describe(argument));
        record.put("arguments", argumentRecords);
        writeEvent(record);
        return new InvocationOutcome(value);
    }

    private boolean hasBudget() {
        return !stats.aborted && stats.calls < config.maxCalls && SystemClock.elapsedRealtimeNanos() < deadlineNanos;
    }

    private boolean canConstruct(Class<?>[] types) {
        if (types.length > MAX_PARAMETERS) return false;
        for (Class<?> type : types) if (!supported(type, new HashSet<>())) return false;
        return true;
    }

    private boolean supported(Class<?> type, Set<Class<?>> visiting) {
        if (type == String.class || type == CharSequence.class || type == Object.class
                || type.isPrimitive() || WRAPPERS.contains(type) || type == BigDecimal.class
                || type == BigInteger.class || type == Date.class || type == UUID.class
                || type == List.class || type == Collection.class || type == Map.class
                || type == ArrayList.class || type == HashMap.class) return true;
        if (type.isArray()) return supported(type.getComponentType(), visiting);
        if (!visiting.add(type)) return false;
        boolean result = false;
        if (config.safeMode && !DexInventory.matchesPrefix(type.getName(), config.packagePrefixes)) {
            return false;
        }
        if (type.isEnum()) return true;
        try {
            for (Constructor<?> constructor : type.getDeclaredConstructors()) {
                if (Modifier.isPublic(constructor.getModifiers()) && constructor.getParameterTypes().length == 0) {
                    result = true;
                    break;
                }
            }
        } catch (LinkageError | SecurityException ignored) {
            result = false;
        }
        visiting.remove(type);
        return result;
    }

    private Object[] arguments(Class<?>[] types, int step) throws Exception {
        Object[] values = new Object[types.length];
        for (int i = 0; i < types.length; i++) values[i] = value(types[i], step);
        return values;
    }

    private Object value(Class<?> type, int step) throws Exception {
        if (type == String.class || type == CharSequence.class) {
            String[] samples = {"", "0", "reference", "null", "[]"};
            return samples[random.nextInt(samples.length)];
        }
        if (type == Object.class) return step == 0 ? null : "reference";
        if (type == Boolean.class || type == Boolean.TYPE) return random.nextBoolean();
        if (type == Byte.class || type == Byte.TYPE) return (byte) random.nextInt();
        if (type == Short.class || type == Short.TYPE) return (short) random.nextInt();
        if (type == Integer.class || type == Integer.TYPE) return random.nextInt();
        if (type == Long.class || type == Long.TYPE) return random.nextLong();
        if (type == Float.class || type == Float.TYPE) return (float) random.nextInt(-100, 101);
        if (type == Double.class || type == Double.TYPE) return random.nextInt(-100, 101) / 10.0D;
        if (type == Character.class || type == Character.TYPE) return (char) ('a' + random.nextInt(26));
        if (type == BigDecimal.class) return BigDecimal.valueOf(random.nextInt(-100, 101));
        if (type == BigInteger.class) return BigInteger.valueOf(random.nextInt(-100, 101));
        if (type == Date.class) return new Date(random.nextInt(1_000_000));
        if (type == UUID.class) return new UUID(random.nextLong(), random.nextLong());
        if (type == List.class || type == Collection.class || type == ArrayList.class) {
            return step % 2 == 0 ? new ArrayList<>() : new ArrayList<>(Collections.singletonList("reference"));
        }
        if (type == Map.class || type == HashMap.class) return new HashMap<>();
        if (type.isArray()) {
            Object array = Array.newInstance(type.getComponentType(), random.nextInt(3));
            for (int i = 0; i < Array.getLength(array); i++) Array.set(array, i, value(type.getComponentType(), step));
            return array;
        }
        if (type.isEnum()) {
            Object[] constants = type.getEnumConstants();
            return constants[random.nextInt(constants.length)];
        }
        for (Constructor<?> constructor : type.getDeclaredConstructors()) {
            if (Modifier.isPublic(constructor.getModifiers()) && constructor.getParameterTypes().length == 0) {
                return constructor.newInstance();
            }
        }
        throw new IllegalArgumentException("No generic value for " + type.getName());
    }

    /** Safe mode excludes platform services, I/O, process control and dangerous return/parameter types. */
    public static boolean isSafeCandidate(ExplorerConfig config, int modifiers, Class<?> result,
                                          Class<?>[] parameters) {
        if (!config.safeMode) return true;
        if (Modifier.isNative(modifiers)) return false;
        if (!safeType(result) || !safeType(Void.TYPE)) return false;
        for (Class<?> parameter : parameters) if (!safeType(parameter)) return false;
        return true;
    }

    private static boolean safeType(Class<?> type) {
        if (type.isArray()) return safeType(type.getComponentType());
        if (type.isPrimitive() || WRAPPERS.contains(type) || type == String.class
                || type == CharSequence.class || type == Object.class || type == BigDecimal.class
                || type == BigInteger.class || type == Date.class || type == UUID.class
                || type == List.class || type == Collection.class || type == Map.class
                || type == ArrayList.class || type == HashMap.class) return true;
        String name = type.getName();
        return !name.startsWith("android.") && !name.startsWith("java.io.")
                && !name.startsWith("java.nio.") && !name.startsWith("java.net.")
                && !name.startsWith("java.lang.reflect.") && !name.startsWith("java.util.concurrent.")
                && !name.equals("java.lang.Process") && !name.equals("java.lang.Runtime")
                && !name.equals("java.lang.System") && !name.equals("java.lang.Thread");
    }

    private void writeEvent(JSONObject record) {
        stats.eventsTotal++;
        if (eventSample.size() < config.maxEvents) {
            eventSample.add(record);
            return;
        }
        long slot = Math.floorMod(random.nextLong(), stats.eventsTotal);
        if (slot < config.maxEvents) {
            eventSample.set((int) slot, record);
        }
    }

    private void flushEvents() throws Exception {
        for (JSONObject record : eventSample) {
            writer.write(record.toString());
            writer.newLine();
        }
        writer.flush();
        stats.eventsLogged = eventSample.size();
        stats.eventsTruncated = (int) Math.min(Integer.MAX_VALUE, stats.eventsTotal - eventSample.size());
    }

    private void recordSkip(DexInventory.Entry entry, String method, String reason) throws Exception {
        stats.skipped++;
        JSONObject record = new JSONObject();
        record.put("evidence_kind", "RUNTIME");
        record.put("outcome", "SKIPPED");
        record.put("target_class", entry.clazz.getName());
        record.put("target_method", method);
        record.put("reason", reason);
        record.put("candidate", false);
        record.put("verdict", "UNASSESSED");
        writeEvent(record);
    }

    private static String describe(Object value) {
        if (value == null) return "null";
        if (value instanceof String) return bounded((String) value, 500);
        if (value instanceof Number || value instanceof Boolean || value instanceof Character) return value.toString();
        if (value instanceof UUID || value instanceof Date || value instanceof BigDecimal || value instanceof BigInteger) {
            return value.toString();
        }
        if (value.getClass().isArray()) {
            List<String> items = new ArrayList<>();
            for (int i = 0; i < Math.min(Array.getLength(value), 8); i++) items.add(describe(Array.get(value, i)));
            return items.toString();
        }
        return "<" + value.getClass().getName() + ">"; // Never invoke target toString().
    }

    private static String stackTrace(Throwable error) {
        StringBuilder builder = new StringBuilder();
        for (StackTraceElement element : error.getStackTrace()) {
            builder.append(element).append('\n');
            if (builder.length() >= 12_000) break;
        }
        return builder.toString();
    }

    private static String bounded(String value, int maximum) {
        if (value == null) return "";
        return value.length() <= maximum ? value : value.substring(0, maximum);
    }

    private static final class Executable {
        final Object member;
        final boolean isStatic;
        final boolean isConstructor;
        final String name;
        final Class<?>[] parameterTypes;
        final Class<?> returnType;

        Executable(Method method) {
            member = method;
            isStatic = Modifier.isStatic(method.getModifiers());
            isConstructor = false;
            name = method.getName();
            parameterTypes = method.getParameterTypes();
            returnType = method.getReturnType();
        }

        Executable(Constructor<?> constructor) {
            member = constructor;
            isStatic = false;
            isConstructor = true;
            name = "<init>";
            parameterTypes = constructor.getParameterTypes();
            returnType = Void.TYPE;
        }
    }

    private static final class InvocationOutcome {
        final Object value;
        InvocationOutcome(Object value) { this.value = value; }
    }
}
