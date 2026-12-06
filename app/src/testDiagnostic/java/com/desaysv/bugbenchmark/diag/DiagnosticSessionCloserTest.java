package com.desaysv.bugbenchmark.diag;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

public class DiagnosticSessionCloserTest {
    @Rule
    public TemporaryFolder temporary = new TemporaryFolder();

    @Test
    public void closesBusinessSessionInsteadOfNewEmptySession() throws Exception {
        File directory = temporary.newFolder("diagnostics");
        File business = new File(directory, "business.jsonl");
        Files.write(business.toPath(), (
                "{\"ts_ms\":1,\"run_id\":\"run-1\",\"process\":7,\"sequence\":1,"
                        + "\"session_id\":\"session-1\",\"event_type\":\"SESSION_START\"}\n"
                        + "{\"ts_ms\":2,\"run_id\":\"run-1\",\"process\":7,\"sequence\":2,"
                        + "\"session_id\":\"session-1\",\"event_type\":\"REACHED\",\"defect_id\":\"ABB-REG-001\"}\n"
        ).getBytes(StandardCharsets.UTF_8));
        File empty = new File(directory, "empty.jsonl");
        Files.write(empty.toPath(), (
                "{\"ts_ms\":3,\"run_id\":\"run-2\",\"process\":8,\"sequence\":1,"
                        + "\"session_id\":\"session-2\",\"event_type\":\"SESSION_START\"}\n"
        ).getBytes(StandardCharsets.UTF_8));
        assertTrue(business.setLastModified(System.currentTimeMillis() - 10_000));
        assertTrue(empty.setLastModified(System.currentTimeMillis()));

        File closed = DiagnosticSessionCloser.closeLatest(directory);

        assertEquals(business, closed);
        String text = new String(Files.readAllBytes(business.toPath()), StandardCharsets.UTF_8);
        assertTrue(text.contains("\"event_type\":\"SESSION_END\""));
        assertTrue(text.contains("\"closure_source\":\"DEVICE_BROADCAST\""));
        assertTrue(text.contains("\"sequence\":3"));
        assertFalse(new String(Files.readAllBytes(empty.toPath()), StandardCharsets.UTF_8).contains("SESSION_END"));
        assertNull(DiagnosticSessionCloser.closeLatest(directory));
    }
}
