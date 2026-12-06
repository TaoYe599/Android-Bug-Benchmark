package com.desaysv.bugbenchmark.platform;

import android.os.Parcel;
import android.os.Parcelable;

/** 跨版本导航消息；读取时拒绝当前应用不支持的协议版本。 */
public final class NavigationEnvelope implements Parcelable {
    public static final int SUPPORTED_VERSION = 2;

    private final int protocolVersion;
    private final String routeId;

    public NavigationEnvelope(int protocolVersion, String routeId) {
        if (protocolVersion < 1 || protocolVersion > SUPPORTED_VERSION) {
            throw new IllegalArgumentException("unsupported protocol version");
        }
        if (routeId == null || routeId.trim().isEmpty()) {
            throw new IllegalArgumentException("routeId must not be blank");
        }
        this.protocolVersion = protocolVersion;
        this.routeId = routeId.trim();
    }

    protected NavigationEnvelope(Parcel in) {
        protocolVersion = in.readInt();
        routeId = in.readString();
    }

    public static NavigationEnvelope readEnvelope(Parcel in) {
        int incomingVersion = in.readInt();
        String incomingRoute = in.readString();
        return new NavigationEnvelope(incomingVersion, incomingRoute);
    }

    public int getProtocolVersion() {
        return protocolVersion;
    }

    public String getRouteId() {
        return routeId;
    }

    @Override
    public int describeContents() {
        return 0;
    }

    @Override
    public void writeToParcel(Parcel dest, int flags) {
        dest.writeInt(protocolVersion);
        dest.writeString(routeId);
    }

    public static final Creator<NavigationEnvelope> CREATOR = new Creator<NavigationEnvelope>() {
        @Override
        public NavigationEnvelope createFromParcel(Parcel in) {
            return readEnvelope(in);
        }

        @Override
        public NavigationEnvelope[] newArray(int size) {
            return new NavigationEnvelope[size];
        }
    };
}
