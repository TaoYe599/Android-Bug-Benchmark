package com.desaysv.bugbenchmark.protocol;

/**
 * Bounded binary slice extractor used by offline delta patch verification.
 */
public class BinaryPatchApplier {
    private static final int MAX_PREVIEW_BYTES = 64;

    public byte[] extractWindow(byte[] base, int offset, int length) {
        if (base == null) {
            throw new IllegalArgumentException("base buffer must not be null");
        }
        if (offset < 0 || length < 0 || offset > base.length || length > base.length - offset) {
            throw new IllegalArgumentException("Window out of bounds");
        }
        int copyLen = Math.min(length, MAX_PREVIEW_BYTES);
        byte[] result = new byte[copyLen];
        for (int i = 0; i < copyLen; i++) {
            result[i] = base[offset + i];
        }
        return result;
    }
}
