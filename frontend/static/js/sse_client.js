/**
 * sse_client.js | @SvSe
 * Verwaltet die Server-Sent-Events-Verbindung (/events) für den Flur-Monitor
 * mit kontrolliertem Backoff-Reconnect und fehlertolerantem JSON-Parsing.
 */
// Klasse zur Verwaltung der Echtzeit-Verbindung über Server-Sent Events (SSE)
class TerminalSSEClient {
    // Initialisiert Endpunkt, Callback-Funktionen und Backoff-Parameter für Reconnects
    constructor(endpoint = "/events", callbacks = {}) {
        this.endpoint = endpoint;
        this.callbacks = {
            onDataUpdated: callbacks.onDataUpdated || (() => {}),
            onConfigUpdated: callbacks.onConfigUpdated || (() => {}),
            onStaticUpdated: callbacks.onStaticUpdated || (() => {}),
            onConnectionChange: callbacks.onConnectionChange || (() => {}),
        };
        this.eventSource = null;
        this.reconnectTimer = null;
        this.reconnectDelayMs = 2000;
        this.maxReconnectDelayMs = 15000;
        this.isDisconnected = false;
    }

    /** Öffnet die SSE-Verbindung und registriert alle Vertrags-Event-Listener. */
    connect() {
        this.isDisconnected = false;
        this._clearReconnectTimer();

        if (this.eventSource) {
            this.eventSource.close();
            this.eventSource = null;
        }

        // Neue EventSource-Instanz für den SSE-Stream anlegen
        const source = new EventSource(this.endpoint);
        this.eventSource = source;

        // Event-Handler bei erfolgreicher Verbindungsaufnahme: Backoff zurücksetzen
        source.onopen = () => {
            this._clearReconnectTimer();
            this.reconnectDelayMs = 2000;
            this.callbacks.onConnectionChange(true);
        };

        // Event-Handler für aktualisierte Modul-Daten
        source.addEventListener("data_updated", (event) => {
            const payload = this._parseEventData(event, "data_updated");
            if (payload !== null) {
                this.callbacks.onDataUpdated(payload);
            }
        });

        // Event-Handler für geänderte Kachel- oder Modul-Konfigurationen
        source.addEventListener("config_updated", (event) => {
            const payload = this._parseEventData(event, "config_updated");
            if (payload !== null) {
                this.callbacks.onConfigUpdated(payload);
            }
        });

        // Event-Handler für Änderungen an statischen Hinweisen oder Geburtstagen
        source.addEventListener("static_updated", (event) => {
            const payload = this._parseEventData(event, "static_updated");
            if (payload !== null) {
                this.callbacks.onStaticUpdated(payload);
            }
        });

        // Event-Handler bei Verbindungsabbruch: Verbindung schließen und Reconnect planen
        source.onerror = () => {
            this.callbacks.onConnectionChange(false);
            if (this.eventSource) {
                this.eventSource.close();
                this.eventSource = null;
            }
            if (!this.isDisconnected) {
                this._scheduleReconnect();
            }
        };
    }

    /** Beendet die SSE-Verbindung sauber und verhindert weitere Reconnect-Versuche. */
    disconnect() {
        this.isDisconnected = true;
        this._clearReconnectTimer();
        if (this.eventSource) {
            this.eventSource.close();
            this.eventSource = null;
        }
        this.callbacks.onConnectionChange(false);
    }

    /** Parst ein SSE-Datenfeld sicher und protokolliert defektes JSON ohne Absturz. */
    _parseEventData(event, eventName) {
        try {
            return JSON.parse(event.data);
        } catch (error) {
            console.warn(`[SSE] Ungültiges JSON für Event '${eventName}' ignoriert:`, error);
            return null;
        }
    }

    /** Plant einen einzelnen Reconnect-Timer mit exponentiellem Backoff. */
    _scheduleReconnect() {
        this._clearReconnectTimer();
        const delay = this.reconnectDelayMs;
        this.reconnectDelayMs = Math.min(this.reconnectDelayMs * 2, this.maxReconnectDelayMs);
        this.reconnectTimer = window.setTimeout(() => {
            this.reconnectTimer = null;
            if (!this.isDisconnected) {
                this.connect();
            }
        }, delay);
    }

    /** Löscht einen eventuell laufenden Reconnect-Timer. */
    _clearReconnectTimer() {
        if (this.reconnectTimer !== null) {
            window.clearTimeout(this.reconnectTimer);
            this.reconnectTimer = null;
        }
    }
}

// Klasse global im Browser-Window-Objekt bereitstellen
window.TerminalSSEClient = TerminalSSEClient;

window.addEventListener('pagehide', () => {
       if (window.sseClient && window.sseClient.eventSource) {
           window.sseClient.eventSource.close();
       }
   });