package com.desaysv.bugbenchmark;

import com.desaysv.bugbenchmark.concurrency.ResourceGate;
import com.desaysv.bugbenchmark.concurrency.SyncBarrier;
import com.desaysv.bugbenchmark.concurrency.WorkClaim;
import com.desaysv.bugbenchmark.operations.AssignmentLedger;
import com.desaysv.bugbenchmark.operations.DocumentCodec;
import com.desaysv.bugbenchmark.operations.FleetRoster;
import com.desaysv.bugbenchmark.operations.ImportQueue;
import com.desaysv.bugbenchmark.operations.RecoveryOptions;
import com.desaysv.bugbenchmark.operations.RetryDispatcher;
import com.desaysv.bugbenchmark.storage.BlobWorkspace;
import com.desaysv.bugbenchmark.storage.ConfigPartition;
import com.desaysv.bugbenchmark.storage.RevisionJournal;
import com.desaysv.bugbenchmark.sync.MirrorSynchronizer;

import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;

import java.io.File;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.Properties;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;

/** 每个 blind 方法由一个独立测试验证；normal 方法覆盖不触发错误的普通输入。 */
public class BlindBusinessContractTest {
    @Rule
    public TemporaryFolder temporaryFolder = new TemporaryFolder();

    @Test
    public void blind01_selectNextAvailableSkipsOffDuty() {
        FleetRoster roster = new FleetRoster();
        assertEquals("driver-b", roster.selectNextAvailable(Arrays.asList(
                new FleetRoster.DutySlot("driver-a", FleetRoster.DutyStatus.OFF_DUTY),
                new FleetRoster.DutySlot("driver-b", FleetRoster.DutyStatus.AVAILABLE))));
    }

    @Test
    public void normal01_selectFirstAvailable() {
        assertEquals("driver-a", new FleetRoster().selectNextAvailable(Collections.singletonList(
                new FleetRoster.DutySlot("driver-a", FleetRoster.DutyStatus.AVAILABLE))));
    }

    @Test
    public void blind02_allocateSlotsPreservesRemainder() {
        assertArrayEquals(new int[] {2, 2, 1}, new FleetRoster().allocateSlots(5, 3));
    }

    @Test
    public void normal02_allocateEvenSlots() {
        assertArrayEquals(new int[] {2, 2, 2}, new FleetRoster().allocateSlots(6, 3));
    }

    @Test
    public void blind03_normalizeVehicleCodeUsesCompatibilityForm() {
        assertEquals("ABC12", new FleetRoster().normalizeVehicleCode("ＡＢＣ１２"));
    }

    @Test
    public void normal03_normalizeAsciiVehicleCode() {
        assertEquals("ABC", new FleetRoster().normalizeVehicleCode(" abc "));
    }

    @Test
    public void blind04_addMinutesWrapsAtMidnight() {
        assertEquals(10, new FleetRoster().addMinutes(23 * 60 + 50, 20));
    }

    @Test
    public void normal04_addMinutesWithinSameDay() {
        assertEquals(120, new FleetRoster().addMinutes(100, 20));
    }

    @Test
    public void blind05_restoreShiftKeyReadsNamePrefix() {
        FleetRoster roster = new FleetRoster();
        assertEquals(FleetRoster.Shift.MORNING, roster.restoreShiftKey(roster.encodeShiftKey(FleetRoster.Shift.MORNING, 2)));
    }

    @Test
    public void normal05_restoreNightShiftKey() {
        FleetRoster roster = new FleetRoster();
        assertEquals(FleetRoster.Shift.NIGHT, roster.restoreShiftKey(roster.encodeShiftKey(FleetRoster.Shift.NIGHT, 0)));
    }

    @Test
    public void blind06_decodeFormValueTreatsPlusAsSpace() {
        assertEquals("Gate A+Room", new DocumentCodec().decodeFormValue("Gate+A%2BRoom"));
    }

    @Test
    public void normal06_decodePercentEncodedSpace() {
        assertEquals("Gate A", new DocumentCodec().decodeFormValue("Gate%20A"));
    }

    @Test
    public void blind07_decodeUtf8EscapesGroupsBytes() {
        assertEquals("你好", new DocumentCodec().decodeUtf8Escapes("%E4%BD%A0%E5%A5%BD"));
    }

    @Test
    public void normal07_decodeAsciiEscape() {
        assertEquals("A", new DocumentCodec().decodeUtf8Escapes("%41"));
    }

    @Test
    public void blind08_quoteSearchTermEscapesBackslashes() {
        assertEquals("\"a\\\\b\\\"c\"", new DocumentCodec().quoteSearchTerm("a\\b\"c"));
    }

    @Test
    public void normal08_quotePlainSearchTerm() {
        assertEquals("\"alpha\"", new DocumentCodec().quoteSearchTerm("alpha"));
    }

    @Test
    public void blind09_cancelReservationReleasesQuota() {
        AssignmentLedger ledger = new AssignmentLedger(10);
        assertTrue(ledger.reserve("res-1", 3));
        assertTrue(ledger.cancelReservation("res-1"));
        assertEquals(10, ledger.getAvailableQuota());
    }

