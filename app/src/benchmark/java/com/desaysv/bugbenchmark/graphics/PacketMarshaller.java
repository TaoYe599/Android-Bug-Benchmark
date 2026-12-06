package com.desaysv.bugbenchmark.graphics;

import android.os.Parcel;

public class PacketMarshaller {

    public byte[] roundTripPayload(byte[] payload) {
        if (payload == null) {
            throw new IllegalArgumentException("payload must not be null");
        }
        Parcel parcel = Parcel.obtain();
        parcel.writeByteArray(payload);
        byte[] decoded = parcel.createByteArray();
        return decoded == null ? new byte[0] : decoded;
    }
}
