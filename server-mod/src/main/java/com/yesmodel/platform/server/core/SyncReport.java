package com.yesmodel.platform.server.core;

import java.util.ArrayList;
import java.util.List;

/** Safe summary of one player sync / rescan batch; never contains API keys, raw response bodies or local paths. */
public record SyncReport(
        boolean success,
        int desiredModels,
        int readyModels,
        int downloadedModels,
        int reusedModels,
        int removedFiles,
        int addedGrants,
        int removedGrants,
        int errors,
        boolean reloadRequested,
        String message,
        List<String> errorMessages) {

    public SyncReport {
        message = message == null ? "" : message;
        errorMessages = errorMessages == null ? List.of() : List.copyOf(errorMessages);
    }

    public static SyncReport failure(String message) {
        return new SyncReport(false, 0, 0, 0, 0, 0, 0, 0, 1, false, message, List.of(message));
    }

    public String summary() {
        return "success=" + success
                + " desired=" + desiredModels
                + " ready=" + readyModels
                + " downloaded=" + downloadedModels
                + " reused=" + reusedModels
                + " removedFiles=" + removedFiles
                + " addedGrants=" + addedGrants
                + " removedGrants=" + removedGrants
                + " errors=" + errors
                + " reloadRequested=" + reloadRequested
                + (message.isEmpty() ? "" : " message=" + message);
    }

    public static final class Builder {
        private boolean success = true;
        private int desired;
        private int ready;
        private int downloaded;
        private int reused;
        private int removedFiles;
        private int addedGrants;
        private int removedGrants;
        private boolean reloadRequested;
        private final List<String> errors = new ArrayList<>();
        private final List<String> messages = new ArrayList<>();

        public void desired(int count) {
            this.desired = count;
        }

        public void ready() {
            ready++;
        }

        public void downloaded() {
            downloaded++;
        }

        public void reused() {
            reused++;
        }

        public void removedFile() {
            removedFiles++;
        }

        public void addedGrant() {
            addedGrants++;
        }

        public void removedGrant() {
            removedGrants++;
        }

        public void reloadRequested() {
            reloadRequested = true;
        }

        public void error(String safeMessage) {
            errors.add(safeMessage);
        }

        public void message(String safeMessage) {
            messages.add(safeMessage);
        }

        public int desiredCount() {
            return desired;
        }

        public int readyCount() {
            return ready;
        }

        public int downloadedCount() {
            return downloaded;
        }

        public int reusedCount() {
            return reused;
        }

        public int removedFilesCount() {
            return removedFiles;
        }

        public int addedGrantsCount() {
            return addedGrants;
        }

        public int removedGrantsCount() {
            return removedGrants;
        }

        public int errorCount() {
            return errors.size();
        }

        public SyncReport build() {
            success = errors.isEmpty();
            String message = messages.isEmpty() ? "" : String.join("；", messages);
            return new SyncReport(
                    success,
                    desired,
                    ready,
                    downloaded,
                    reused,
                    removedFiles,
                    addedGrants,
                    removedGrants,
                    errors.size(),
                    reloadRequested,
                    message,
                    errors);
        }
    }
}
