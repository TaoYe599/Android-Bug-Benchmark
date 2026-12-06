package com.desaysv.bugbenchmark.prefs;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.AbstractMap;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public class ConfigCodec {

    public Map.Entry<String, String> parseKeyValueLine(String line) {
        if (line == null || !line.contains("=")) {
            throw new IllegalArgumentException("Invalid key=value line");
        }
        String[] parts = line.split("=", -1);
        String key = parts[0].trim();
        if (key.isEmpty()) {
            throw new IllegalArgumentException("Key must not be empty");
        }
        String value = parts.length > 1 ? parts[1].trim() : "";
        return new AbstractMap.SimpleImmutableEntry<>(key, value);
    }

    public String decodeJsonNickname(String jsonText, String fallback) {
        if (jsonText == null || jsonText.trim().isEmpty()) {
            throw new IllegalArgumentException("jsonText must not be blank");
        }
        try {
            JSONObject obj = new JSONObject(jsonText);
            if (!obj.has("nickname") || obj.isNull("nickname")) {
                return fallback;
            }
            String value = obj.optString("nickname", fallback);
            return value.isEmpty() ? fallback : value;
        } catch (JSONException e) {
            throw new IllegalArgumentException("Malformed JSON config", e);
        }
    }

    public String encodeCsvRow(List<String> fields) {
        if (fields == null) {
            throw new IllegalArgumentException("fields must not be null");
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < fields.size(); i++) {
            if (i > 0) {
                sb.append(',');
            }
            String raw = fields.get(i) == null ? "" : fields.get(i);
            boolean needsQuote = raw.indexOf(',') >= 0 || raw.indexOf('"') >= 0
                    || raw.indexOf('\n') >= 0 || raw.indexOf('\r') >= 0;
            if (needsQuote) {
                sb.append('"');
                sb.append(raw.replace("\"", "\"\""));
                sb.append('"');
            } else {
                sb.append(raw);
            }
        }
        return sb.toString();
    }

    public List<String> decodeCsvRow(String row) {
        if (row == null) {
            throw new IllegalArgumentException("row must not be null");
        }
        List<String> result = new ArrayList<>();
        StringBuilder current = new StringBuilder();
        boolean inQuotes = false;
        for (int i = 0; i < row.length(); i++) {
            char c = row.charAt(i);
            if (inQuotes) {
                if (c == '"') {
                    if (i + 1 < row.length() && row.charAt(i + 1) == '"') {
                        current.append('"');
                        i++;
                    } else {
                        inQuotes = false;
                    }
                } else {
                    current.append(c);
                }
            } else {
                if (c == '"') {
                    inQuotes = true;
                } else if (c == ',') {
                    result.add(current.toString());
                    current.setLength(0);
                } else {
                    current.append(c);
                }
            }
        }
        result.add(current.toString());
        return result;
    }
}