    @Test
    public void normal09_reservationConsumesQuota() {
        AssignmentLedger ledger = new AssignmentLedger(10);
        assertTrue(ledger.reserve("res-1", 3));
        assertEquals(7, ledger.getAvailableQuota());
    }

    @Test
    public void blind10_equalRevisionDoesNotOverwriteSnapshot() {
        AssignmentLedger ledger = new AssignmentLedger(10);
        assertTrue(ledger.importSnapshot(5, Collections.singletonMap("key", "current")));
        assertFalse(ledger.importSnapshot(5, Collections.singletonMap("key", "stale")));
        assertEquals("current", ledger.snapshotValues().get("key"));
    }

    @Test
    public void normal10_newerRevisionReplacesSnapshot() {
        AssignmentLedger ledger = new AssignmentLedger(10);
        assertTrue(ledger.importSnapshot(4, Collections.singletonMap("key", "old")));
        assertTrue(ledger.importSnapshot(5, Collections.singletonMap("key", "new")));
        assertEquals("new", ledger.snapshotValues().get("key"));
    }

    @Test
    public void blind11_finishSessionDrainsPendingCompletions() {
        AssignmentLedger ledger = new AssignmentLedger(10);
        ledger.enqueueCompletion("first");
        ledger.enqueueCompletion("second");
        ledger.finishSession();
        assertEquals(Arrays.asList("first", "second"), ledger.getCompletedItems());
    }

    @Test
    public void normal11_finishEmptySession() {
        AssignmentLedger ledger = new AssignmentLedger(10);
        ledger.finishSession();
        assertTrue(ledger.getCompletedItems().isEmpty());
    }

    @Test
    public void blind12_acquireBothReleasesFirstLockOnFailure() throws Exception {
        ResourceGate gate = new ResourceGate();
        java.util.concurrent.CountDownLatch secondaryHeld = new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.CountDownLatch releaseSecondary = new java.util.concurrent.CountDownLatch(1);
        Thread holder = new Thread(() -> {
            gate.acquireSecondary();
            secondaryHeld.countDown();
            try {
                releaseSecondary.await(2, java.util.concurrent.TimeUnit.SECONDS);
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            } finally {
                gate.releaseSecondary();
            }
        });
        holder.start();
        assertTrue(secondaryHeld.await(1, java.util.concurrent.TimeUnit.SECONDS));
        try {
            assertFalse(gate.acquireBoth(20L));
            assertFalse(gate.isFirstHeldByCurrentThread());
        } finally {
            gate.releaseBoth();
            releaseSecondary.countDown();
            holder.join(1500L);
        }
    }

    @Test
    public void normal12_acquireBothSucceeds() throws Exception {
        ResourceGate gate = new ResourceGate();
        assertTrue(gate.acquireBoth(100L));
        gate.releaseBoth();
    }

    @Test
    public void blind13_barrierRecoversAfterTimeout() throws Exception {
        SyncBarrier barrier = new SyncBarrier();
        assertThrows(java.util.concurrent.TimeoutException.class, () -> barrier.awaitTurn(5L));
        AtomicReference<Throwable> peerFailure = new AtomicReference<>();
        Thread peer = new Thread(() -> {
            try {
                barrier.awaitTurn(1000L);
            } catch (Throwable failure) {
                peerFailure.set(failure);
            }
        });
        peer.start();
        int arrivalIndex = barrier.awaitTurn(1000L);
        assertTrue(arrivalIndex == 0 || arrivalIndex == 1);
        peer.join(1500L);
        assertFalse(peer.isAlive());
        if (peerFailure.get() != null) {
            throw new AssertionError("recovered peer barrier failed", peerFailure.get());
        }
    }

    @Test
    public void normal13_barrierReleasesBothParties() throws Exception {
        SyncBarrier barrier = new SyncBarrier();
        AtomicReference<Throwable> peerFailure = new AtomicReference<>();
        Thread peer = new Thread(() -> {
            try {
                barrier.awaitTurn(1000L);
            } catch (Throwable failure) {
                peerFailure.set(failure);
            }
        });
        peer.start();
        int arrivalIndex = barrier.awaitTurn(1000L);
        assertTrue(arrivalIndex == 0 || arrivalIndex == 1);
        peer.join(1500L);
        assertFalse(peer.isAlive());
        if (peerFailure.get() != null) {
            throw new AssertionError("peer barrier failed", peerFailure.get());
        }
    }

    @Test
    public void blind14_failedWorkClaimStillReachesTerminalState() {
        WorkClaim claim = new WorkClaim();
        assertThrows(IllegalStateException.class, () -> claim.execute(() -> {
            throw new IllegalStateException("expected operation failure");
        }));
        assertTrue(claim.isFinished());
    }

