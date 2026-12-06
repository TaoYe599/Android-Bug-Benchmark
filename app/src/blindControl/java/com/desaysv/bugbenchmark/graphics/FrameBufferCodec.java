package com.desaysv.bugbenchmark.graphics;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;

public class FrameBufferCodec {

    public byte[] packFrameHeader(int width, int height, int flags) {
        if (width <= 0 || height <= 0) {
            throw new IllegalArgumentException("width and height must be positive");
        }
        ByteBuffer direct = ByteBuffer.allocateDirect(12).order(ByteOrder.LITTLE_ENDIAN);
        direct.putInt(width);
        direct.putInt(height);
        direct.putInt(flags);
        direct.flip();
        byte[] out = new byte[12];
        direct.get(out);
        return out;
    }

    public int[] unpackFrameHeader(byte[] headerBytes) {
        if (headerBytes == null || headerBytes.length < 12) {
            throw new IllegalArgumentException("headerBytes must be at least 12 bytes");
        }
        ByteBuffer direct = ByteBuffer.allocateDirect(12).order(ByteOrder.LITTLE_ENDIAN);
        direct.put(headerBytes, 0, 12);
        direct.flip();
        return new int[]{direct.getInt(), direct.getInt(), direct.getInt()};
    }
}
