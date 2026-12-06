package com.desaysv.bugbenchmark.graphics;

import android.os.Parcel;

public class PacketMarshaller {

    public byte[] roundTripPayload(byte[] payload) {
        if (payload == null) {
            throw new IllegalArgumentException("payload must not be null");
        }
        Parcel parcel = Parcel.obtain();
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-075");
        parcel.writeByteArray(payload);
        byte[] decoded = parcel.createByteArray();
        return decoded == null ? new byte[0] : decoded;
    }
}
