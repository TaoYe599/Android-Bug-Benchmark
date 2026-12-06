package com.desaysv.bugbenchmark.platform;

import android.app.Service;
import android.content.Intent;
import android.os.Binder;
import android.os.Bundle;
import android.os.IBinder;


public class SessionBinderService extends Service {
    public static final String KEY_PACKET = "transfer_packet";

    public class LocalBinder extends Binder {
        public SessionBinderService getService() {
            return SessionBinderService.this;
        }
    }

    private final IBinder binder = new LocalBinder();
    @Override
    public IBinder onBind(Intent intent) {
        return binder;
    }

    @SuppressWarnings("deprecation")
    public String handleClientCommand(Bundle incoming) {
        if (incoming == null) {
            throw new IllegalArgumentException("incoming bundle must not be null");
        }
        incoming.setClassLoader(TransferPacket.class.getClassLoader());
        TransferPacket packet = incoming.getParcelable(KEY_PACKET);
        if (packet == null) {
            return "EMPTY";
        }
        return packet.getPacketId() + ":" + packet.getPriority();
    }
}
