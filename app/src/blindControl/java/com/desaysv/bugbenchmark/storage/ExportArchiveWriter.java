package com.desaysv.bugbenchmark.storage;

import java.io.BufferedWriter;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;

public class ExportArchiveWriter {

    public void writeManifestFile(File target, String content) throws IOException {
        if (target == null) {
            throw new IllegalArgumentException("target must not be null");
        }
        if (content == null) {
            throw new IllegalArgumentException("content must not be null");
        }
        try (BufferedWriter writer = new BufferedWriter(
                new OutputStreamWriter(new FileOutputStream(target), StandardCharsets.UTF_8))) {
            writer.write(content);
            writer.flush();
        }
    }

    public int inspectArchiveHeaderLength(File archiveFile) throws IOException {
        if (archiveFile == null || !archiveFile.exists()) {
            throw new IllegalArgumentException("archiveFile must exist");
        }
        byte[] buf = new byte[64];
        try (FileInputStream fis = new FileInputStream(archiveFile)) {
            int read = fis.read(buf);
            return Math.max(0, read);
        }
    }
}
