package com.desaysv.bugbenchmark.explorer;

import android.content.Context;
import android.os.SystemClock;

import dalvik.system.DexFile;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Comparator;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

import org.json.JSONArray;
import org.json.JSONObject;

/** Static descriptors come from DexFile entries plus reflection, never from runtime coverage. */
public final class DexInventory {
    public static final int MAX_CLASSES = 50_000;
    public static final int MAX_METHODS = 200_000;
    private static final int MAX_DEX_BYTES = 128 * 1024 * 1024;
    private static final long MAX_TOTAL_DEX_BYTES = 512L * 1024 * 1024;

    public static final class Entry {
        public final Class<?> clazz;
        public final List<Method> methods;
        public final List<Constructor<?>> constructors;

        Entry(Class<?> clazz, List<Method> methods, List<Constructor<?>> constructors) {
            this.clazz = clazz;
            this.methods = methods;
            this.constructors = constructors;
        }
    }

    public static final class Result {
        public final List<Entry> entries;
        public final int classCount;
        public final int methodCount;
        public final int skippedClasses;
        public final boolean truncated;
        public final String error;

        Result(List<Entry> entries, int classCount, int methodCount, int skippedClasses,
               boolean truncated, String error) {
            this.entries = entries;
            this.classCount = classCount;
            this.methodCount = methodCount;
            this.skippedClasses = skippedClasses;
            this.truncated = truncated;
            this.error = error;
        }
    }

    private DexInventory() {}

    public static String sha256(File file) throws Exception {
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (InputStream input = new java.io.FileInputStream(file)) {
            byte[] buffer = new byte[64 * 1024];
            int count;
            while ((count = input.read(buffer)) != -1) digest.update(buffer, 0, count);
        }
        StringBuilder result = new StringBuilder();
        for (byte value : digest.digest()) result.append(String.format("%02x", value));
        return result.toString();
    }

    /** Extracts bounded DEX members so DexFile handles all offsets and multidex containers. */
    public static Result enumerate(Context context, File apk, ExplorerConfig config,
                                   long deadlineNanos, BufferedWriter staticWriter) throws Exception {
        File work = new File(context.getCodeCacheDir(), "reference-explorer-dex");
        deleteTree(work);
        if (!work.mkdirs()) throw new IOException("Cannot create DEX workspace.");
        List<String> errors = new ArrayList<>();
        int skippedClasses = 0;
        boolean truncated = false;
        try (ZipFile zip = new ZipFile(apk)) {
            long totalBytes = 0;
            boolean hasDex = false;
            List<? extends ZipEntry> members = Collections.list(zip.entries());
            for (ZipEntry member : members) {
                if (!member.getName().matches("classes(?:[2-9]|[1-9][0-9]+)?\\.dex")) continue;
                hasDex = true;
                if (member.getSize() < 112 || member.getSize() > MAX_DEX_BYTES
                        || totalBytes + member.getSize() > MAX_TOTAL_DEX_BYTES) {
                    throw new IOException("DEX member has an invalid or excessive size: " + member.getName());
                }
                totalBytes += member.getSize();
            }
            if (!hasDex) throw new IOException("APK contains no classes.dex.");
        }

        ClassLoader loader = context.getClassLoader();
        Map<String, Class<?>> classes = new HashMap<>();
        DexFile dexFile = new DexFile(apk.getAbsolutePath());
        try {
            Enumeration<String> names = dexFile.entries();
            while (names.hasMoreElements()) {
                if (SystemClock.elapsedRealtimeNanos() >= deadlineNanos) {
                    truncated = true;
                    break;
                }
                String name = names.nextElement();
                if (config.safeMode && (name.contains(".diag.") || name.contains(".diagnostics."))) continue;
                if (!matchesPrefix(name, config.packagePrefixes)) continue;
                try {
                    Class<?> clazz = Class.forName(name, false, loader);
                    if (Modifier.isPublic(clazz.getModifiers())) classes.put(name, clazz);
                } catch (LinkageError | SecurityException exc) {
                    skippedClasses++;
                    if (errors.size() < 20) errors.add(name + ": " + exc.getClass().getName());
                }
            }
        } finally {
            dexFile.close();
        }

        List<String> names = new ArrayList<>(classes.keySet());
        Collections.sort(names);
        List<Entry> entries = new ArrayList<>();
        int methodCount = 0;
        for (String name : names) {
            if (SystemClock.elapsedRealtimeNanos() >= deadlineNanos || entries.size() >= MAX_CLASSES
                    || methodCount >= MAX_METHODS) {
                truncated = true;
                break;
            }
            Class<?> clazz = classes.get(name);
            List<Method> methods = new ArrayList<>();
            List<Constructor<?>> constructors = new ArrayList<>();
            try {
                for (Method method : clazz.getDeclaredMethods()) {
                    if (!Modifier.isPublic(method.getModifiers()) || method.isSynthetic()) continue;
                    if (!matchesPattern(method.getName(), config.methodPatterns)) continue;
                    if (config.safeMode && isBlockingMethod(method.getName())) continue;
                    if (RuntimeExplorer.isSafeCandidate(config, method.getModifiers(),
                            method.getReturnType(), method.getParameterTypes())) {
                        methods.add(method);
                        methodCount++;
                    }
                }
                for (Constructor<?> constructor : clazz.getDeclaredConstructors()) {
                    if (!Modifier.isPublic(constructor.getModifiers()) || constructor.isSynthetic()) continue;
                    if (!matchesPattern("<init>", config.methodPatterns)) continue;
                    if (RuntimeExplorer.isSafeCandidate(config, constructor.getModifiers(),
                            Void.TYPE, constructor.getParameterTypes())) constructors.add(constructor);
                }
                methods.sort(Comparator.comparing(Method::getName)
                        .thenComparing(method -> descriptor(method.getParameterTypes(), method.getReturnType())));
                constructors.sort(Comparator.comparing(value -> descriptor(value.getParameterTypes(), Void.TYPE)));
                JSONObject record = new JSONObject();
                record.put("evidence_kind", "STATIC_ONLY");
                record.put("runtime_covered", false);
                record.put("class", name);
                record.put("class_descriptor", "L" + name.replace('.', '/') + ";");
                JSONArray methodRecords = new JSONArray();
                for (Method method : methods) {
                    JSONObject item = new JSONObject();
                    item.put("name", method.getName());
                    item.put("descriptor", method.getName() + ":"
                            + descriptor(method.getParameterTypes(), method.getReturnType()));
                    item.put("static", Modifier.isStatic(method.getModifiers()));
                    methodRecords.put(item);
                }
                JSONArray constructorRecords = new JSONArray();
                for (Constructor<?> constructor : constructors) {
                    constructorRecords.put("<init>:" + descriptor(constructor.getParameterTypes(), Void.TYPE));
                }
                record.put("methods", methodRecords);
                record.put("constructors", constructorRecords);
                staticWriter.write(record.toString());
                staticWriter.newLine();
                staticWriter.flush();
                entries.add(new Entry(clazz, methods, constructors));
            } catch (LinkageError | SecurityException exc) {
                skippedClasses++;
                if (errors.size() < 20) errors.add(name + ": " + exc.getClass().getName());
            }
        }
        return new Result(entries, names.size(), methodCount, skippedClasses, truncated,
                errors.isEmpty() ? "" : String.join("; ", errors));
    }

