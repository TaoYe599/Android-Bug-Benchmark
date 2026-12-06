package com.desaysv.bugbenchmark.graphics;

import android.os.Parcel;

public class PacketMarshaller {

    public byte[] roundTripPayload(byte[] payload) {
        if (payload == null) {
            throw new IllegalArgumentException("payload must not be null");
        }
        Parcel parcel = Parcel.obtain();
        try {
            parcel.writeByteArray(payload);
            parcel.setDataPosition(0);
            byte[] decoded = parcel.createByteArray();
            return decoded == null ? new byte[0] : decoded;
        } finally {
            parcel.recycle();
        }
    }
}
