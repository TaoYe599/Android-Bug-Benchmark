package com.desaysv.bugbenchmark;

import android.content.Context;

import com.desaysv.bugbenchmark.cache.DiskCacheManager;
import com.desaysv.bugbenchmark.cache.KeyDigestIndex;
import com.desaysv.bugbenchmark.cache.MemoryLruCache;
import com.desaysv.bugbenchmark.cache.SnapshotBuffer;
import com.desaysv.bugbenchmark.core.MetricsAggregator;
import com.desaysv.bugbenchmark.core.SessionAccessGuard;
import com.desaysv.bugbenchmark.core.WorkspaceHealthService;
import com.desaysv.bugbenchmark.graphics.DirectCanvasBridge;
import com.desaysv.bugbenchmark.graphics.FrameBufferCodec;
import com.desaysv.bugbenchmark.graphics.PacketMarshaller;
import com.desaysv.bugbenchmark.graphics.SharedSegmentChannel;
import com.desaysv.bugbenchmark.graphics.ThumbnailPipeline;
import com.desaysv.bugbenchmark.media.ArtworkCache;
import com.desaysv.bugbenchmark.media.AudioMetadataParser;
import com.desaysv.bugbenchmark.media.EqualizerProfile;
import com.desaysv.bugbenchmark.media.MediaTrack;
import com.desaysv.bugbenchmark.media.PlaybackQueue;
import com.desaysv.bugbenchmark.media.PlaylistManager;
import com.desaysv.bugbenchmark.media.SubtitleTokenizer;
import com.desaysv.bugbenchmark.platform.DeepLinkDispatcher;
import com.desaysv.bugbenchmark.platform.ExportBroadcastReceiver;
import com.desaysv.bugbenchmark.platform.MainThreadInspector;
import com.desaysv.bugbenchmark.platform.NavigationRouter;
import com.desaysv.bugbenchmark.platform.PermissionGate;
import com.desaysv.bugbenchmark.prefs.ConfigCodec;
import com.desaysv.bugbenchmark.prefs.ContactInfo;
import com.desaysv.bugbenchmark.prefs.PreferenceStore;
import com.desaysv.bugbenchmark.prefs.ProfileValidator;
import com.desaysv.bugbenchmark.prefs.UserProfile;
import com.desaysv.bugbenchmark.protocol.BinaryPatchApplier;
import com.desaysv.bugbenchmark.protocol.ConfigAliasResolver;
import com.desaysv.bugbenchmark.protocol.QueryFilterParser;
import com.desaysv.bugbenchmark.protocol.RouteShardRouter;
import com.desaysv.bugbenchmark.protocol.TelemetryFrameParser;
import com.desaysv.bugbenchmark.schedule.AgendaRepository;
import com.desaysv.bugbenchmark.schedule.CalendarEvent;
import com.desaysv.bugbenchmark.schedule.RecurrenceCalculator;
import com.desaysv.bugbenchmark.schedule.ReminderCoordinator;
import com.desaysv.bugbenchmark.schedule.TimeZoneWindow;
import com.desaysv.bugbenchmark.schedule.VenueInfo;
import com.desaysv.bugbenchmark.scheduler.BatchExecutor;
import com.desaysv.bugbenchmark.scheduler.PriorityWorkQueue;
import com.desaysv.bugbenchmark.scheduler.RateLimiter;
import com.desaysv.bugbenchmark.scheduler.TaskDependencyGraph;
import com.desaysv.bugbenchmark.scheduler.TaskNode;
import com.desaysv.bugbenchmark.scheduler.WorkflowCoordinator;
import com.desaysv.bugbenchmark.storage.ExportArchiveWriter;
import com.desaysv.bugbenchmark.storage.HubDatabaseHelper;
import com.desaysv.bugbenchmark.storage.JournalSegmentStore;
import com.desaysv.bugbenchmark.storage.NoteLedgerDao;
import com.desaysv.bugbenchmark.storage.TransactionManager;
import com.desaysv.bugbenchmark.storage.WalCheckpointStore;
import com.desaysv.bugbenchmark.sync.CheckpointEngine;
import com.desaysv.bugbenchmark.sync.DeltaMerger;
import com.desaysv.bugbenchmark.sync.SyncJournal;
import com.desaysv.bugbenchmark.sync.SyncRecord;
import com.desaysv.bugbenchmark.telemetry.EventBusDispatcher;
import com.desaysv.bugbenchmark.telemetry.RateWindowCounter;
import com.desaysv.bugbenchmark.telemetry.RollingTelemetryRing;
import com.desaysv.bugbenchmark.telemetry.SessionTokenManager;
import com.desaysv.bugbenchmark.telemetry.TelemetryTraceBuffer;
import com.desaysv.bugbenchmark.workflow.AsyncCacheWarmer;
import com.desaysv.bugbenchmark.workflow.CacheSnapshotRestorer;
import com.desaysv.bugbenchmark.workflow.PlaylistExportCoordinator;
import com.desaysv.bugbenchmark.workflow.ProfileSyncBridge;
import com.desaysv.bugbenchmark.workflow.TransactionalConfigMigrator;

