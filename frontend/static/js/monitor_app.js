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
// Kapselt den Monitor-Code in einer sofort ausgeführten Funktion (IIFE)
(function () {
    "use strict";

    // Hilfsfunktionen aus den globalen UI-Modulen importieren
    const { createEl, initializeTheme, apiRequest } = window.NexusUI;
    const { renderSlideNode } = window.NexusTileRenderers;

    // Zeit- und Seitengrößen-Konstanten für Polling, Rotation und Kachel-Inhalte
    const REFRESH_DEBOUNCE_MS = 180;
    const WATCHDOG_FALLBACK_POLL_MS = 180000; // 3 Minuten Sicherheits-Sync falls SSE unbemerkt hängt
    const ROTATION_STEP_MS = 15000; // 4 Kacheln * 15s = 60s Anzeigedauer je Kachel
    const TRANSITION_DURATION_MS = 450;
    const ITEMS_PER_LIST_SLIDE = 1;
    const VGN_ITEMS_PER_SLIDE = 5;
    const PAIRS_PER_KV_SLIDE = 4;

    // Titel für den Normalbetrieb des unteren Tickers
    const TICKER_NORMAL_LABEL = "News";

    // Anzeigenamen für statische Eintrags-Kategorien
    const CATEGORY_LABELS = {
        birthday: "Geburtstag",
        announcement: "Haustermin",
        info: "Hinweis",
    };

    // Feste Grunddefinition der vier 2x2-Themenkacheln (IDs entsprechen der Admin-Konfiguration)
    const SLOT_DEFINITIONS = [
        {
            id: "it-security-news",
            title: "IT-Sicherheit & News",
            emptyText: "Aktuell liegen keine IT-Sicherheitsmeldungen oder Heise-News vor.",
        },
        {
            id: "canteen-events",
            title: "Mobilität & Wetter",
            emptyText: "Aktuell liegen keine VGN-Abfahrten oder Wetterdaten vor.",
        },
        {
            id: "local-messages",
            title: "Campus-Infos & Hinweise",
            emptyText: "Aktuell sind keine Campus-Hinweise, Termine oder Geburtstage hinterlegt.",
        },
        {
            id: "fake-news",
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
            slotIndex: 2,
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

    // DOM-Referenzen auf Raster, Statusanzeige, Uhr, Ticker-Banner und Theme-Schalter
    const gridElement = document.getElementById("dashboard-grid");
    const statusPillElement = document.getElementById("connection-status");
    const statusLabelElement = document.getElementById("status-label");
    const liveTimeElement = document.getElementById("live-time");
    const liveDateElement = document.getElementById("live-date");
    const bannerElement = document.getElementById("escalation-banner");
    const tickerLabelElement = document.getElementById("ticker-label");
    const tickerContentElement = document.getElementById("ticker-content");
    const themeToggleButton = document.getElementById("theme-toggle");

    // Optionaler URL-Parameter (?nina=severe|extreme) zum Testen der Warnstufen
    const urlParams = new URLSearchParams(window.location.search);
    const ninaPreviewMode = (urlParams.get("nina") || "").toLowerCase();

    // Laufzeitzustand für jede der vier Kacheln initialisieren
    const slotStates = SLOT_DEFINITIONS.map((def) => ({
        id: def.id,
        title: def.title,
        emptyText: def.emptyText,
        slides: [],
        currentIndex: 0,
        dom: null,
        transitionTimer: null,
    }));

    // Globale Zustandsvariablen für Rotation, Timer, Datenabruf und SSE-Verbindung
    let nextRotationSlot = 0;
    let rotationIntervalId = null;
    let currentRotationStepMs = ROTATION_STEP_MS;
    let watchdogIntervalId = null;
    let refreshTimer = null;
    let isFetching = false;
    let hasRenderedOnce = false;
    let sseConnected = false;
    let lastTickerSignature = "";
    let lastNormalRawSignature = "";
    let currentNormalHeadlines = [];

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

    /** Mischt eine Kopie eines Arrays zufällig (Fisher-Yates). */
    function shuffleArray(items) {
        const copy = [...items];
        for (let index = copy.length - 1; index > 0; index -= 1) {
            const swapIndex = Math.floor(Math.random() * (index + 1));
            [copy[index], copy[swapIndex]] = [copy[swapIndex], copy[index]];
        }
        return copy;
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

        // Listen-Layout: Einträge auf mehrere Slides aufteilen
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

        // Schlüssel-Wert-Layout: Paare in kompakte Gruppen aufteilen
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

        // Einzelwert-/Wetter-Layout als einzelnes Slide zurückgeben
        if (layout === "metric") {
            return [{ sourceLabel, layout: "metric", accentClass, payload }];
        }

        // Warnmeldungs-Layout: Alerts auf Slides verteilen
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

    /** Ordnet ein Backend-Modul primär über target_slot aus /admin zu (Banner/NINA läuft unten). */
    function matchSlotRule(tile) {
        const name = String(tile.module_name || "").toLowerCase();
        const title = String(tile.display_title || "").toLowerCase();
        if (tile.target_slot === "banner" || name === "nina" || name.includes("bundeswarndienst")) {
            return null;
        }
        const combined = `${name} ${title}`;
        const isVgn = combined.includes("vgn") || combined.includes("abfahrt");
        const configuredSlotIndex = SLOT_DEFINITIONS.findIndex((def) => def.id === tile.target_slot);
        if (configuredSlotIndex !== -1) {
            return {
                slotIndex: configuredSlotIndex,
                accentClass: configuredSlotIndex === 3 ? "accent-satire" : "",
                itemsPerSlide: isVgn ? VGN_ITEMS_PER_SLIDE : ITEMS_PER_LIST_SLIDE,
            };
        }

        return SLOT_ROUTING_RULES.find((rule) =>
            rule.keywords.some((kw) => combined.includes(kw)),
        ) || null;
    }

    /** Ordnet alle aktiven API-Module und statischen Einträge den vier 2x2-Kacheln zu. */
    function buildSlotDecks(tiles, staticEntries) {
        const groupedPerSlot = [[], [], [], []];

        // API-Module anhand der Routing-Regeln auf ihre Ziel-Kachel verteilen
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

        // Statische Campus-Einträge immer in Kachel 3 (Index 2) einreihen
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
            titles.appendChild(titleEl);
            header.appendChild(titles);

            const bodyEl = createEl("div", "tile-body");
            section.appendChild(header);
            section.appendChild(bodyEl);
            fragment.appendChild(section);

            slot.dom = { section, titleEl, bodyEl };
        }
        gridElement.replaceChildren(fragment);
    }

    /**
     * Passt die Schriftgröße einer Kachel dynamisch an (--tile-font-scale):
     * Bei einer einzelnen Meldung wird bis zur maximalen Kachelgröße hochskaliert,
     * bei Überlauf schrittweise verkleinert, damit nichts abgeschnitten wird.
     */
    function fitTileTypography(bodyEl) {
        if (!bodyEl) {
            return;
        }
        bodyEl.style.setProperty("--tile-font-scale", "1");

        // Im nächsten Frame verfügbaren Platz prüfen und Schrift optimal einpassen
        window.requestAnimationFrame(() => {
            if (!bodyEl.isConnected || bodyEl.clientHeight <= 0) {
                return;
            }
            const listEl = bodyEl.querySelector(".tile-list");
            const isSingleItem = Boolean(listEl && listEl.children.length === 1);
            const overflows = () =>
                bodyEl.scrollHeight > bodyEl.clientHeight + 2 ||
                bodyEl.scrollWidth > bodyEl.clientWidth + 2 ||
                Boolean(listEl && listEl.scrollHeight > listEl.clientHeight + 2);

            let scale = 1.0;

            if (isSingleItem && !overflows()) {
                while (scale < 1.45) {
                    const nextScale = Math.round((scale + 0.05) * 100) / 100;
                    bodyEl.style.setProperty("--tile-font-scale", String(nextScale));
                    if (overflows()) {
                        bodyEl.style.setProperty("--tile-font-scale", String(scale));
                        break;
                    }
                    scale = nextScale;
                }
            }

            while (overflows() && scale > 0.62) {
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
        const { bodyEl } = slot.dom;

        if (slot.slides.length === 0) {
            bodyEl.style.setProperty("--tile-font-scale", "1");
            bodyEl.replaceChildren(createEl("p", "tile-empty-state", slot.emptyText));
            return;
        }

        const safeIndex = slot.currentIndex % slot.slides.length;
        slot.currentIndex = safeIndex;
        const slide = slot.slides[safeIndex];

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
            if (slot.id === "fake-news" && slot.slides.length > 1) {
                let nextIndex = Math.floor(Math.random() * (slot.slides.length - 1));
                if (nextIndex >= slot.currentIndex) {
                    nextIndex += 1;
                }
                slot.currentIndex = nextIndex;
            } else if (slot.slides.length > 0) {
                slot.currentIndex = (slot.currentIndex + 1) % slot.slides.length;
            }
            renderSlotContent(slot);
            slot.dom.bodyEl.classList.remove("is-transitioning");
        }, TRANSITION_DURATION_MS);
    }

    /** Startet den gestaffelten Wechsel mit automatischem Versatz (Intervall / 4 Kacheln). */
    function startStaggeredRotation() {
        if (rotationIntervalId !== null) {
            return;
        }
        rotationIntervalId = window.setInterval(() => {
            const slot = slotStates[nextRotationSlot];
            nextRotationSlot = (nextRotationSlot + 1) % slotStates.length;
            advanceSlotSmoothly(slot);
        }, currentRotationStepMs);
    }

    /** Passt das gestaffelte Wechsel-Intervall dynamisch an die Admin-Vorgabe an. */
    function applyRotationInterval(intervalSec) {
        const safeSec = Math.max(8, Math.min(3600, Number(intervalSec) || 60));
        const nextStepMs = Math.max(2000, Math.round((safeSec * 1000) / slotStates.length));
        if (nextStepMs !== currentRotationStepMs) {
            currentRotationStepMs = nextStepMs;
            if (rotationIntervalId !== null) {
                window.clearInterval(rotationIntervalId);
                rotationIntervalId = null;
            }
        }
        startStaggeredRotation();
    }

    /** Setzt Text und längenabhängige Durchlaufgeschwindigkeit im Ticker-Banner. */
    function applyTickerContent(severityClass, labelText, contentText, speedFactor = 0.16) {
        const signature = `${severityClass}|${labelText}|${contentText}`;
        bannerElement.classList.remove("severity-normal", "severity-severe", "severity-extreme");
        bannerElement.classList.add(severityClass);
        tickerLabelElement.textContent = labelText;

        if (signature === lastTickerSignature) {
            return;
        }
        lastTickerSignature = signature;

        const durationSec = Math.max(25, Math.round(contentText.length * speedFactor));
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

        // Manuelle Krisenmeldung aus dem Admin-Dashboard hat höchste Priorität
        if (crisisConfig && crisisConfig.is_active && typeof crisisConfig.custom_message === "string" && crisisConfig.custom_message.trim()) {
            extremeMessages.push(crisisConfig.custom_message.trim());
        }

        // Alle Alert-Module (z. B. NINA) sowie im Admin als Krise markierte Module auswerten
        for (const tile of tiles) {
            const payload = tile.payload;
            if (!payload) {
                continue;
            }
            if (payload.layout === "alert") {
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
                    if (severity === "extreme" || tile.is_crisis === true) {
                        extremeMessages.push(text);
                    } else if (severity === "severe") {
                        severeMessages.push(text);
                    } else if (severity === "moderate") {
                        minorAlertMessages.push(`Hinweis (${alert.area || "Region"}): ${alert.headline}`);
                    }
                }
                continue;
            }

            if (tile.is_crisis === true) {
                if (payload.layout === "list" && Array.isArray(payload.items)) {
                    for (const item of payload.items.slice(0, 3)) {
                        const text = [item.primary, item.secondary]
                            .map((val) => String(val || "").trim())
                            .filter(Boolean)
                            .join(" – ");
                        if (text) {
                            extremeMessages.push(`${tile.display_title}: ${text}`);
                        }
                    }
                } else {
                    const fallbackText = String(payload.text || payload.quote || payload.primary || "").trim();
                    if (fallbackText) {
                        extremeMessages.push(`${tile.display_title}: ${fallbackText}`);
                    }
                }
            }
        }

        // Optionalen Vorschau-Modus (?nina=...) für Tests berücksichtigen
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

        // Eskalationsstufe 3: Katastrophenalarm (deutlich schneller und auffälliger)
        if (extremeMessages.length > 0) {
            applyTickerContent(
                "severity-extreme",
                "KATASTROPHENALARM",
                extremeMessages.join("   +++   "),
                0.13,
            );
            return;
        }

        // Eskalationsstufe 2: Ernste Warnmeldung (farblich abgesetzt in Bernstein/Orange)
        if (severeMessages.length > 0) {
            applyTickerContent(
                "severity-severe",
                "NINA WARNUNG",
                severeMessages.join("   +++   "),
                0.16,
            );
            return;
        }

        // Eskalationsstufe 1 (Normal): Eingepflegte Witze + Module mit Ziel "banner" im Ticker-Format
        const normalHeadlines = [];
        for (const entry of staticEntries) {
            const headline = String(entry.title || "").trim().toUpperCase();
            const body = String(entry.content || "").trim();
            const text = headline && body ? `${headline} - ${body}` : (headline || body);
            if (text) {
                normalHeadlines.push(text);
            }
        }
        for (const tile of tiles) {
            if (tile.target_slot !== "banner" || !tile.payload || tile.payload.layout === "alert") {
                continue;
            }
            const payload = tile.payload;
            const modHeadline = String(tile.display_title || tile.module_name || "").trim().toUpperCase();
            if (payload.layout === "list" && Array.isArray(payload.items)) {
                for (const item of payload.items) {
                    const primary = String(item.primary || "").trim();
                    const secondary = String(item.secondary || "").trim();
                    if (primary && secondary) {
                        normalHeadlines.push(`${primary.toUpperCase()} - ${secondary}`);
                    } else if (primary) {
                        normalHeadlines.push(modHeadline ? `${modHeadline} - ${primary}` : primary);
                    }
                }
            } else {
                const fallbackText = String(payload.text || payload.quote || payload.primary || "").trim();
                if (fallbackText) {
                    normalHeadlines.push(modHeadline ? `${modHeadline} - ${fallbackText}` : fallbackText);
                }
            }
        }

        // Inhalte nur neu mischen, wenn sich der zugrundeliegende Datenbestand geändert hat
        const rawSignature = [...normalHeadlines].sort().join("|");
        if (rawSignature !== lastNormalRawSignature) {
            lastNormalRawSignature = rawSignature;
            currentNormalHeadlines = shuffleArray(normalHeadlines);
        }

        const tickerText = currentNormalHeadlines.length > 0
            ? currentNormalHeadlines.join("   +++   ")
            : "NEXUS LIVE – Keine aktuellen Meldungen.";

        applyTickerContent("severity-normal", TICKER_NORMAL_LABEL, tickerText, 0.16);
    }

    /** Aktualisiert alle vier 2x2-Kacheln und den permanenten Banner unten. */
    function renderDashboard(data) {
        ensureGridSkeleton();

        const tiles = Array.isArray(data && data.tiles) ? data.tiles : [];
        const staticEntries = Array.isArray(data && data.static_entries) ? data.static_entries : [];
        const tileConfigs = (data && data.tile_configs && typeof data.tile_configs === "object")
            ? data.tile_configs
            : {};
        const decks = buildSlotDecks(tiles, staticEntries);

        updateEscalationBanner(tiles, staticEntries, data && data.crisis_config);

        for (let index = 0; index < slotStates.length; index += 1) {
            const slot = slotStates[index];
            const configuredTitle = typeof tileConfigs[slot.id] === "string"
                ? tileConfigs[slot.id].trim()
                : "";
            if (slot.dom && slot.dom.titleEl) {
                slot.dom.titleEl.textContent = configuredTitle || slot.title;
            }
            const hadSlides = slot.slides.length > 0;
            slot.slides = decks[index] || [];
            if (slot.slides.length > 0) {
                if (!hadSlides && slot.id === "fake-news" && slot.slides.length > 1) {
                    slot.currentIndex = Math.floor(Math.random() * slot.slides.length);
                } else {
                    slot.currentIndex = slot.currentIndex % slot.slides.length;
                }
            } else {
                slot.currentIndex = 0;
            }
            renderSlotContent(slot);
        }

        hasRenderedOnce = true;
        applyRotationInterval(data && data.rotation_interval_sec);
    }

    /** Zeigt bei fehlgeschlagenem Erstaufruf eine sachliche Meldung in allen Kacheln an. */
    function renderErrorState(message) {
        if (hasRenderedOnce) {
            return;
        }
        ensureGridSkeleton();
        for (const slot of slotStates) {
            if (slot.dom) {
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

        // Nach jedem abgeschlossenen Ticker-Durchlauf im Normalbetrieb die Meldungen neu mischen
        if (tickerContentElement && bannerElement) {
            tickerContentElement.addEventListener("animationiteration", () => {
                if (
                    bannerElement.classList.contains("severity-normal") &&
                    currentNormalHeadlines.length > 1
                ) {
                    currentNormalHeadlines = shuffleArray(currentNormalHeadlines);
                    applyTickerContent(
                        "severity-normal",
                        tickerLabelElement ? tickerLabelElement.textContent : TICKER_NORMAL_LABEL,
                        currentNormalHeadlines.join("   +++   "),
                        0.16,
                    );
                }
            });
        }

        // Schriftgröße bei Fenstergrößenänderung neu anpassen
        window.addEventListener("resize", () => {
            for (const slot of slotStates) {
                if (slot.dom) {
                    fitTileTypography(slot.dom.bodyEl);
                }
            }
        });

        // Daten sofort nachladen, wenn der Tab wieder sichtbar wird
        document.addEventListener("visibilitychange", () => {
            if (!document.hidden) {
                loadMonitorData();
            }
        });

        // Echtzeit-Verbindung über Server-Sent Events (SSE) aufbauen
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

    // Anwendung beim Laden der Seite starten
    bootstrap();
})();
