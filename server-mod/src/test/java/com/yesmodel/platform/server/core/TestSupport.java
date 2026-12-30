package com.yesmodel.platform.server.core;

import com.electronwill.nightconfig.core.CommentedConfig;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpHandler;
import com.sun.net.httpserver.HttpServer;
import com.yesmodel.platform.server.config.ServerSettings;
import java.io.IOException;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.time.Clock;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Function;

final class TestSupport {
    static final String SECRET = "ysm_stage3_server_secret_0123456789abcdef";
    static final UUID PLAYER = UUID.fromString("123e4567-e89b-12d3-a456-426614174000");
    static final UUID PLAYER2 = UUID.fromString("223e4567-e89b-12d3-a456-426614174001");

    private TestSupport() {}

    static final class CapturingLog implements PlatformLog, AutoCloseable {
        final List<String> records = new CopyOnWriteArrayList<>();

        @Override
        public void info(String message) {
            records.add("INFO " + message);
        }

        @Override
        public void warn(String message) {
            records.add("WARN " + message);
        }

        @Override
        public void debug(String message) {
            records.add("DEBUG " + message);
        }

        @Override
        public void error(String message) {
            records.add("ERROR " + message);
        }

        String allText() {
            return String.join("\n", records);
        }

        long warningCount() {
            return records.stream().filter(line -> line.startsWith("WARN ")).count();
        }

        long errorCount() {
            return records.stream().filter(line -> line.startsWith("ERROR ")).count();
        }

        @Override
        public void close() {
            // nothing to release
        }
    }

    static final class MutableClock extends Clock {
        private final AtomicLong millis = new AtomicLong(1_700_000_000_000L);

        void advance(long deltaMillis) {
            millis.addAndGet(deltaMillis);
        }

        @Override
        public ZoneId getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return Instant.ofEpochMilli(millis.get());
        }