import java.io.File;
import java.util.Arrays;
import java.util.Collections;
import java.util.Map;

/**
 * Live application-scoped dependency container holding active instances of PocketHub subsystems.
 */
public final class HubWorkspace {
    private static volatile HubWorkspace instance;

    private final Context appContext;
    private final PlaylistManager playlistManager;
    private final PlaybackQueue playbackQueue;
    private final AudioMetadataParser audioMetadataParser;
    private final EqualizerProfile equalizerProfile;
    private final SubtitleTokenizer subtitleTokenizer;
    private final ArtworkCache artworkCache;

    private final MemoryLruCache memoryCache;
    private final DiskCacheManager diskCacheManager;
    private final KeyDigestIndex keyDigestIndex;
    private final SnapshotBuffer snapshotBuffer;

    private final PreferenceStore preferenceStore;
    private final UserProfile activeUserProfile;
    private final ConfigCodec configCodec;
    private final ProfileValidator profileValidator;

    private final AgendaRepository agendaRepository;
    private final RecurrenceCalculator recurrenceCalculator;
    private final ReminderCoordinator reminderCoordinator;
    private final TimeZoneWindow timeZoneWindow;

    private final BatchExecutor batchExecutor;
    private final PriorityWorkQueue priorityWorkQueue;
    private final RateLimiter rateLimiter;
    private final TaskDependencyGraph taskDependencyGraph;
    private final WorkflowCoordinator workflowCoordinator;

    private final HubDatabaseHelper databaseHelper;
    private final NoteLedgerDao noteLedgerDao;
    private final TransactionManager transactionManager;
    private final ExportArchiveWriter exportArchiveWriter;

    private final CheckpointEngine checkpointEngine;
    private final DeltaMerger deltaMerger;
    private final SyncJournal primarySyncJournal;
    private final SyncRecord initialSyncRecord;

    private final FrameBufferCodec frameBufferCodec;
    private final PacketMarshaller packetMarshaller;
    private final SharedSegmentChannel sharedSegmentChannel;
    private final ThumbnailPipeline thumbnailPipeline;
    private final NavigationRouter navigationRouter;
    private final PermissionGate permissionGate;
    private final MainThreadInspector mainThreadInspector;
    private final ExportBroadcastReceiver exportBroadcastReceiver;

    private final SessionAccessGuard sessionAccessGuard;
    private final MetricsAggregator metricsAggregator;
    private final WorkspaceHealthService healthService;

    private final TelemetryFrameParser telemetryFrameParser;
    private final QueryFilterParser queryFilterParser;
    private final RouteShardRouter routeShardRouter;
    private final BinaryPatchApplier binaryPatchApplier;
    private final ConfigAliasResolver configAliasResolver;
    private final RollingTelemetryRing rollingTelemetryRing;
    private final SessionTokenManager sessionTokenManager;
    private final TelemetryTraceBuffer telemetryTraceBuffer;
    private final EventBusDispatcher eventBusDispatcher;
    private final RateWindowCounter rateWindowCounter;
    private final PlaylistExportCoordinator playlistExportCoordinator;
    private final ProfileSyncBridge profileSyncBridge;
    private final CacheSnapshotRestorer cacheSnapshotRestorer;
    private final TransactionalConfigMigrator transactionalConfigMigrator;
    private final AsyncCacheWarmer asyncCacheWarmer;
    private final JournalSegmentStore journalSegmentStore;
    private final WalCheckpointStore walCheckpointStore;
    private final DeepLinkDispatcher deepLinkDispatcher;
    private final DirectCanvasBridge directCanvasBridge;

