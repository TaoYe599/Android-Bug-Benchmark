package com.desaysv.bugbenchmark.graphics;

import android.os.SharedMemory;
import android.system.ErrnoException;

import java.nio.ByteBuffer;

public class SharedSegmentChannel {

    public byte[] writeAndReadSegment(String segmentName, byte[] data) throws ErrnoException {
        if (segmentName == null || segmentName.trim().isEmpty()) {
            throw new IllegalArgumentException("segmentName must not be blank");
        }
        if (data == null || data.length == 0) {
            throw new IllegalArgumentException("data must not be empty");
        }
        SharedMemory shm = SharedMemory.create(segmentName.trim(), data.length);
        ByteBuffer mapped = null;
        try {
            mapped = shm.mapReadWrite();
            mapped.put(data);
            mapped.flip();
            byte[] copy = new byte[data.length];
            mapped.get(copy);
            return copy;
        } finally {
            if (mapped != null) {
                SharedMemory.unmap(mapped);
            }
            shm.close();
        }
    }
}
