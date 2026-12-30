package com.yesmodel.platform.server.core;

import java.util.ArrayList;
import java.util.List;

/** Result of one cleanup due-check / cancel operation; text is safe to log/display and never contains API keys. */
public record CleanupReport(
        boolean success,
        int pendingChecked,
        int cleanedModels,
        int removedFiles,
        int removedGrants,
        int deferred,
        int errors,
        boolean reloadRequested,
        String message,
        List<String> errorMessages) {
    public CleanupReport {
        message = message == null ? "" : message;
        errorMessages = errorMessages == null ? List.of() : List.copyOf(errorMessages);
    }

    public static CleanupReport failure(String message) {
        return new CleanupReport(false, 0, 0, 0, 0, 0, 1, false, message, List.of(message));
    }

    public String summary() {
        return "success=" + success
                + " pendingChecked=" + pendingChecked
                + " cleanedModels=" + cleanedModels
                + " removedFiles=" + removedFiles
                + " removedGrants=" + removedGrants
                + " deferred=" + deferred
                + " errors=" + errors
                + " reloadRequested=" + reloadRequested
                + (message.isEmpty() ? "" : " message=" + message);
    }

    public static final class Builder {
        private boolean success = true;
        private int pendingChecked;
        private int cleanedModels;
        private int removedFiles;
        private int removedGrants;
        private int deferred;
        private boolean reloadRequested;
        private final List<String> errors = new ArrayList<>();
        private final List<String> messages = new ArrayList<>();

        public void pendingChecked(int count) {
            this.pendingChecked = count;
        }

        public void cleanedModel() {
            cleanedModels++;
        }

        public void removedFile() {
            removedFiles++;
        }

        public void removedGrant() {
            removedGrants++;
        }

        public void deferred() {
            deferred++;
        }

        public void error(String safeMessage) {
            errors.add(safeMessage);
        }

        public void message(String safeMessage) {
            if (safeMessage != null && !safeMessage.isBlank()) {
                messages.add(safeMessage);
            }
        }

        public void reloadRequested() {
            reloadRequested = true;
        }

        public int errorCount() {
            return errors.size();
        }

        public int deferredCount() {
            return deferred;
        }

        public int cleanedModelCount() {
            return cleanedModels;
        }

        public List<String> errorMessages() {
            return new ArrayList<>(errors);
        }

        public CleanupReport build(boolean successFlag) {
            String message = String.join("；", messages);
            return new CleanupReport(
                    successFlag && errors.isEmpty(),
                    pendingChecked,
                    cleanedModels,
                    removedFiles,
                    removedGrants,
                    deferred,
                    errors.size(),
                    reloadRequested,
                    message,
                    errors);
        }
    }
}