    private static boolean isBlockingMethod(String name) {
        return Set.of("await", "wait", "join", "sleep", "acquire", "lock", "tryLock",
                "awaitTurn", "awaitReady", "awaitTermination", "take", "poll", "transfer",
                "transferEntries", "accept", "connect", "receive").contains(name);
    }

    public static boolean matchesPrefix(String name, List<String> prefixes) {
        for (String prefix : prefixes) {
            if (name.equals(prefix) || name.startsWith(prefix + ".")) return true;
        }
        return false;
    }

    public static boolean matchesPattern(String name, List<java.util.regex.Pattern> patterns) {
        if (patterns.isEmpty()) return true;
        for (java.util.regex.Pattern pattern : patterns) {
            if (pattern.matcher(name).matches()) return true;
        }
        return false;
    }

    public static String descriptor(Class<?>[] parameters, Class<?> result) {
        StringBuilder value = new StringBuilder("(");
        for (Class<?> parameter : parameters) value.append(descriptor(parameter));
        return value.append(')').append(descriptor(result)).toString();
    }

    public static String descriptor(Class<?> type) {
        if (type.isArray()) return type.getName().replace('.', '/');
        if (!type.isPrimitive()) return "L" + type.getName().replace('.', '/') + ";";
        if (type == Void.TYPE) return "V";
        if (type == Boolean.TYPE) return "Z";
        if (type == Byte.TYPE) return "B";
        if (type == Character.TYPE) return "C";
        if (type == Short.TYPE) return "S";
        if (type == Integer.TYPE) return "I";
        if (type == Long.TYPE) return "J";
        if (type == Float.TYPE) return "F";
        return "D";
    }

    private static void deleteTree(File file) {
        File[] children = file.listFiles();
        if (children != null) for (File child : children) deleteTree(child);
        if (file.exists() && !file.delete()) file.deleteOnExit();
    }
}
