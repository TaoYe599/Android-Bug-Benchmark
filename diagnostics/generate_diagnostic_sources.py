#!/usr/bin/env python3
"""Generate private diagnostic source set from app/src/benchmark with minimal R/T probes.

Never modifies app/src/benchmark or app/src/control.
"""

from __future__ import annotations

import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BENCH_SRC = REPO_ROOT / "app" / "src" / "benchmark" / "java"
DIAG_SRC = REPO_ROOT / "app" / "src" / "diagnostic" / "java"

# Exact, non-perturbing R/T probe injections (anchor -> replacement)
PROBE_INJECTIONS: list[tuple[str, str, str]] = [
    (
        "com/desaysv/bugbenchmark/media/MediaTrack.java",
        "    public String formatDisplaySubtitle() {\n        String normalizedAlbum = album.trim().isEmpty() ? \"Single\" : album.trim();",
        "    public String formatDisplaySubtitle() {\n        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-001\");\n        if (album == null) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-001\"); }\n        String normalizedAlbum = album.trim().isEmpty() ? \"Single\" : album.trim();",
    ),
    (
        "com/desaysv/bugbenchmark/media/PlaylistManager.java",
        "    public long getActiveTrackDurationMs() {\n        return activeTrack.getDurationMs();",
        "    public long getActiveTrackDurationMs() {\n        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-002\");\n        if (activeTrack == null) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-002\"); }\n        return activeTrack.getDurationMs();",
    ),
    (
        "com/desaysv/bugbenchmark/media/PlaylistManager.java",
        "        for (int i = fromIndex; i <= toIndex; i++) {",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-009\");\n        if (toIndex == tracks.size()) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-009\"); }\n        for (int i = fromIndex; i <= toIndex; i++) {",
    ),
    (
        "com/desaysv/bugbenchmark/media/PlaylistManager.java",
        "    public long totalDurationMillis() {\n        int total = 0;\n        for (MediaTrack track : tracks) {\n            total += (int) track.getDurationMs();\n        }\n        return total;\n    }",
        "    public long totalDurationMillis() {\n        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-022\");\n        int total = 0;\n        long diagnosticExactTotal = 0L;\n        for (MediaTrack track : tracks) {\n            long diagnosticDuration = track.getDurationMs();\n            total += (int) diagnosticDuration;\n            diagnosticExactTotal += diagnosticDuration;\n            if ((long) total != diagnosticExactTotal) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-022\"); }\n        }\n        return total;\n    }",
    ),
    (
        "com/desaysv/bugbenchmark/media/ArtworkCache.java",
        "        entries.put(key, bytes.clone());",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-068\");\n        entries.put(key, bytes.clone());\n        if (entries.size() > maxEntries) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-068\"); }",
    ),
    (
        "com/desaysv/bugbenchmark/prefs/ConfigCodec.java",
        "            JSONObject obj = new JSONObject(jsonText);\n            String value = obj.optString(\"nickname\", fallback);",
        "            com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-018\");\n            JSONObject obj = new JSONObject(jsonText);\n            if (obj.has(\"nickname\") && obj.isNull(\"nickname\")) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-018\"); }\n            String value = obj.optString(\"nickname\", fallback);",
    ),
    (
        "com/desaysv/bugbenchmark/cache/MemoryLruCache.java",
        "        for (String key : store.keySet()) {\n            if (removed >= count) {\n                break;\n            }\n            store.remove(key);\n            removed++;\n        }\n        return removed;",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-012\");\n        try {\n            for (String key : store.keySet()) {\n                if (removed >= count) {\n                    break;\n                }\n                store.remove(key);\n                removed++;\n            }\n        } catch (java.util.ConcurrentModificationException diagnosticFailure) {\n            com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-012\");\n            throw diagnosticFailure;\n        }\n        return removed;",
    ),
    (
        "com/desaysv/bugbenchmark/cache/KeyDigestIndex.java",
        "        int current = accessCounts.getOrDefault(key, 0);",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-044\");\n        int current = accessCounts.getOrDefault(key, 0);",
    ),
    (
        "com/desaysv/bugbenchmark/scheduler/TaskDependencyGraph.java",
        "    public List<String> resolveExecutionOrder(String rootId) {",
        "    public List<String> resolveExecutionOrder(String rootId) {\n        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-033\");",
    ),
    (
        "com/desaysv/bugbenchmark/platform/TransferPacket.java",
        "    private final int checksum;",
        "    private final int checksum;\n    private static final ThreadLocal<java.util.WeakHashMap<Parcel, int[]>> DIAGNOSTIC_PARCEL_FIELDS =\n            ThreadLocal.withInitial(java.util.WeakHashMap::new);",
    ),
    (
        "com/desaysv/bugbenchmark/platform/TransferPacket.java",
        "        this.checksum = in.readInt();\n        this.priority = in.readInt();",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-056\");\n        this.checksum = in.readInt();\n        this.priority = in.readInt();",
    ),
    (
        "com/desaysv/bugbenchmark/platform/TransferPacket.java",
        "            return new TransferPacket(in);",
        "            TransferPacket diagnosticPacket = new TransferPacket(in);\n            int[] diagnosticExpected = DIAGNOSTIC_PARCEL_FIELDS.get().remove(in);\n            if (diagnosticExpected != null\n                    && (diagnosticPacket.priority != diagnosticExpected[0]\n                    || diagnosticPacket.checksum != diagnosticExpected[1])) {\n                com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-056\");\n            }\n            return diagnosticPacket;",
    ),
    (
        "com/desaysv/bugbenchmark/platform/TransferPacket.java",
        "        dest.writeString(packetId);",
        "        DIAGNOSTIC_PARCEL_FIELDS.get().put(dest, new int[]{priority, checksum});\n        dest.writeString(packetId);",
    ),
    (
        "com/desaysv/bugbenchmark/platform/MediaDetailActivity.java",
        "        outState.putString(\"track_id\", selectedTrackId);",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-051\");\n        outState.putString(\"track_id\", selectedTrackId);\n        String diagnosticRestored = outState.getString(STATE_SELECTED_TRACK);\n        if (!selectedTrackId.isEmpty() && !selectedTrackId.equals(diagnosticRestored)) { com.desaysv.bugbenchmark.diag.DiagRecorder.trigger(\"ABB-REG-051\"); }",
    ),
    (
        "com/desaysv/bugbenchmark/storage/TransactionManager.java",
        "            return inserted;\n        } finally {\n            db.endTransaction();",
        "            com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-062\");\n            return inserted;\n        } finally {\n            db.endTransaction();",
    ),
    (
        "com/desaysv/bugbenchmark/storage/NoteLedgerDao.java",
        "        if (cursor.moveToFirst()) {\n            return cursor.getInt(0);",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-069\");\n        if (cursor.moveToFirst()) {\n            return cursor.getInt(0);",
    ),
    (
        "com/desaysv/bugbenchmark/graphics/PacketMarshaller.java",
        "        parcel.writeByteArray(payload);\n        byte[] decoded = parcel.createByteArray();",
        "        com.desaysv.bugbenchmark.diag.DiagRecorder.reach(\"ABB-REG-075\");\n        parcel.writeByteArray(payload);\n        byte[] decoded = parcel.createByteArray();",
    ),
]


def main() -> int:
    # Copy all benchmark business sources to diagnostic (preserving DiagRecorder.java)
    copied = 0
    for src_file in sorted(BENCH_SRC.rglob("*")):
        if src_file.is_file():
            rel = src_file.relative_to(BENCH_SRC)
            dst = DIAG_SRC / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst)
            copied += 1

    injected = 0
    for rel_path, anchor, replacement in PROBE_INJECTIONS:
        target = DIAG_SRC / rel_path
        text = target.read_text(encoding="utf-8")
        if anchor not in text:
            raise RuntimeError(f"Probe anchor not found in {rel_path}")
        target.write_text(text.replace(anchor, replacement, 1), encoding="utf-8")
        injected += 1

    print(f"Generated diagnostic source set: {copied} business files copied, {injected} R/T probes injected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