    private HubWorkspace(Context context) {
        this.appContext = context.getApplicationContext();

        this.playlistManager = new PlaylistManager();
        MediaTrack morningTrack = new MediaTrack("trk-01", "Morning Drive", "Road Atlas", 215_000L);
        MediaTrack eveningTrack = new MediaTrack("trk-02", "Evening Ambient", "Nightline", 184_000L);
        this.playlistManager.addTrack(morningTrack);
        this.playlistManager.addTrack(eveningTrack);
        this.playlistManager.selectTrack(0);

        this.playbackQueue = new PlaybackQueue();
        this.playbackQueue.enqueue(morningTrack);
        this.audioMetadataParser = new AudioMetadataParser();
        this.equalizerProfile = new EqualizerProfile();
        this.subtitleTokenizer = new SubtitleTokenizer();
        this.artworkCache = new ArtworkCache(16);
        this.artworkCache.cacheThumbnail("trk-01", new byte[]{1, 2, 3, 4});

        this.memoryCache = new MemoryLruCache(32);
        this.memoryCache.put("boot.theme", "day_night");
        this.memoryCache.put("boot.region", "cn_east");
        File diskDir = new File(appContext.getCacheDir(), "pockethub-disk");
        this.diskCacheManager = new DiskCacheManager(diskDir);
        this.diskCacheManager.open();
        this.keyDigestIndex = new KeyDigestIndex();
        this.keyDigestIndex.incrementAccessCount("boot");
        this.snapshotBuffer = new SnapshotBuffer();
        this.snapshotBuffer.openMetadataOnly("workspace-boot");
        this.snapshotBuffer.loadPayload("boot:ok");

        this.preferenceStore = new PreferenceStore();
        this.preferenceStore.putSetting("audio.gain", 2);
        this.preferenceStore.putSetting("sync.interval_sec", 60);
        this.preferenceStore.putSetting("export.bitrate", 192);
        this.activeUserProfile = new UserProfile(
                "usr-driver-01",
                "Driver One",
                new ContactInfo("driver@pockethub.local", "backup@pockethub.local"));
        this.configCodec = new ConfigCodec();
        this.profileValidator = new ProfileValidator();

        this.agendaRepository = new AgendaRepository();
        this.agendaRepository.addEvent(new CalendarEvent(
                "evt-01", "Route Briefing", 1_760_000_000_000L, new VenueInfo("Cabin", "Zone-A")));
        this.agendaRepository.addEvent(new CalendarEvent(
                "evt-02", "Service Reminder", 1_760_003_600_000L, new VenueInfo("Garage", "Bay-2")));
        this.recurrenceCalculator = new RecurrenceCalculator();
        this.reminderCoordinator = new ReminderCoordinator();
        this.timeZoneWindow = new TimeZoneWindow();

        this.batchExecutor = new BatchExecutor();
        this.priorityWorkQueue = new PriorityWorkQueue();
        this.priorityWorkQueue.offer(10);
        this.rateLimiter = new RateLimiter(100L, 8);
        this.taskDependencyGraph = new TaskDependencyGraph();
        this.taskDependencyGraph.addNode(new TaskNode("boot", Collections.emptyList()));
        this.taskDependencyGraph.addNode(new TaskNode("hydrate", Collections.singletonList("boot")));
        this.taskDependencyGraph.addNode(new TaskNode("ready", Collections.singletonList("hydrate")));
        this.workflowCoordinator = new WorkflowCoordinator();
        this.workflowCoordinator.markReady();

        this.databaseHelper = new HubDatabaseHelper(appContext);
        this.noteLedgerDao = new NoteLedgerDao(databaseHelper);
        this.transactionManager = new TransactionManager(databaseHelper);
        this.exportArchiveWriter = new ExportArchiveWriter();

        this.checkpointEngine = new CheckpointEngine();
        this.checkpointEngine.begin("boot-ckpt");
        this.checkpointEngine.commitCheckpoint("boot-ckpt");
        this.deltaMerger = new DeltaMerger();
        this.primarySyncJournal = new SyncJournal("workspace-primary");
        this.primarySyncJournal.append("boot:initialized");
        this.initialSyncRecord = new SyncRecord("rec-boot", 1_760_000_000_000L, Arrays.asList("boot", "local"));

        this.frameBufferCodec = new FrameBufferCodec();
        this.packetMarshaller = new PacketMarshaller();
        this.sharedSegmentChannel = new SharedSegmentChannel();
        this.thumbnailPipeline = new ThumbnailPipeline();
        this.navigationRouter = new NavigationRouter();
        this.permissionGate = new PermissionGate();
        this.mainThreadInspector = new MainThreadInspector();
        this.exportBroadcastReceiver = new ExportBroadcastReceiver();

        this.sessionAccessGuard = new SessionAccessGuard();
        this.sessionAccessGuard.issueSession(
                "sess-boot-01", "driver-01", SessionAccessGuard.Role.EDITOR, 3_600_000L, 1_000L);
        this.metricsAggregator = new MetricsAggregator(64);
        this.metricsAggregator.recordDurationMs("workspace_boot", 12L);
        this.healthService = new WorkspaceHealthService(
                playlistManager,
                memoryCache,
                keyDigestIndex,
                agendaRepository,
                rateLimiter,
                checkpointEngine,
                metricsAggregator);

        this.telemetryFrameParser = new TelemetryFrameParser();
        this.queryFilterParser = new QueryFilterParser();
        this.routeShardRouter = new RouteShardRouter();
        this.binaryPatchApplier = new BinaryPatchApplier();
        this.configAliasResolver = new ConfigAliasResolver();
        this.configAliasResolver.defineAlias("audio.default", "audio.cabin");
        this.rollingTelemetryRing = new RollingTelemetryRing();
        this.rollingTelemetryRing.recordSample("boot_ms", 12L);
        this.sessionTokenManager = new SessionTokenManager();
        this.sessionTokenManager.beginSession("driver-01");
        this.telemetryTraceBuffer = new TelemetryTraceBuffer();
        this.telemetryTraceBuffer.recordSpan("boot-span", new byte[]{1, 2});
        this.eventBusDispatcher = new EventBusDispatcher();
        this.rateWindowCounter = new RateWindowCounter(128);
        this.playlistExportCoordinator = new PlaylistExportCoordinator();
        this.profileSyncBridge = new ProfileSyncBridge();
        this.cacheSnapshotRestorer = new CacheSnapshotRestorer();
        this.transactionalConfigMigrator = new TransactionalConfigMigrator();
        this.asyncCacheWarmer = new AsyncCacheWarmer();
        this.journalSegmentStore = new JournalSegmentStore(new File(appContext.getCacheDir(), "pockethub-journal"));
        this.journalSegmentStore.appendAndRollover("boot", "ready");
        this.walCheckpointStore = new WalCheckpointStore(databaseHelper);
        this.walCheckpointStore.initRecord("workspace-meta", "initialized");
        this.deepLinkDispatcher = new DeepLinkDispatcher();
        this.directCanvasBridge = new DirectCanvasBridge();
    }

