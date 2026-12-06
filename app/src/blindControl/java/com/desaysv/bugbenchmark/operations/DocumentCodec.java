package com.desaysv.bugbenchmark.operations;

import java.io.ByteArrayOutputStream;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;

/** 文档检索参数的编码工具。 */
public final class DocumentCodec {
    public String decodeFormValue(String encoded) {
        if (encoded == null) {
            return "";
        }
        return URLDecoder.decode(encoded, StandardCharsets.UTF_8);
    }

    public String decodeUtf8Escapes(String encoded) {
        if (encoded == null || encoded.isEmpty()) {
            return "";
        }
        ByteArrayOutputStream bytes = new ByteArrayOutputStream(encoded.length() / 3);
        for (int i = 0; i < encoded.length();) {
            char current = encoded.charAt(i);
            if (current != '%') {
                bytes.write((byte) current);
                i++;
                continue;
            }
            if (i + 2 >= encoded.length()) {
                throw new IllegalArgumentException("incomplete percent escape");
            }
            int high = Character.digit(encoded.charAt(i + 1), 16);
            int low = Character.digit(encoded.charAt(i + 2), 16);
            if (high < 0 || low < 0) {
                throw new IllegalArgumentException("invalid percent escape");
            }
            bytes.write((high << 4) | low);
            i += 3;
        }
        return new String(bytes.toByteArray(), StandardCharsets.UTF_8);
    }

    public String quoteSearchTerm(String term) {
        if (term == null) {
            return "\"\"";
        }
        String escaped = term.replace("\\", "\\\\").replace("\"", "\\\"");
        return "\"" + escaped + "\"";
    }
}
