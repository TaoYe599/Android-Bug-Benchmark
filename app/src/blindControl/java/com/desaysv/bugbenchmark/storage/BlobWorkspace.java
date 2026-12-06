package com.desaysv.bugbenchmark.storage;

/** 有字节配额的上传工作区；关闭租约会归还全部预留字节。 */
public final class BlobWorkspace {
    private final long capacity;
    private long reservedBytes;

    public BlobWorkspace(long capacity) {
        if (capacity < 0) {
            throw new IllegalArgumentException("capacity must be non-negative");
        }
        this.capacity = capacity;
    }

    public synchronized UploadLease openUpload(String uploadId, long size) {
        if (uploadId == null || uploadId.trim().isEmpty() || size <= 0) {
            throw new IllegalArgumentException("uploadId and positive size are required");
        }
        if (reservedBytes + size > capacity) {
            throw new IllegalStateException("upload quota exhausted");
        }
        reservedBytes += size;
        return new UploadLease(this, size);
    }

    public synchronized long getReservedBytes() {
        return reservedBytes;
    }

    private synchronized void release(long size) {
        reservedBytes -= size;
    }

    public static final class UploadLease {
        private final BlobWorkspace workspace;
        private final long size;
        private boolean closed;

        private UploadLease(BlobWorkspace workspace, long size) {
            this.workspace = workspace;
            this.size = size;
        }

        public synchronized void close() {
            if (!closed) {
                closed = true;
                workspace.release(size);
            }
        }
    }
}