    public static HubWorkspace init(Context context) {
        if (instance == null) {
            synchronized (HubWorkspace.class) {
                if (instance == null) {
                    instance = new HubWorkspace(context);
                }
            }
        }
        return instance;
    }

    public static HubWorkspace getInstance() {
        HubWorkspace current = instance;
        if (current == null) {
            throw new IllegalStateException("HubWorkspace has not been initialized yet");
        }
        return current;
    }

    public Map<String, Object> collectHealthReport(String tag) {
        return healthService.collectHealthReport(tag);
    }

    public String getCompactHealthBanner() {
        return healthService.formatCompactBanner();
    }

    public PlaylistManager getPlaylistManager() { return playlistManager; }
    public PlaybackQueue getPlaybackQueue() { return playbackQueue; }
    public AudioMetadataParser getAudioMetadataParser() { return audioMetadataParser; }
    public EqualizerProfile getEqualizerProfile() { return equalizerProfile; }
    public SubtitleTokenizer getSubtitleTokenizer() { return subtitleTokenizer; }
    public ArtworkCache getArtworkCache() { return artworkCache; }
    public MemoryLruCache getMemoryCache() { return memoryCache; }
    public DiskCacheManager getDiskCacheManager() { return diskCacheManager; }
    public KeyDigestIndex getKeyDigestIndex() { return keyDigestIndex; }
    public SnapshotBuffer getSnapshotBuffer() { return snapshotBuffer; }
    public PreferenceStore getPreferenceStore() { return preferenceStore; }
    public UserProfile getActiveUserProfile() { return activeUserProfile; }
    public ConfigCodec getConfigCodec() { return configCodec; }
    public ProfileValidator getProfileValidator() { return profileValidator; }
    public AgendaRepository getAgendaRepository() { return agendaRepository; }
    public RecurrenceCalculator getRecurrenceCalculator() { return recurrenceCalculator; }
    public ReminderCoordinator getReminderCoordinator() { return reminderCoordinator; }
    public TimeZoneWindow getTimeZoneWindow() { return timeZoneWindow; }
    public BatchExecutor getBatchExecutor() { return batchExecutor; }
    public PriorityWorkQueue getPriorityWorkQueue() { return priorityWorkQueue; }
    public RateLimiter getRateLimiter() { return rateLimiter; }
    public TaskDependencyGraph getTaskDependencyGraph() { return taskDependencyGraph; }
    public WorkflowCoordinator getWorkflowCoordinator() { return workflowCoordinator; }
    public HubDatabaseHelper getDatabaseHelper() { return databaseHelper; }
    public NoteLedgerDao getNoteLedgerDao() { return noteLedgerDao; }
    public TransactionManager getTransactionManager() { return transactionManager; }
    public ExportArchiveWriter getExportArchiveWriter() { return exportArchiveWriter; }
    public CheckpointEngine getCheckpointEngine() { return checkpointEngine; }
    public DeltaMerger getDeltaMerger() { return deltaMerger; }
    public SyncJournal getPrimarySyncJournal() { return primarySyncJournal; }
    public SyncRecord getInitialSyncRecord() { return initialSyncRecord; }
    public FrameBufferCodec getFrameBufferCodec() { return frameBufferCodec; }
    public PacketMarshaller getPacketMarshaller() { return packetMarshaller; }
    public SharedSegmentChannel getSharedSegmentChannel() { return sharedSegmentChannel; }
    public ThumbnailPipeline getThumbnailPipeline() { return thumbnailPipeline; }
    public NavigationRouter getNavigationRouter() { return navigationRouter; }
    public PermissionGate getPermissionGate() { return permissionGate; }
    public MainThreadInspector getMainThreadInspector() { return mainThreadInspector; }
    public ExportBroadcastReceiver getExportBroadcastReceiver() { return exportBroadcastReceiver; }
    public SessionAccessGuard getSessionAccessGuard() { return sessionAccessGuard; }
    public MetricsAggregator getMetricsAggregator() { return metricsAggregator; }
    public WorkspaceHealthService getHealthService() { return healthService; }
    public TelemetryFrameParser getTelemetryFrameParser() { return telemetryFrameParser; }
    public QueryFilterParser getQueryFilterParser() { return queryFilterParser; }
    public RouteShardRouter getRouteShardRouter() { return routeShardRouter; }
    public BinaryPatchApplier getBinaryPatchApplier() { return binaryPatchApplier; }
    public ConfigAliasResolver getConfigAliasResolver() { return configAliasResolver; }
    public RollingTelemetryRing getRollingTelemetryRing() { return rollingTelemetryRing; }
    public SessionTokenManager getSessionTokenManager() { return sessionTokenManager; }
    public TelemetryTraceBuffer getTelemetryTraceBuffer() { return telemetryTraceBuffer; }
    public EventBusDispatcher getEventBusDispatcher() { return eventBusDispatcher; }
    public RateWindowCounter getRateWindowCounter() { return rateWindowCounter; }
    public PlaylistExportCoordinator getPlaylistExportCoordinator() { return playlistExportCoordinator; }
    public ProfileSyncBridge getProfileSyncBridge() { return profileSyncBridge; }
    public CacheSnapshotRestorer getCacheSnapshotRestorer() { return cacheSnapshotRestorer; }
    public TransactionalConfigMigrator getTransactionalConfigMigrator() { return transactionalConfigMigrator; }
    public AsyncCacheWarmer getAsyncCacheWarmer() { return asyncCacheWarmer; }
    public JournalSegmentStore getJournalSegmentStore() { return journalSegmentStore; }
    public WalCheckpointStore getWalCheckpointStore() { return walCheckpointStore; }
    public DeepLinkDispatcher getDeepLinkDispatcher() { return deepLinkDispatcher; }
    public DirectCanvasBridge getDirectCanvasBridge() { return directCanvasBridge; }
}
