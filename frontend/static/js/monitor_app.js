/**
 * monitor_app.js | @SvSe
 * Steuert den Flur-Monitor (/) im festen 2x2-Raster ohne Scrollbalken:
 * - Kachel 1: IT-Sicherheit & News (BSI, Heise)
 * - Kachel 2: Mobilität & Wetter (immer die nächsten 5 VGN-Busse/Bahnen + Wetter mit Hintergrundbild)
 * - Kachel 3: Campus-Infos & Hinweise (statische Einträge aus /admin)
 * - Kachel 4: Humor, Satire & Witz (Witz des Tages, Spruch des Tages, Fake News, Postillon)
 * - Auto-Fit-Skalierung: Verkleinert den Schriftsatz automatisch bei viel Inhalt, damit nichts abschneidet
 * - Permanenter Banner unten mit 3 Eskalationsstufen & ruhiger Laufgeschwindigkeit
 */
(function () {
    "use strict";

    const { createEl, initializeTheme, apiRequest } = window.NexusUI;
    const { renderSlideNode } = window.NexusTileRenderers;

    const REFRESH_DEBOUNCE_MS = 180;
    const WATCHDOG_FALLBACK_POLL_MS = 180000; // 3 Minuten Sicherheits-Sync falls SSE unbemerkt hängt
    const ROTATION_STEP_MS = 15000; // 4 Kacheln * 15s = 60s Anzeigedauer je Kachel
    const TRANSITION_DURATION_MS = 450;
    const ITEMS_PER_LIST_SLIDE = 2;
    const VGN_ITEMS_PER_SLIDE = 5;
    const PAIRS_PER_KV_SLIDE = 4;

    const CATEGORY_LABELS = {
        birthday: "Geburtstag",
        announcement: "Haustermin",
        info: "Hinweis",
    };

    const SLOT_DEFINITIONS = [
        {
            id: "it-security-news",
            title: "IT-Sicherheit & News",
            emptyText: "Aktuell liegen keine IT-Sicherheitsmeldungen oder Heise-News vor.",
        },
        {
            id: "mobility-weather",
            title: "Mobilität & Wetter",
            emptyText: "Aktuell liegen keine VGN-Abfahrten oder Wetterdaten vor.",
        },
        {
            id: "campus-notices",
            title: "Campus-Infos & Hinweise",
            emptyText: "Aktuell sind keine Campus-Hinweise, Termine oder Geburtstage hinterlegt.",
        },
        {
            id: "humor-satire",
            title: "Humor, Satire & Witz",
            emptyText: "Aktuell sind keine Witze, Zitate oder Satire-Meldungen vorhanden.",
        },
    ];

    // Deklarative Zuordnung der aktiven Backend-Module auf die 4 Themen-Kacheln
    const SLOT_ROUTING_RULES = [
        {
            slotIndex: 0,
            keywords: ["bsi", "cert", "sicherheit", "heise", "it-news"],
            accentClass: "",
            itemsPerSlide: ITEMS_PER_LIST_SLIDE,
        },
        {
            slotIndex: 1,
            keywords: ["vgn", "abfahrt"],
            accentClass: "",
            itemsPerSlide: VGN_ITEMS_PER_SLIDE, // Immer die nächsten 5 Busse/Abfahrten gemeinsam
        },
        {
            slotIndex: 1,
            keywords: ["weather", "wetter"],
            accentClass: "",
            itemsPerSlide: ITEMS_PER_LIST_SLIDE,
        },
        {
            slotIndex: 3,
            keywords: ["witz", "zitat", "spruch", "static", "fake", "postillon", "satire"],
            accentClass: "accent-satire",
            itemsPerSlide: ITEMS_PER_LIST_SLIDE,
        },
    ];

    const gridElement = document.getElementById("dashboard-grid");
    const statusPillElement = document.getElementById("connection-status");
    const statusLabelElement = document.getElementById("status-label");
    const liveTimeElement = document.getElementById("live-time");
    const liveDateElement = document.getElementById("live-date");
    const bannerElement = document.getElementById("escalation-banner");
    const tickerLabelElement = document.getElementById("ticker-label");
    const tickerContentElement = document.getElementById("ticker-content");
    const themeToggleButton = document.getElementById("theme-toggle");

    const urlParams = new URLSearchParams(window.location.search);
    const ninaPreviewMode = (urlParams.get("nina") || "").toLowerCase();

    const slotStates = SLOT_DEFINITIONS.map((def) => ({
        id: def.id,
        title: def.title,
        emptyText: def.emptyText,
        slides: [],
        currentIndex: 0,
        dom: null,
        transitionTimer: null,
    }));

    let nextRotationSlot = 0;
    let rotationIntervalId = null;
    let watchdogIntervalId = null;
    let refreshTimer = null;
    let isFetching = false;
    let hasRenderedOnce = false;
    let sseConnected = false;
    let lastTickerSignature = "";

    /** Aktualisiert Uhrzeit und Datum im Header in der Zeitzone Europe/Berlin. */
    function updateClock() {
        const now = new Date();
        if (liveTimeElement) {
            liveTimeElement.textContent = now.toLocaleTimeString("de-DE", {
                timeZone: "Europe/Berlin",
                hour: "2-digit",
                minute: "2-digit",
                second: "2-digit",
            });
        }
        if (liveDateElement) {
            liveDateElement.textContent = now.toLocaleDateString("de-DE", {
                timeZone: "Europe/Berlin",
                weekday: "short",
                day: "2-digit",
                month: "2-digit",
                year: "numeric",
            });
        }
    }

    /** Setzt den Verbindungsstatus im Header (ok, stale, error). */
    function setConnectionStatus(state, label) {
        if (!statusPillElement || !statusLabelElement) {
            return;
        }
        statusPillElement.classList.remove("status-ok", "status-stale", "status-error");
        statusPillElement.classList.add(`status-${state}`);
        statusLabelElement.textContent = label;
    }

    /** Teilt ein Array in gleich große Seiten ohne Restverlust auf. */
    function chunkArray(items, chunkSize) {
        const chunks = [];
        for (let index = 0; index < items.length; index += chunkSize) {
            chunks.push(items.slice(index, index + chunkSize));
        }
        return chunks;
    }

    /** Verwebt mehrere Slide-Listen reihum (Round-Robin), damit jede Quelle regelmäßig dran kommt. */
    function interleaveDeckLists(deckLists) {
        const nonEmpty = deckLists.filter((list) => list.length > 0);
        if (nonEmpty.length === 0) {
            return [];
        }
        const merged = [];
        const maxLength = Math.max(...nonEmpty.map((list) => list.length));
        for (let idx = 0; idx < maxLength; idx += 1) {
            for (const list of nonEmpty) {
                if (idx < list.length) {
                    merged.push(list[idx]);
                }
            }
        }
        return merged;
    }

    /** Wandelt eine Modul-Kachel in ein oder mehrere passgenaue Slides um. */
    function buildSlidesFromTile(tile, accentClass = "", itemsPerSlide = ITEMS_PER_LIST_SLIDE) {
        const payload = tile.payload && typeof tile.payload === "object" ? tile.payload : {};
        const layout = String(payload.layout || "").toLowerCase();
        const sourceLabel = String(tile.display_title || tile.module_name || "");

        if (layout === "list") {
            const items = Array.isArray(payload.items) ? payload.items : [];
            if (items.length === 0) {
                return [];
            }
            return chunkArray(items, itemsPerSlide).map((pageItems) => ({
                sourceLabel,
                layout: "list",
                accentClass,
                payload: { layout: "list", items: pageItems },
            }));
        }

        if (layout === "key_value") {
            const entries = payload.pairs && typeof payload.pairs === "object"
                ? Object.entries(payload.pairs)
                : [];
            if (entries.length === 0) {
                return [];
            }
            return chunkArray(entries, PAIRS_PER_KV_SLIDE).map((pageEntries) => ({
                sourceLabel,
                layout: "key_value",
                accentClass,
                payload: { layout: "key_value", pairs: Object.fromEntries(pageEntries) },
            }));
        }

        if (layout === "metric") {
            return [{ sourceLabel, layout: "metric", accentClass, payload }];
        }

        if (layout === "alert") {
            const alerts = Array.isArray(payload.alerts) ? payload.alerts : [];
            if (alerts.length === 0) {
                return [];
            }
            return chunkArray(alerts, itemsPerSlide).map((pageAlerts) => ({
                sourceLabel,
                layout: "alert",
                accentClass,
                payload: {
                    layout: "alert",
                    has_critical: payload.has_critical === true,
                    alerts: pageAlerts,
                },
            }));
        }

        return [];
    }

    /** Wandelt statische Einträge in Listen-Slides für Kachel 3 (Campus-Infos) um. */
    function buildSlidesFromStaticEntries(entries) {
        if (entries.length === 0) {
            return [];
        }
        const items = entries.map((entry) => ({
            primary: String(entry.title || ""),
            secondary: String(entry.content || ""),
            badge: CATEGORY_LABELS[entry.category] || String(entry.category || "Hinweis"),
            severityClass: entry.category === "announcement" ? "severity-warning" : "",
        }));

        return chunkArray(items, ITEMS_PER_LIST_SLIDE).map((pageItems) => ({
            sourceLabel: "Campus & Team",
            layout: "list",
            accentClass: "accent-local",
            payload: { layout: "list", items: pageItems },
        }));
    }

    /** Findet die passende Routing-Regel für ein Backend-Modul (NINA läuft über den Banner). */
    function matchSlotRule(tile) {
        const name = String(tile.module_name || "").toLowerCase();
        const title = String(tile.display_title || "").toLowerCase();
        if (name === "nina" || name.includes("bundeswarndienst")) {
            return null;
        }
        const combined = `${name} ${title}`;
        return SLOT_ROUTING_RULES.find((rule) =>
            rule.keywords.some((kw) => combined.includes(kw)),
        ) || null;
    }

    /** Ordnet alle aktiven API-Module und statischen Einträge den vier 2x2-Kacheln zu. */
    function buildSlotDecks(tiles, staticEntries) {
        const groupedPerSlot = [[], [], [], []];

        for (const tile of tiles) {
            const rule = matchSlotRule(tile);
            if (!rule) {
                continue;
            }
            const slides = buildSlidesFromTile(
                tile,
                rule.accentClass,
                rule.itemsPerSlide || ITEMS_PER_LIST_SLIDE,
            );
            if (slides.length > 0) {
                groupedPerSlot[rule.slotIndex].push(slides);
            }
        }

        const staticSlides = buildSlidesFromStaticEntries(staticEntries);
        if (staticSlides.length > 0) {
            groupedPerSlot[2].push(staticSlides);
        }

        return groupedPerSlot.map((deckLists) => interleaveDeckLists(deckLists));
    }

    /** Erstellt einmalig das feste 2x2-Grundgerüst der vier Themen-Kacheln im DOM. */
    function ensureGridSkeleton() {
        if (!gridElement || slotStates[0].dom !== null) {
            return;
        }
        const fragment = document.createDocumentFragment();
        for (const slot of slotStates) {
            const section = createEl("section", "tile");
            section.dataset.slot = slot.id;

            const header = createEl("div", "tile-header");
            const titles = createEl("div", "tile-header-titles");
            const titleEl = createEl("h2", "tile-title", slot.title);
            const sourceEl = createEl("span", "tile-source");
            titles.appendChild(titleEl);
            titles.appendChild(sourceEl);

            const metaEl = createEl("span", "tile-meta");
            header.appendChild(titles);
            header.appendChild(metaEl);

            const bodyEl = createEl("div", "tile-body");
            section.appendChild(header);
            section.appendChild(bodyEl);
            fragment.appendChild(section);

            slot.dom = { section, sourceEl, metaEl, bodyEl };
        }
        gridElement.replaceChildren(fragment);
    }

    /**
     * Passt die Schriftgröße einer Kachel automatisch nach unten an (--tile-font-scale),
     * sobald der Inhalt höher ist als die verfügbare Kachelfläche, damit nichts abgeschnitten wird.
     */
    function fitTileTypography(bodyEl) {
        if (!bodyEl) {
            return;
        }
        bodyEl.style.setProperty("--tile-font-scale", "1");

        window.requestAnimationFrame(() => {
            if (!bodyEl.isConnected || bodyEl.clientHeight <= 0) {
                return;
            }
            let scale = 1.0;
            while (bodyEl.scrollHeight > bodyEl.clientHeight + 2 && scale > 0.62) {
                scale = Math.round((scale - 0.04) * 100) / 100;
                bodyEl.style.setProperty("--tile-font-scale", String(scale));
            }
        });
    }

    /** Rendert das aktuelle Slide eines einzelnen Slots in seinen DOM-Container. */
    function renderSlotContent(slot) {
        if (!slot.dom) {
            return;
        }
        const { sourceEl, metaEl, bodyEl } = slot.dom;

        if (slot.slides.length === 0) {
            sourceEl.textContent = "";
            metaEl.textContent = "";
            bodyEl.style.setProperty("--tile-font-scale", "1");
            bodyEl.replaceChildren(createEl("p", "tile-empty-state", slot.emptyText));
            return;
        }

        const safeIndex = slot.currentIndex % slot.slides.length;
        slot.currentIndex = safeIndex;
        const slide = slot.slides[safeIndex];

        sourceEl.textContent = slide.sourceLabel || "";
        metaEl.textContent = slot.slides.length > 1
            ? `${safeIndex + 1} / ${slot.slides.length}`
            : "";

        bodyEl.replaceChildren(renderSlideNode(slide, slot.emptyText));
        fitTileTypography(bodyEl);
    }

    /** Führt einen sanften Aus- und Einblendwechsel zum nächsten Slide eines Slots aus. */
    function advanceSlotSmoothly(slot) {
        if (!slot.dom || slot.slides.length <= 1) {
            return;
        }
        if (slot.transitionTimer !== null) {
            window.clearTimeout(slot.transitionTimer);
            slot.transitionTimer = null;
        }

        slot.dom.bodyEl.classList.add("is-transitioning");
        slot.transitionTimer = window.setTimeout(() => {
            slot.transitionTimer = null;
            slot.currentIndex = (slot.currentIndex + 1) % slot.slides.length;
            renderSlotContent(slot);
            slot.dom.bodyEl.classList.remove("is-transitioning");
        }, TRANSITION_DURATION_MS);
    }

    /** Startet den gestaffelten Wechsel: alle 15s wechselt die nächste Kachel (60s je Kachel). */
    function startStaggeredRotation() {
        if (rotationIntervalId !== null) {
            return;
        }
        rotationIntervalId = window.setInterval(() => {
            const slot = slotStates[nextRotationSlot];
            nextRotationSlot = (nextRotationSlot + 1) % slotStates.length;
            advanceSlotSmoothly(slot);
        }, ROTATION_STEP_MS);
    }

    /** Setzt Text und ruhige, längenabhängige Durchlaufgeschwindigkeit im Ticker-Banner. */
    function applyTickerContent(severityClass, labelText, contentText, speedFactor = 0.28) {
        const signature = `${severityClass}|${labelText}|${contentText}`;
        bannerElement.classList.remove("severity-normal", "severity-severe", "severity-extreme");
        bannerElement.classList.add(severityClass);
        tickerLabelElement.textContent = labelText;

        if (signature === lastTickerSignature) {
            return;
        }
        lastTickerSignature = signature;

        const durationSec = Math.max(65, Math.round(contentText.length * speedFactor));
        tickerContentElement.style.animationDuration = `${durationSec}s`;
        tickerContentElement.textContent = contentText;
    }

    /**
     * Steuert den permanenten Banner unten in 3 Eskalationsstufen:
     * - normal  : Grau (Kachel-Glas) mit ruhiger Laufschrift
     * - severe  : Durchsichtiges Rot für ernste Warnmeldungen (Severity: Severe)
     * - extreme : Durchsichtiges Tiefrot + Waber-Animation bei Katastrophen (Severity: Extreme)
     */
    function updateEscalationBanner(tiles, staticEntries, crisisConfig) {
        if (!bannerElement || !tickerLabelElement || !tickerContentElement) {
            return;
        }

        const extremeMessages = [];
        const severeMessages = [];
        const minorAlertMessages = [];

        if (crisisConfig && crisisConfig.is_active && typeof crisisConfig.custom_message === "string" && crisisConfig.custom_message.trim()) {
            extremeMessages.push(crisisConfig.custom_message.trim());
        }

        for (const tile of tiles) {
            const payload = tile.payload;
            if (!payload || payload.layout !== "alert") {
                continue;
            }
            const alerts = Array.isArray(payload.alerts) ? payload.alerts : [];
            for (const alert of alerts) {
                const severity = String(alert.severity || "").toLowerCase();
                const text = [alert.headline, alert.area, alert.description]
                    .map((val) => String(val || "").trim())
                    .filter(Boolean)
                    .join(" – ");
                if (!text) {
                    continue;
                }
                if (severity === "extreme") {
                    extremeMessages.push(text);
                } else if (severity === "severe") {
                    severeMessages.push(text);
                } else if (severity === "moderate") {
                    minorAlertMessages.push(`Hinweis (${alert.area || "Region"}): ${alert.headline}`);
                }
            }
        }

        if (extremeMessages.length === 0 && (ninaPreviewMode === "extreme" || ninaPreviewMode === "2")) {
            extremeMessages.push(
                "KATASTROPHENALARM (BBK NINA Vorschau): Extreme Gefahrenlage im Großraum Nürnberg – Bitte Anweisungen der Einsatzkräfte beachten!",
            );
        } else if (
            extremeMessages.length === 0 &&
            severeMessages.length === 0 &&
            (ninaPreviewMode === "severe" || ninaPreviewMode === "1")
        ) {
            severeMessages.push(
                "AMTLICHE WARNUNG (BBK NINA Vorschau): Ernste Wetter- oder Gefahrenmeldung für den Standort Nürnberg.",
            );
        }

        if (extremeMessages.length > 0) {
            applyTickerContent(
                "severity-extreme",
                "KATASTROPHENALARM",
                extremeMessages.join("   +++   "),
                0.24,
            );
            return;
        }

        if (severeMessages.length > 0) {
            applyTickerContent(
                "severity-severe",
                "NINA WARNUNG",
                severeMessages.join("   +++   "),
                0.26,
            );
            return;
        }

        const normalHeadlines = [...minorAlertMessages];
        for (const entry of staticEntries) {
            if (entry.title) {
                normalHeadlines.push(`${entry.title}${entry.content ? `: ${entry.content}` : ""}`);
            }
        }
        for (const tile of tiles) {
            const payload = tile.payload;
            if (payload && payload.layout === "list" && Array.isArray(payload.items)) {
                for (const item of payload.items.slice(0, 2)) {
                    if (item.primary) {
                        normalHeadlines.push(`${tile.display_title}: ${item.primary}`);
                    }
                }
            }
        }

        const tickerText = normalHeadlines.length > 0
            ? normalHeadlines.join("   +++   ")
            : "IT-Campus 42 Info-Terminal – Keine aktuellen Meldungen.";

        applyTickerContent("severity-normal", "INFO & NEWS", tickerText, 0.28);
    }

    /** Aktualisiert alle vier 2x2-Kacheln und den permanenten Banner unten. */
    function renderDashboard(data) {
        ensureGridSkeleton();

        const tiles = Array.isArray(data && data.tiles) ? data.tiles : [];
        const staticEntries = Array.isArray(data && data.static_entries) ? data.static_entries : [];
        const decks = buildSlotDecks(tiles, staticEntries);

        updateEscalationBanner(tiles, staticEntries, data && data.crisis_config);

        for (let index = 0; index < slotStates.length; index += 1) {
            const slot = slotStates[index];
            slot.slides = decks[index] || [];
            if (slot.slides.length > 0) {
                slot.currentIndex = slot.currentIndex % slot.slides.length;
            } else {
                slot.currentIndex = 0;
            }
            renderSlotContent(slot);
        }

        hasRenderedOnce = true;
        startStaggeredRotation();
    }

    /** Zeigt bei fehlgeschlagenem Erstaufruf eine sachliche Meldung in allen Kacheln an. */
    function renderErrorState(message) {
        if (hasRenderedOnce) {
            return;
        }
        ensureGridSkeleton();
        for (const slot of slotStates) {
            if (slot.dom) {
                slot.dom.sourceEl.textContent = "";
                slot.dom.metaEl.textContent = "";
                slot.dom.bodyEl.replaceChildren(createEl("p", "tile-empty-state", message));
            }
        }
    }

    /** Lädt die aktuellen Monitor-Daten von /api/monitor-data nach. */
    async function loadMonitorData() {
        if (isFetching) {
            return;
        }
        isFetching = true;
        try {
            const data = await apiRequest("/api/monitor-data");
            renderDashboard(data);
            if (sseConnected) {
                setConnectionStatus("ok", "LIVE");
            }
        } catch (error) {
            console.error("[Monitor] Fehler beim Laden von /api/monitor-data:", error);
            setConnectionStatus("error", "FEHLER");
            renderErrorState("Monitor-Daten konnten nicht geladen werden. Verbindung wird erneut versucht.");
        } finally {
            isFetching = false;
        }
    }

    /** Bündelt kurz aufeinanderfolgende SSE-Events vor dem erneuten Datenabruf. */
    function scheduleRefresh() {
        if (refreshTimer !== null) {
            window.clearTimeout(refreshTimer);
        }
        refreshTimer = window.setTimeout(() => {
            refreshTimer = null;
            loadMonitorData();
        }, REFRESH_DEBOUNCE_MS);
    }

    /** Startet einen 3-Minuten-Sicherheits-Timer als Watchdog-Fallback neben SSE. */
    function startWatchdogFallbackTimer() {
        if (watchdogIntervalId !== null) {
            return;
        }
        watchdogIntervalId = window.setInterval(() => {
            if (!document.hidden) {
                loadMonitorData();
            }
        }, WATCHDOG_FALLBACK_POLL_MS);
    }

    /** Startet Theme, Uhr, 2x2-Grundgerüst, Erstladung, Watchdog und Echtzeit-SSE. */
    function bootstrap() {
        initializeTheme(themeToggleButton);
        ensureGridSkeleton();
        updateClock();
        window.setInterval(updateClock, 1000);

        loadMonitorData();
        startWatchdogFallbackTimer();

        window.addEventListener("resize", () => {
            for (const slot of slotStates) {
                if (slot.dom) {
                    fitTileTypography(slot.dom.bodyEl);
                }
            }
        });

        document.addEventListener("visibilitychange", () => {
            if (!document.hidden) {
                loadMonitorData();
            }
        });

        if (typeof window.TerminalSSEClient === "function") {
            const sseClient = new window.TerminalSSEClient("/events", {
                onConnectionChange: (connected) => {
                    sseConnected = connected;
                    setConnectionStatus(connected ? "ok" : "stale", connected ? "LIVE" : "RECONNECT");
                    if (connected && hasRenderedOnce) {
                        scheduleRefresh();
                    }
                },
                onDataUpdated: () => scheduleRefresh(),
                onConfigUpdated: () => scheduleRefresh(),
                onStaticUpdated: () => scheduleRefresh(),
            });
            sseClient.connect();
            window.addEventListener("beforeunload", () => {
                sseClient.disconnect();
                if (watchdogIntervalId !== null) {
                    window.clearInterval(watchdogIntervalId);
                    watchdogIntervalId = null;
                }
            });
        } else {
            setConnectionStatus("error", "OFFLINE");
        }
    }

    bootstrap();
})();
