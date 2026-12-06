package com.desaysv.bugbenchmark.cache;

public class SnapshotBuffer {
    private String metadataName;
    private String payloadHeader;
    private boolean payloadLoaded;

    public void openMetadataOnly(String name) {
        if (name == null || name.trim().isEmpty()) {
            throw new IllegalArgumentException("name must not be blank");
        }
        this.metadataName = name.trim();
        this.payloadHeader = null;
        this.payloadLoaded = false;
    }

    public void loadPayload(String header) {
        if (header == null) {
            throw new IllegalArgumentException("header must not be null");
        }
        this.payloadHeader = header;
        this.payloadLoaded = true;
    }

    public String getMetadataName() {
        return metadataName == null ? "" : metadataName;
    }

    public String readHeaderTag() {
        if (!payloadLoaded || payloadHeader == null) {
            return "";
        }
        int colon = payloadHeader.indexOf(':');
        return colon >= 0 ? payloadHeader.substring(0, colon) : payloadHeader;
    }
}
