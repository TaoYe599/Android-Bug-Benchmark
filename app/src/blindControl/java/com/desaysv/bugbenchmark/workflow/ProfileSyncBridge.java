package com.desaysv.bugbenchmark.workflow;

import com.desaysv.bugbenchmark.prefs.UserProfile;
import com.desaysv.bugbenchmark.sync.SyncJournal;

import java.util.List;
import java.util.Locale;

/**
 * Synchronizes UserProfile snapshots and incremental updates into a SyncJournal.
 */
public class ProfileSyncBridge {
    public String syncProfileToJournal(UserProfile profile, SyncJournal journal) {
        if (profile == null || journal == null) {
            throw new IllegalArgumentException("profile and journal must not be null");
        }
        String prefix = "profile:" + profile.getUserId() + ":";
        boolean alreadySynced = false;
        List<String> existing = journal.snapshot();
        for (String line : existing) {
            if (line != null && line.startsWith(prefix)) {
                alreadySynced = true;
                break;
            }
        }
        String primary = profile.getContactInfo().getPrimaryEmail().toLowerCase(Locale.ROOT);
        String entry;
        if (!alreadySynced) {
            entry = prefix + "create:" + primary;
        } else {
            String rawBackup = profile.getContactInfo().getBackupEmail();
            String backup = (rawBackup == null || rawBackup.trim().isEmpty())
                    ? "none"
                    : rawBackup.trim().toLowerCase(Locale.ROOT);
            entry = prefix + "update:" + primary + ":" + backup;
        }
        journal.append(entry);
        return entry;
    }
}
