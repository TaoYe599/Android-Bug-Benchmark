package com.desaysv.bugbenchmark.platform;

import android.os.Parcel;
import android.os.Parcelable;

public class TransferPacket implements Parcelable {
    private final String packetId;
    private final int priority;
    private final int checksum;
    private static final ThreadLocal<java.util.WeakHashMap<Parcel, int[]>> DIAGNOSTIC_PARCEL_FIELDS =
            ThreadLocal.withInitial(java.util.WeakHashMap::new);

    public TransferPacket(String packetId, int priority, int checksum) {
        if (packetId == null || packetId.trim().isEmpty()) {
            throw new IllegalArgumentException("packetId must not be blank");
        }
        this.packetId = packetId.trim();
        this.priority = priority;
        this.checksum = checksum;
    }

    protected TransferPacket(Parcel in) {
        this.packetId = in.readString();
        com.desaysv.bugbenchmark.diag.DiagRecorder.reach("ABB-REG-056");
        this.checksum = in.readInt();
        this.priority = in.readInt();
    }

    public static final Creator<TransferPacket> CREATOR = new Creator<TransferPacket>() {
        @Override
        public TransferPacket createFromParcel(Parcel in) {
            TransferPacket diagnosticPacket = new TransferPacket(in);
            int[] diagnosticExpected = DIAGNOSTIC_PARCEL_FIELDS.get().remove(in);
            if (diagnosticExpected != null
                    && (diagnosticPacket.priority != diagnosticExpected[0]
                    || diagnosticPacket.checksum != diagnosticExpected[1])) {
                com.desaysv.bugbenchmark.diag.DiagRecorder.trigger("ABB-REG-056");
            }
            return diagnosticPacket;
        }

        @Override
        public TransferPacket[] newArray(int size) {
            return new TransferPacket[size];
        }
    };

    public String getPacketId() {
        return packetId;
    }

    public int getPriority() {
        return priority;
    }

    public int getChecksum() {
        return checksum;
    }

    @Override
    public int describeContents() {
        return 0;
    }

    @Override
    public void writeToParcel(Parcel dest, int flags) {
        DIAGNOSTIC_PARCEL_FIELDS.get().put(dest, new int[]{priority, checksum});
        dest.writeString(packetId);
        dest.writeInt(priority);
        dest.writeInt(checksum);
    }
}
