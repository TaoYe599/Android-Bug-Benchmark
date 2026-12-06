package com.desaysv.bugbenchmark.protocol;

/**
 * Framed binary telemetry codec with magic header, version, and XOR checksum verification.
 */
public class TelemetryFrameParser {
    public static final byte MAGIC_0 = 0x50;
    public static final byte MAGIC_1 = 0x48;
    public static final byte PROTOCOL_VERSION = 0x01;

    public byte[] buildSignedFrame(byte[] payload) {
        if (payload == null) {
            throw new IllegalArgumentException("payload must not be null");
        }
        if (payload.length > 4096) {
            throw new IllegalArgumentException("payload exceeds maximum frame size 4096");
        }
        byte[] frame = new byte[6 + payload.length];
        frame[0] = MAGIC_0;
        frame[1] = MAGIC_1;
        frame[2] = PROTOCOL_VERSION;
        frame[3] = (byte) ((payload.length >>> 8) & 0xFF);
        frame[4] = (byte) (payload.length & 0xFF);
        System.arraycopy(payload, 0, frame, 5, payload.length);
        frame[frame.length - 1] = computeChecksum(frame, frame.length - 1);
        return frame;
    }

    public byte[] parseSignedFrame(byte[] frame) {
        if (frame == null || frame.length < 6) {
            throw new IllegalArgumentException("Frame too short");
        }
        if (frame[0] != MAGIC_0 || frame[1] != MAGIC_1) {
            throw new IllegalArgumentException("Invalid telemetry magic bytes");
        }
        if (frame[2] != PROTOCOL_VERSION) {
            throw new IllegalArgumentException("Unsupported telemetry version: " + frame[2]);
        }
        byte expectedChecksum = computeChecksum(frame, frame.length - 1);
        if (frame[frame.length - 1] != expectedChecksum) {
            throw new IllegalArgumentException("Telemetry frame checksum mismatch");
        }
        int payloadLen = ((frame[3] & 0xFF) << 8) | (frame[4] & 0xFF);
        if (payloadLen + 6 != frame.length) {
            throw new IllegalArgumentException("Declared payload length does not match frame");
        }
        byte[] payload = new byte[payloadLen];
        System.arraycopy(frame, 5, payload, 0, payloadLen);
        return payload;
    }

    private static byte computeChecksum(byte[] data, int length) {
        byte acc = 0;
        for (int i = 0; i < length; i++) {
            acc ^= data[i];
        }
        return acc;
    }
}
