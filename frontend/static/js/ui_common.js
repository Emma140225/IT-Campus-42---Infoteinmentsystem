/**
 * ui_common.js | @SvSe
 * Gemeinsame Basis-Helfer für Monitor (/) und Admin-Dashboard (/admin):
 * XSS-sichere DOM-Erzeugung, Theme-Steuerung, Zeitformatierung und API-Requests.
 */
// Kapselt alle UI-Basisfunktionen in einer IIFE, um den globalen Namensraum sauber zu halten
(function (global) {
    "use strict";

    // Schlüssel für die Speicherung des gewählten Farbschemas im localStorage
    const THEME_STORAGE_KEY = "nexuslive_theme";

    /** Erzeugt ein DOM-Element mit optionaler CSS-Klasse und sicherem Textinhalt. */
    function createEl(tagName, className = "", text = "") {
        const element = document.createElement(tagName);
        if (className) {
            element.className = className;
        }
        if (text !== "") {
            element.textContent = text;
        }
        return element;
    }

    /** Wendet das gewählte Theme (light oder dark) an und speichert es optional. */
    function applyTheme(theme, toggleButton = null, persist = false) {
        const isLight = theme === "light";
        if (isLight) {
            document.documentElement.setAttribute("data-theme", "light");
        } else {
            document.documentElement.removeAttribute("data-theme");
        }

        if (toggleButton) {
            toggleButton.textContent = isLight ? "Dunkel" : "Hell";
            toggleButton.setAttribute(
                "aria-label",
                isLight ? "Zum dunklen Design wechseln" : "Zum hellen Design wechseln",
            );
        }

        if (persist) {
            try {
                window.localStorage.setItem(THEME_STORAGE_KEY, isLight ? "light" : "dark");
            } catch (_) {
                // Storage im Kiosk-Modus eventuell gesperrt
            }
        }
    }

    /** Initialisiert Theme aus URL-Query (?theme=light|dark) oder localStorage. */
    function initializeTheme(toggleButton = null) {
        const params = new URLSearchParams(window.location.search);
        const queryTheme = params.get("theme");
        let initialTheme = "dark";

        if (queryTheme === "light" || queryTheme === "dark") {
            initialTheme = queryTheme;
        } else {
            try {
                const stored = window.localStorage.getItem(THEME_STORAGE_KEY);
                if (stored === "light" || stored === "dark") {
                    initialTheme = stored;
                }
            } catch (_) {
                // Fallback auf dunkles Standard-Theme
            }
        }

        // Gewähltes Theme anwenden (ohne direkt zu speichern)
        applyTheme(initialTheme, toggleButton, false);

        // Klick-Handler für den Theme-Umschalter registrieren
        if (toggleButton) {
            toggleButton.addEventListener("click", () => {
                const isLight = document.documentElement.getAttribute("data-theme") === "light";
                applyTheme(isLight ? "dark" : "light", toggleButton, true);
            });
        }
    }

    /** Formatiert einen ISO-Zeitstempel lesbar in Europe/Berlin. */
    function formatTimestamp(isoString) {
        if (!isoString) {
            return "—";
        }
        const parsed = new Date(isoString);
        if (Number.isNaN(parsed.getTime())) {
            return "—";
        }
        return parsed.toLocaleString("de-DE", {
            timeZone: "Europe/Berlin",
            day: "2-digit",
            month: "2-digit",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
        });
    }

    /** Liest strukturierte FastAPI-Fehlermeldungen (400, 404, 422, 503) aus. */
    async function extractApiError(response) {
        let detail = "";
        try {
            const body = await response.json();
            if (typeof body.detail === "string") {
                detail = body.detail;
            } else if (Array.isArray(body.detail)) {
                detail = body.detail
                    .map((item) => item.msg || JSON.stringify(item))
                    .join("; ");
            }
        } catch (_) {
            // Antwort enthält kein JSON
        }

        if (detail) {
            return `Fehler (${response.status}): ${detail}`;
        }
        if (response.status === 404) {
            return "Fehler (404): Der angeforderte Datensatz wurde nicht gefunden.";
        }
        if (response.status === 503) {
            return "Fehler (503): Datenbankverbindung derzeit nicht verfügbar.";
        }
        if (response.status === 422 || response.status === 400) {
            return `Fehler (${response.status}): Ungültige Eingabedaten.`;
        }
        return `Anfrage fehlgeschlagen (HTTP ${response.status}).`;
    }

    /** Führt einen JSON-API-Request aus und wirft bei HTTP-Fehlern eine lesbare Meldung. */
    async function apiRequest(url, options = {}) {
        const headers = { Accept: "application/json", ...(options.headers || {}) };
        if (options.body !== undefined) {
            headers["Content-Type"] = "application/json";
        }
        const response = await window.fetch(url, {
            ...options,
            headers,
            cache: "no-store",
        });
        if (!response.ok) {
            throw new Error(await extractApiError(response));
        }
        if (response.status === 204) {
            return null;
        }
        return response.json();
    }

    // Öffentliche API für Monitor- und Admin-Skripte exportieren
    global.NexusUI = {
        createEl,
        applyTheme,
        initializeTheme,
        formatTimestamp,
        extractApiError,
        apiRequest,
    };
})(window);