    @Test
    public void normal14_successfulWorkClaimFinishes() {
        WorkClaim claim = new WorkClaim();
        assertTrue(claim.execute(() -> { }));
        assertTrue(claim.isFinished());
    }

    @Test
    public void blind19_configPartitionReadsUtf8() throws Exception {
        File file = temporaryFolder.newFile("partition.properties");
        Properties written = new Properties();
        written.setProperty("城市", "上海");
        new ConfigPartition().save(file, written);
        assertEquals("上海", new ConfigPartition().load(file).getProperty("城市"));
    }

    @Test
    public void normal19_configPartitionReadsAscii() throws Exception {
        File file = temporaryFolder.newFile("ascii.properties");
        Properties written = new Properties();
        written.setProperty("mode", "online");
        new ConfigPartition().save(file, written);
        assertEquals("online", new ConfigPartition().load(file).getProperty("mode"));
    }

    @Test
    public void blind20_revisionJournalSeparatesRecords() throws Exception {
        File journal = temporaryFolder.newFile("revisions.log");
        RevisionJournal store = new RevisionJournal();
        store.append(journal, 1, "first");
        store.append(journal, 2, "second");
        assertEquals(2, store.readAll(journal).size());
    }

    @Test
    public void normal20_revisionJournalReadsSingleRecord() throws Exception {
        File journal = temporaryFolder.newFile("single.log");
        RevisionJournal store = new RevisionJournal();
        store.append(journal, 1, "only");
        assertEquals(Collections.singletonList("1\tonly"), store.readAll(journal));
    }

    @Test
    public void blind21_closedUploadsReleaseAllBytes() {
        BlobWorkspace workspace = new BlobWorkspace(8192L);
        for (int i = 0; i < 8; i++) {
            workspace.openUpload("upload-" + i, 1024L).close();
        }
        assertEquals(0L, workspace.getReservedBytes());
    }

    @Test
    public void normal21_singleUploadReleasesBytes() {
        BlobWorkspace workspace = new BlobWorkspace(1024L);
        workspace.openUpload("upload", 1024L).close();
        assertEquals(0L, workspace.getReservedBytes());
    }

    @Test
    public void blind22_permanentFailureIsNotRetried() {
        AtomicInteger attempts = new AtomicInteger();
        assertThrows(RetryDispatcher.PermanentFailure.class, () -> new RetryDispatcher()
                .runUntilTransientClears(() -> {
                    attempts.incrementAndGet();
                    throw new RetryDispatcher.PermanentFailure("invalid request");
                }, 3));
        assertEquals(1, attempts.get());
    }

    @Test
    public void normal22_transientFailureCanRetry() {
        AtomicInteger attempts = new AtomicInteger();
        int used = new RetryDispatcher().runUntilTransientClears(() -> {
            if (attempts.incrementAndGet() == 1) {
                throw new RetryDispatcher.TransientFailure("temporary outage");
            }
        }, 3);
        assertEquals(2, used);
    }

    @Test
    public void blind23_remoteTombstoneRemovesMirrorRecord() {
        MirrorSynchronizer mirror = new MirrorSynchronizer();
        mirror.reconcile(Collections.singletonList(new MirrorSynchronizer.Change("note", "value", false)));
        mirror.reconcile(Collections.singletonList(new MirrorSynchronizer.Change("note", null, true)));
        assertFalse(mirror.snapshotRecords().containsKey("note"));
    }

    @Test
    public void normal23_remoteUpdateReplacesMirrorRecord() {
        MirrorSynchronizer mirror = new MirrorSynchronizer();
        mirror.reconcile(Collections.singletonList(new MirrorSynchronizer.Change("note", "new", false)));
        assertEquals("new", mirror.snapshotRecords().get("note"));
    }

    @Test
    public void blind24_fallbackSkipsUnhealthyNode() {
        RecoveryOptions options = new RecoveryOptions();
        assertEquals("backup-b", options.selectFallback(Arrays.asList(
                new RecoveryOptions.BackupNode("backup-a", false),
                new RecoveryOptions.BackupNode("backup-b", true))).get().getId());
    }

    @Test
    public void normal24_fallbackUsesFirstHealthyNode() {
        RecoveryOptions options = new RecoveryOptions();
        assertEquals("backup-a", options.selectFallback(Collections.singletonList(
                new RecoveryOptions.BackupNode("backup-a", true))).get().getId());
    }

    @Test
    public void blind25_requeueFailedPreservesOriginalOrder() {
        ImportQueue queue = new ImportQueue();
        queue.enqueue("running");
        queue.requeueFailed(Arrays.asList("first", "second", "third"));
        assertEquals("first", queue.poll());
        assertEquals("second", queue.poll());
        assertEquals("third", queue.poll());
        assertEquals("running", queue.poll());
    }

    @Test
    public void normal25_requeueSingleFailedJob() {
        ImportQueue queue = new ImportQueue();
        queue.enqueue("running");
        queue.requeueFailed(Collections.singletonList("first"));
        assertEquals("first", queue.poll());
        assertEquals("running", queue.poll());
    }
}
