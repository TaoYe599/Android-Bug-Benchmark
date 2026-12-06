package com.desaysv.bugbenchmark.platform;

import android.os.Parcel;
import android.os.Parcelable;

public class TransferPacket implements Parcelable {
    private final String packetId;
    private final int priority;
    private final int checksum;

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
        this.checksum = in.readInt();
        this.priority = in.readInt();
    }

    public static final Creator<TransferPacket> CREATOR = new Creator<TransferPacket>() {
        @Override
        public TransferPacket createFromParcel(Parcel in) {
            return new TransferPacket(in);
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
        dest.writeString(packetId);
        dest.writeInt(priority);
        dest.writeInt(checksum);
    }
}
