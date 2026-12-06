package com.desaysv.bugbenchmark.storage;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStreamWriter;
import java.io.Reader;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Properties;

/** 以 UTF-8 保存和读取应用配置分区。 */
public final class ConfigPartition {
    public void save(File target, Properties values) throws IOException {
        if (target == null || values == null) {
            throw new IllegalArgumentException("target and values are required");
        }
        try (Writer writer = new OutputStreamWriter(Files.newOutputStream(target.toPath()), StandardCharsets.UTF_8)) {
            values.store(writer, "ABB configuration partition");
        }
    }

    public Properties load(File target) throws IOException {
        if (target == null || !target.isFile()) {
            throw new IllegalArgumentException("target must be a file");
        }
        Properties values = new Properties();
        try (Reader reader = Files.newBufferedReader(target.toPath(), StandardCharsets.UTF_8)) {
            values.load(reader);
        }
        return values;
    }
}