        @Override
        public long millis() {
            return millis.get();
        }
    }

    static final class StubServer implements AutoCloseable {
        private final HttpServer server;
        private final ExecutorService executor;

        StubServer(HttpHandler handler) throws IOException {
            this.server = HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"), 0), 0);
            this.server.createContext("/", handler);
            this.executor = Executors.newCachedThreadPool(runnable -> {
                Thread thread = new Thread(runnable, "stub-backend-http");
                thread.setDaemon(true);
                return thread;
            });
            this.server.setExecutor(executor);
            this.server.start();
        }

        String baseUrl() {
            return "http://127.0.0.1:" + server.getAddress().getPort();
        }

        @Override
        public void close() {
            server.stop(0);
            executor.shutdownNow();
        }
    }

    static final class FakeHost implements ServerHost {
        boolean onlineMode = true;
        boolean runInline = true;
        final List<Runnable> pendingTasks = new ArrayList<>();
        final List<String> opsNotices = new ArrayList<>();
        final Map<String, OnlinePlayer> players = new LinkedHashMap<>();
        int notifyOpsCalls = 0;

        void addPlayer(OnlinePlayer player) {
            players.put(player.name().toLowerCase(Locale.ROOT), player);
        }

        @Override
        public boolean isOnlineMode() {
            return onlineMode;
        }

        @Override
        public void executeOnServerThread(Runnable task) {
            if (runInline) {
                task.run();
            } else {
                pendingTasks.add(task);
            }
        }

        @Override
        public void notifyOps(String message) {
            notifyOpsCalls++;
            opsNotices.add(message);
        }

        @Override
        public OnlinePlayer findOnlinePlayer(String name) {
            return name == null ? null : players.get(name.toLowerCase(Locale.ROOT));
        }

        void drainTasks() {
            List<Runnable> copy = new ArrayList<>(pendingTasks);
            pendingTasks.clear();
            for (Runnable task : copy) {
                task.run();
            }
        }
    }

    static final class FakeGateway implements LookupGateway {
        boolean remoteEnabled = true;
        Function<UUID, CompletableFuture<LookupResult>> lookupHandler =
                uuid -> CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        CompletableFuture<LookupResult> probeFuture =
                CompletableFuture.completedFuture(LookupResult.success(List.of(), 1L));
        LookupStats stats = LookupStats.EMPTY;
        int cached = 0;
        final List<UUID> lookupCalls = new ArrayList<>();
        final List<Boolean> forceFlags = new ArrayList<>();
        int probeCalls = 0;
        final AtomicBoolean closed = new AtomicBoolean(false);

        @Override
        public boolean isRemoteEnabled() {
            return remoteEnabled;
        }

        @Override
        public CompletableFuture<LookupResult> lookup(UUID uuid, boolean forceRefresh) {
            lookupCalls.add(uuid);
            forceFlags.add(forceRefresh);
            return lookupHandler.apply(uuid);
        }

        @Override
        public CompletableFuture<LookupResult> probe() {
            probeCalls++;
            return probeFuture;
        }

        @Override
        public LookupStats stats() {
            return stats;
        }

        @Override
        public int cachedEntries() {
            return cached;
        }

        @Override
        public void close() {
            closed.set(true);
        }
    }

    static ServerSettings settings(Object... keyValues) {
        CommentedConfig config = CommentedConfig.inMemory();
        for (int i = 0; i + 1 < keyValues.length; i += 2) {
            config.set((String) keyValues[i], keyValues[i + 1]);
        }
        ServerSettings settings = ServerSettings.from(config);
        if (!settings.problems().isEmpty()) {
            throw new AssertionError("unexpected config problems: " + settings.problems());
        }
        return settings;
    }

    static ServerSettings defaults(String baseUrl) {
        return settings(
                ServerSettings.KEY_API_BASE_URL,
                baseUrl,
                ServerSettings.KEY_API_KEY,
                SECRET,
                ServerSettings.KEY_LOOKUP_TIMEOUT_SECONDS,
                2,
                ServerSettings.KEY_CACHE_SECONDS,
                60,
                ServerSettings.KEY_FAILURE_CACHE_SECONDS,
                0,
                ServerSettings.KEY_MAX_CONCURRENT_REQUESTS,
                2,
                ServerSettings.KEY_MAX_QUEUED_REQUESTS,
                32);
    }

    static void respondJson(HttpExchange exchange, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(java.nio.charset.StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        exchange.sendResponseHeaders(status, bytes.length);
        try (OutputStream out = exchange.getResponseBody()) {
            out.write(bytes);
        }
        exchange.close();
    }

    static String requestedUuid(HttpExchange exchange) {
        String path = exchange.getRequestURI().getPath();
        int index = path.indexOf("/lookup/");
        return index < 0 ? "" : path.substring(index + "/lookup/".length());
    }

    static String jsonFor(String uuid, String... models) {
        return "{\"uuid\":\"" + uuid + "\",\"models\":[" + String.join(",", models) + "]}";
    }

    static byte[] validYsmBytes(byte[] payload) {
        byte[] out = new byte[24 + payload.length];
        out[0] = 'Y';
        out[1] = 'S';
        out[2] = 'G';
        out[3] = 'P';
        out[7] = 1; // version 1, big-endian
        System.arraycopy(payload, 0, out, 24, payload.length);
        return out;
    }

    static String sha256(byte[] bytes) {
        try {
            return java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (java.security.NoSuchAlgorithmException ex) {
            throw new AssertionError(ex);
        }
    }

    static AuthorizedModel uploadArtifact(long id, String name, String version, byte[] content) {
        return new AuthorizedModel(
                id,
                name,
                version,
                "upload",
                content.length,
                sha256(content),
                "/api/server/models/" + id + "/download?player_uuid=" + PLAYER,
                true);
    }

    static String artifactJson(AuthorizedModel model) {
        return "{\"id\":" + model.id()
                + ",\"name\":\"" + model.name().replace("\"", "\\\"") + "\""
                + ",\"version\":\"" + model.version().replace("\"", "\\\"") + "\""
                + ",\"source_type\":\"" + model.sourceType() + "\""
                + ",\"file_size\":" + model.fileSize()
                + ",\"sha256_hash\":\"" + model.sha256Hash() + "\""
                + ",\"download_url\":\"" + model.downloadUrl().replace("\"", "\\\"") + "\""
                + ",\"requires_api_key\":" + model.requiresApiKey() + "}";
    }

    /** Deterministic manual scheduler for async provisioning/reload state-machine tests. */
    static final class ManualScheduler implements ServerScheduler {
        private static final class Task {
            final long dueMillis;
            final long sequence;
            final Runnable runnable;

            Task(long dueMillis, long sequence, Runnable runnable) {
                this.dueMillis = dueMillis;
                this.sequence = sequence;
                this.runnable = runnable;
            }
        }

        private final java.util.PriorityQueue<Task> queue = new java.util.PriorityQueue<>(
                java.util.Comparator.comparingLong((Task task) -> task.dueMillis).thenComparingLong(task -> task.sequence));
        private long now;
        private long sequence;
        private boolean closed;
        int executed;

        @Override
        public void runOnServerThread(Runnable task) {
            if (!closed) {
                queue.add(new Task(now, sequence++, task));
            }
        }

        @Override
        public void runLaterOnServerThread(Runnable task, long delayMillis) {
            if (!closed) {
                queue.add(new Task(now + Math.max(0L, delayMillis), sequence++, task));
            }
        }

        void advance(long millis) {
            now += Math.max(0L, millis);
            runDue();
        }

        void runDue() {
            while (true) {
                Task task = queue.peek();
                if (task == null || task.dueMillis > now) {
                    return;
                }
                queue.poll();
                executed++;
                task.runnable.run();
            }
        }

        int pendingTasks() {
            return queue.size();
        }

        @Override
        public void close() {
            closed = true;
            queue.clear();
        }
    }

    /** Fake YSM native command bridge: records exact command strings and can simulate async reload / failures. */
    static final class FakeYsmBridge implements YsmCommandBridge {
        boolean available = true;
        String version = "2.6.5-forge+mc1.20.1";
        boolean autoCompleteReload = true;
        boolean busyFirstReload = false;
        boolean failAuthCommands = false;
        final List<String> commands = new java.util.ArrayList<>();
        List<String> pendingReloadFeedback;
        int reloadDispatches;
        int busyCount;

        @Override
        public boolean isAvailable() {
            return available;
        }

        @Override
        public String version() {
            return version;
        }

        @Override
        public int dispatch(String command, List<String> feedback) {
            commands.add(command);
            if ("ysm model reload".equals(command)) {
                reloadDispatches++;
                if (busyFirstReload && busyCount == 0) {
                    busyCount++;
                    feedback.add("§6§l[§aYSM§6§l] §eThere is one another reloading task in progress.");
                    return 1;
                }
                feedback.add("§6§l【§aYSM§6§l】§eStarting to reload...");
                if (autoCompleteReload) {
                    feedback.add("§6§l【§aYSM§6§l】§eAll models have been reloaded, use time: 1.00ms");
                } else {
                    pendingReloadFeedback = feedback;
                }
                return 1;
            }
            if (command.startsWith("ysm auth ")) {
                if (failAuthCommands) {
                    feedback.add("§6§l[§aYSM§6§l] §r'" + command + "' is not exist");
                    return 1;
                }
                if (command.contains(" add ")) {
                    feedback.add("Add model for player");
                } else {
                    feedback.add("Remove model for player");
                }
                return 1;
            }
            feedback.add("Unknown or incomplete command");
            return 0;
        }

        void completePendingReload() {
            if (pendingReloadFeedback != null) {
                pendingReloadFeedback.add("§6§l【§aYSM§6§l】§eAll models have been reloaded, use time: 12.34ms");
            }
        }

        void failPendingReload() {
            if (pendingReloadFeedback != null) {
                pendingReloadFeedback.add("§6§l【§aYSM§6§l】§c重载模型失败");
            }
        }
    }
}
