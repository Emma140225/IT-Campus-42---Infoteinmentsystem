/**
 * sse_client.js
 * Verwaltet die Server-Sent-Events-Verbindung (/events) für den Flur-Monitor.
 */
class TerminalSSEClient {
    constructor(endpoint = "/events", callbacks = {}) {
        this.endpoint = endpoint;
        this.callbacks = {
            onDataUpdated: callbacks.onDataUpdated || (() => window.location.reload()),
            onConfigUpdated: callbacks.onConfigUpdated || (() => window.location.reload()),
            onStaticUpdated: callbacks.onStaticUpdated || (() => window.location.reload()),
            onConnectionChange: callbacks.onConnectionChange || (() => {}),
        };
        this.eventSource = null;
        this.reconnectDelayMs = 2000;
        this.maxReconnectDelayMs = 15000;
    }

    connect() {
        if (this.eventSource) {
            this.eventSource.close();
        }

        this.eventSource = new EventSource(this.endpoint);

        this.eventSource.onopen = () => {
            console.info("[SSE] Verbunden mit", this.endpoint);
            this.reconnectDelayMs = 2000;
            this.callbacks.onConnectionChange(true);
        };

        this.eventSource.addEventListener("data_updated", (event) => {
            const payload = JSON.parse(event.data);
            this.callbacks.onDataUpdated(payload);
        });

        this.eventSource.addEventListener("config_updated", (event) => {
            const payload = JSON.parse(event.data);
            this.callbacks.onConfigUpdated(payload);
        });

        this.eventSource.addEventListener("static_updated", (event) => {
            const payload = JSON.parse(event.data);
            this.callbacks.onStaticUpdated(payload);
        });

        this.eventSource.onerror = () => {
            console.warn("[SSE] Verbindung unterbrochen – Reconnect in", this.reconnectDelayMs, "ms");
            this.callbacks.onConnectionChange(false);
            this.eventSource.close();

            setTimeout(() => {
                this.connect();
            }, this.reconnectDelayMs);

            this.reconnectDelayMs = Math.min(this.reconnectDelayMs * 2, this.maxReconnectDelayMs);
        };
    }
}

window.TerminalSSEClient = TerminalSSEClient;