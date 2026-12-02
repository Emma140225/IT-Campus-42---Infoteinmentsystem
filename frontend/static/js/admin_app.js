/**
 * admin_app.js | @SvSe
 * Steuert das Admin-Dashboard (/admin): Lädt und speichert Modul-Konfigurationen,
 * Kachel-Überschriften, Krisen-Konfiguration (N24-Ticker) sowie statische Hinweise
 * über /api/admin/* mit vollständigem Auto-Save (ohne Speichern-Buttons).
 */
// Kapselt den gesamten Code in einer sofort ausgeführten Funktion (IIFE), um globale Variablen zu vermeiden
(function () {
    "use strict";

    // Anzeigenamen für die Kategorien der statischen Einträge
    const CATEGORY_LABELS = {
        birthday: "Geburtstag",
        announcement: "Ankündigung",
        info: "Hinweis",
    };

    // DOM-Element für Status- und Fehlermeldungen oben auf der Seite
    const feedbackBanner = document.getElementById("admin-feedback");

    // Krisen-Konfiguration
    const crisisIsActiveInput = document.getElementById("crisis-is-active");
    const crisisCustomMessageInput = document.getElementById("crisis-custom-message");
    const crisisPushOnEventInput = document.getElementById("crisis-push-on-event");
    const crisisSaveStatus = document.getElementById("crisis-save-status");

    // Kachel-Überschriften & Wechsel-Intervall
    const tileConfigsForm = document.getElementById("tile-configs-form");
    const tileConfigInputs = Array.from(document.querySelectorAll("#tile-configs-form input[data-slot]"));
    const tileConfigsStatus = document.getElementById("tile-configs-status");
    const rotationIntervalInput = document.getElementById("rotation-interval-sec");
    const rotationOffsetHint = document.getElementById("rotation-offset-hint");

    // Module
    const modulesContainer = document.getElementById("modules-container");
    const reloadModulesButton = document.getElementById("reload-modules-btn");

    // Statische Einträge
    const staticListContainer = document.getElementById("static-entries-list");
    const filterButtons = Array.from(document.querySelectorAll(".filter-btn"));
    const entryForm = document.getElementById("static-entry-form");
    const formHeading = document.getElementById("form-heading");
    const entryIdInput = document.getElementById("entry-id");
    const entryCategoryInput = document.getElementById("entry-category");
    const entryTitleInput = document.getElementById("entry-title");
    const entryContentInput = document.getElementById("entry-content");
    const entryValidFromInput = document.getElementById("entry-valid-from");
    const entryValidUntilInput = document.getElementById("entry-valid-until");
    const entryIsActiveInput = document.getElementById("entry-is-active");
    const entrySubmitButton = document.getElementById("entry-submit-btn");
    const entryCancelButton = document.getElementById("entry-cancel-btn");

    // Zustandsvariablen für statische Einträge, aktiven Filter und Debounce-Timer
    let allStaticEntries = [];
    let activeCategoryFilter = "all";
    let editingOriginalValidUntil = null;
    let feedbackTimer = null;
    let staticAutoSaveDebounce = null;

    /** Erzeugt ein DOM-Element mit optionaler Klasse und sicherem Textinhalt. */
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

    /** Zeigt eine Status- oder Fehlermeldung im Feedback-Banner an. */
    function showFeedback(message, type = "success") {
        if (!feedbackBanner) {
            return;
        }
        if (feedbackTimer !== null) {
            window.clearTimeout(feedbackTimer);
            feedbackTimer = null;
        }
        feedbackBanner.textContent = message;
        feedbackBanner.classList.remove("hidden", "feedback-success", "feedback-error");
        feedbackBanner.classList.add(type === "error" ? "feedback-error" : "feedback-success");

        // Erfolgsmeldungen nach 5 Sekunden automatisch wieder ausblenden
        if (type !== "error") {
            feedbackTimer = window.setTimeout(() => {
                feedbackBanner.classList.add("hidden");
                feedbackTimer = null;
            }, 5000);
        }
    }

    /** Formatiert einen ISO-Zeitstempel lesbar für Europe/Berlin. */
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

    /** Liest Fehlerdetails aus FastAPI-Antworten (400, 404, 422, 503) lesbar aus. */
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

        // Bekannte HTTP-Statuscodes in verständliche Meldungen übersetzen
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

    /** Führt einen JSON-API-Aufruf gegen /api/admin/* aus und wirft bei Fehlern eine Meldung. */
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

    /* ==========================================================================
       1. KRISEN- & EILMELDUNGS-KONFIGURATION (AUTO-SAVE)
       ========================================================================== */

    // Timer für verzögertes Auto-Save der Krisen-Konfiguration
    let crisisDebounceTimer = null;

    /** Lädt die aktuelle Krisen-Konfiguration. */
    async function loadCrisisConfig() {
        if (!crisisIsActiveInput || !crisisCustomMessageInput || !crisisPushOnEventInput) {
            return;
        }
        try {
            const config = await apiRequest("/api/admin/crisis-config");
            crisisIsActiveInput.checked = Boolean(config.is_active);
            crisisCustomMessageInput.value = config.custom_message || "";
            crisisPushOnEventInput.checked = Boolean(config.push_on_event);
        } catch (error) {
            console.warn("[Admin] Konnte Krisen-Konfiguration nicht laden:", error);
        }
    }

    /** Speichert die Krisen-Konfiguration automatisch per PATCH. */
    async function saveCrisisConfigAuto() {
        if (!crisisIsActiveInput || !crisisCustomMessageInput || !crisisPushOnEventInput) {
            return;
        }
        if (crisisSaveStatus) {
            crisisSaveStatus.textContent = "Speichere …";
            crisisSaveStatus.classList.add("is-saving");
        }
        try {
            await apiRequest("/api/admin/crisis-config", {
                method: "PATCH",
                body: JSON.stringify({
                    is_active: crisisIsActiveInput.checked,
                    custom_message: crisisCustomMessageInput.value.trim(),
                    push_on_event: crisisPushOnEventInput.checked,
                }),
            });
            if (crisisSaveStatus) {
                crisisSaveStatus.textContent = "Automatisch gespeichert";
                crisisSaveStatus.classList.remove("is-saving");
            }
        } catch (error) {
            if (crisisSaveStatus) {
                crisisSaveStatus.textContent = "Fehler beim Speichern";
                crisisSaveStatus.classList.remove("is-saving");
            }
            showFeedback(`Krisen-Konfiguration Fehler: ${error.message}`, "error");
        }
    }

    // Event-Handler für die Eingabefelder der Krisen-Konfiguration registrieren
    function bindCrisisEvents() {
        if (crisisIsActiveInput) {
            crisisIsActiveInput.addEventListener("change", saveCrisisConfigAuto);
        }
        if (crisisPushOnEventInput) {
            crisisPushOnEventInput.addEventListener("change", saveCrisisConfigAuto);
        }
        if (crisisCustomMessageInput) {
            // Texteingabe entprellen (500 ms warten), beim Verlassen sofort speichern
            crisisCustomMessageInput.addEventListener("input", () => {
                if (crisisDebounceTimer !== null) {
                    window.clearTimeout(crisisDebounceTimer);
                }
                crisisDebounceTimer = window.setTimeout(saveCrisisConfigAuto, 500);
            });
            crisisCustomMessageInput.addEventListener("blur", saveCrisisConfigAuto);
        }
    }

    /* ==========================================================================
       2. KACHEL-ÜBERSCHRIFTEN (AUTO-SAVE)
       ========================================================================== */

        // Timer für verzögertes Auto-Save der Kachel-Überschriften und des Wechsel-Intervalls
    let tileConfigsDebounce = null;
    let rotationDebounce = null;

    /** Aktualisiert den Hinweistext für den automatischen Versatz (Intervall / 4 Kacheln). */
    function updateRotationOffsetHint(intervalSec) {
        if (!rotationOffsetHint) {
            return;
        }
        const safeSec = Number.isFinite(intervalSec) && intervalSec >= 8 ? intervalSec : 60;
        const offsetSec = (safeSec / 4).toFixed(1).replace(".", ",");
        rotationOffsetHint.textContent = `Automatischer Versatz: alle ${offsetSec} Sek. wechselt eine Kachel.`;
    }

    /** Lädt das konfigurierte Wechsel-Intervall vom Backend. */
    async function loadRotationConfig() {
        if (!rotationIntervalInput) {
            return;
        }
        try {
            const cfg = await apiRequest("/api/admin/rotation-config");
            const val = Number.parseInt(cfg.rotation_interval_sec, 10) || 60;
            rotationIntervalInput.value = String(val);
            updateRotationOffsetHint(val);
        } catch (error) {
            showFeedback(`Wechsel-Intervall konnte nicht geladen werden: ${error.message}`, "error");
        }
    }

    /** Speichert das Wechsel-Intervall automatisch per PUT. */
    async function saveRotationConfigAuto() {
        if (!rotationIntervalInput) {
            return;
        }
        const val = Number.parseInt(rotationIntervalInput.value, 10);
        if (!Number.isInteger(val) || val < 8 || val > 3600) {
            return;
        }
        updateRotationOffsetHint(val);
        try {
            const saved = await apiRequest("/api/admin/rotation-config", {
                method: "PUT",
                body: JSON.stringify({ rotation_interval_sec: val }),
            });
            updateRotationOffsetHint(saved.rotation_interval_sec);
        } catch (error) {
            showFeedback(`Fehler beim Speichern des Wechsel-Intervalls: ${error.message}`, "error");
        }
    }

    /** Lädt die konfigurierten Kachel-Überschriften und befüllt das Formular. */
    async function loadTileConfigs() {
        if (!tileConfigsForm) {
            return;
        }
        try {
            const configs = await apiRequest("/api/admin/tile-configs");
            for (const input of tileConfigInputs) {
                const slot = input.dataset.slot;
                if (slot && configs[slot]) {
                    input.value = configs[slot];
                }
            }
        } catch (error) {
            showFeedback(`Kachel-Überschriften konnten nicht geladen werden: ${error.message}`, "error");
        }
    }

    /** Speichert alle Kachel-Überschriften automatisch per PUT. */
    async function saveTileConfigsAuto() {
        const payload = {};
        for (const input of tileConfigInputs) {
            const slot = input.dataset.slot;
            const value = input.value.trim();
            if (!value) {
                return; // Nicht speichern wenn ein Feld leer ist
            }
            payload[slot] = value;
        }

        if (tileConfigsStatus) {
            tileConfigsStatus.textContent = "Speichere …";
            tileConfigsStatus.classList.add("is-saving");
        }

        try {
            await apiRequest("/api/admin/tile-configs", {
                method: "PUT",
                body: JSON.stringify(payload),
            });
            if (tileConfigsStatus) {
                tileConfigsStatus.textContent = "Automatisch gespeichert";
                tileConfigsStatus.classList.remove("is-saving");
            }
        } catch (error) {
            if (tileConfigsStatus) {
                tileConfigsStatus.textContent = "Fehler beim Speichern";
                tileConfigsStatus.classList.remove("is-saving");
            }
            showFeedback(`Fehler beim Speichern der Kachel-Überschriften: ${error.message}`, "error");
        }
    }

    // Event-Handler für alle Kachel-Überschriften-Felder registrieren
    function bindTileConfigsEvents() {
        for (const input of tileConfigInputs) {
            input.addEventListener("input", () => {
                if (tileConfigsDebounce !== null) {
                    window.clearTimeout(tileConfigsDebounce);
                }
                tileConfigsDebounce = window.setTimeout(saveTileConfigsAuto, 500);
            });
            input.addEventListener("blur", saveTileConfigsAuto);
        }
    }

    /* ==========================================================================
       3. MODUL-STEUERUNG (AUTO-SAVE, SORTIERUNG, INTERVALL, PUSH & KRISE)
       ========================================================================== */

    /** Baut eine bearbeitbare Zeile für ein einzelnes Modul (ohne Speichern-Button). */
    function buildModuleRow(moduleRecord) {
        // CSS-Klassen je nach Aktiv- und Krisenstatus zusammenstellen
        const classes = [
            "module-row",
            moduleRecord.is_active ? "is-active" : "",
            moduleRecord.is_crisis ? "is-crisis" : "",
        ].filter(Boolean).join(" ");

        // Formular-Zeile anlegen und klassisches Absenden per Enter verhindern
        const row = createEl("form", classes);
        row.onsubmit = () => false;

        // Identität
        const identity = createEl("div", "module-identity");
        identity.appendChild(createEl("div", "module-key", moduleRecord.module_name));
        identity.appendChild(
            createEl(
                "div",
                "module-meta",
                `Slot ${moduleRecord.current_slot} · Stand: ${formatTimestamp(moduleRecord.updated_at)}`,
            ),
        );
        row.appendChild(identity);

        // Anzeigetitel
        const titleId = `mod-title-${moduleRecord.module_name}`;
        const titleField = createEl("div", "inline-field");
        const titleLabel = createEl("label", "", "Anzeigetitel");
        titleLabel.setAttribute("for", titleId);
        const titleInput = createEl("input");
        titleInput.id = titleId;
        titleInput.type = "text";
        titleInput.maxLength = 120;
        titleInput.required = true;
        titleInput.value = moduleRecord.display_title;
        titleField.appendChild(titleLabel);
        titleField.appendChild(titleInput);
        row.appendChild(titleField);

        // Sortierung / Priorität (kleiner = weiter vorn, DB-Standard: 100)
        const prioId = `mod-prio-${moduleRecord.module_name}`;
        const prioField = createEl("div", "inline-field");
        const prioLabel = createEl("label", "", "Sortierung");
        prioLabel.setAttribute("for", prioId);
        const prioInput = createEl("input");
        prioInput.id = prioId;
        prioInput.type = "number";
        prioInput.min = "0";
        prioInput.max = "32767";
        prioInput.placeholder = "100";
        prioInput.required = true;
        prioInput.value = String(moduleRecord.display_order ?? 100);
        prioField.appendChild(prioLabel);
        prioField.appendChild(prioInput);
        row.appendChild(prioField);

        // Kachel-Auswahl Pulldown-Menü
        const slotId = `mod-slot-${moduleRecord.module_name}`;
        const slotField = createEl("div", "inline-field");
        const slotLabel = createEl("label", "", "Kachel-Auswahl");
        slotLabel.setAttribute("for", slotId);
        const slotSelect = createEl("select");
        slotSelect.id = slotId;

        const slotOptions = [
            { id: "it-security-news", name: "Kachel 1 (oben links)" },
            { id: "canteen-events", name: "Kachel 2 (oben rechts)" },
            { id: "local-messages", name: "Kachel 3 (unten links)" },
            { id: "fake-news", name: "Kachel 4 (unten rechts)" },
            { id: "banner", name: "Banner (Ticker unten)" },
        ];
        const currentSlot = moduleRecord.target_slot || "it-security-news";
        for (const optDef of slotOptions) {
            const opt = createEl("option", "", optDef.name);
            opt.value = optDef.id;
            if (optDef.id === currentSlot) {
                opt.selected = true;
            }
            slotSelect.appendChild(opt);
        }
        slotField.appendChild(slotLabel);
        slotField.appendChild(slotSelect);
        row.appendChild(slotField);

        // Aktiv Checkbox
        const activeLabel = createEl("label", "checkbox-field");
        const activeCheckbox = createEl("input");
        activeCheckbox.type = "checkbox";
        activeCheckbox.checked = Boolean(moduleRecord.is_active);
        activeLabel.appendChild(activeCheckbox);
        activeLabel.appendChild(createEl("span", "", "Aktiv"));
        row.appendChild(activeLabel);

        // Push bei Meldung Checkbox
        const pushLabel = createEl("label", "checkbox-field");
        const pushCheckbox = createEl("input");
        pushCheckbox.type = "checkbox";
        pushCheckbox.checked = Boolean(moduleRecord.push_on_event ?? true);
        pushLabel.appendChild(pushCheckbox);
        pushLabel.appendChild(createEl("span", "", "Push"));
        pushLabel.title = "Wenn Meldung da ist, sofort per SSE an den Monitor pushen";
        row.appendChild(pushLabel);

        // Krisenmeldung Checkbox
        const crisisLabel = createEl("label", "checkbox-field checkbox-crisis");
        const crisisCheckbox = createEl("input");
        crisisCheckbox.type = "checkbox";
        crisisCheckbox.checked = Boolean(moduleRecord.is_crisis);
        crisisLabel.appendChild(crisisCheckbox);
        crisisLabel.appendChild(createEl("span", "", "Krise"));
        crisisLabel.title = "Meldungen dieses Moduls als Eilmeldung im N24-Ticker anzeigen";
        row.appendChild(crisisLabel);

        // Auto-Save Statusanzeige
        const indicator = createEl("div", "row-save-indicator", "✓");
        indicator.title = "Automatisch gespeichert";
        row.appendChild(indicator);

        // Auto-Save Handler: Speichert Moduländerungen automatisch nach Validierung
        let autoSaveTimer = null;
        async function saveModuleAuto() {
            // Eingabewerte aus den Feldern auslesen
            const displayTitle = titleInput.value.trim();
            const displayOrder = Number.parseInt(prioInput.value, 10);
            const targetSlot = slotSelect.value;

            // Ungültige oder leere Eingaben nicht speichern
            if (!displayTitle) {
                return;
            }
            if (!Number.isInteger(displayOrder) || displayOrder < 0 || displayOrder > 32767) {
                return;
            }

            // Änderungen per PATCH an das Backend senden und Status-Häkchen kurz einblenden
            try {
                const encodedName = encodeURIComponent(moduleRecord.module_name);
                const updated = await apiRequest(`/api/admin/modules/${encodedName}`, {
                    method: "PATCH",
                    body: JSON.stringify({
                        display_title: displayTitle,
                        is_active: activeCheckbox.checked,
                        display_order: displayOrder,
                        target_slot: targetSlot,
                        push_on_event: pushCheckbox.checked,
                        is_crisis: crisisCheckbox.checked,
                    }),
                });

                row.classList.toggle("is-active", Boolean(updated.is_active));
                row.classList.toggle("is-crisis", Boolean(updated.is_crisis));

                indicator.classList.add("is-visible");
                window.setTimeout(() => {
                    indicator.classList.remove("is-visible");
                }, 1800);
            } catch (error) {
                showFeedback(`Fehler bei Modul '${moduleRecord.module_name}': ${error.message}`, "error");
            }
        }

        // Event-Listener für Texteingaben (entprellt) sowie sofortiges Speichern bei Auswahländerungen
        titleInput.addEventListener("input", () => {
            if (autoSaveTimer !== null) {
                window.clearTimeout(autoSaveTimer);
            }
            autoSaveTimer = window.setTimeout(saveModuleAuto, 600);
        });
        titleInput.addEventListener("blur", saveModuleAuto);

        prioInput.addEventListener("input", () => {
            if (autoSaveTimer !== null) {
                window.clearTimeout(autoSaveTimer);
            }
            autoSaveTimer = window.setTimeout(saveModuleAuto, 600);
        });
        prioInput.addEventListener("blur", saveModuleAuto);

        slotSelect.addEventListener("change", saveModuleAuto);
        activeCheckbox.addEventListener("change", saveModuleAuto);
        pushCheckbox.addEventListener("change", saveModuleAuto);
        crisisCheckbox.addEventListener("change", saveModuleAuto);

        return row;
    }

    /** Lädt alle Module von /api/admin/modules und rendert die Steuerungsliste. */
    async function loadModules() {
        if (!modulesContainer) {
            return;
        }
        try {
            const modules = await apiRequest("/api/admin/modules");
            if (!Array.isArray(modules) || modules.length === 0) {
                modulesContainer.replaceChildren(
                    createEl("p", "empty-hint", "Keine Module in der Datenbank registriert."),
                );
                return;
            }
            const fragment = document.createDocumentFragment();
            for (const moduleRecord of modules) {
                fragment.appendChild(buildModuleRow(moduleRecord));
            }
            modulesContainer.replaceChildren(fragment);
        } catch (error) {
            modulesContainer.replaceChildren(createEl("p", "empty-hint", error.message));
            showFeedback(error.message, "error");
        }
    }

    /* ==========================================================================
       4. STATISCHE HINWEISE & GEBURTSTAGE (AUTO-SAVE BEIM BEARBEITEN)
       ========================================================================== */

    /** Setzt das Formular für statische Einträge zurück in den Anlegen-Modus. */
    function resetEntryForm() {
        entryIdInput.value = "";
        entryCategoryInput.value = "info";
        entryTitleInput.value = "";
        entryContentInput.value = "";
        entryValidFromInput.value = "";
        entryValidUntilInput.value = "";
        entryIsActiveInput.checked = true;
        editingOriginalValidUntil = null;

        formHeading.textContent = "Neuen Eintrag anlegen";
        entrySubmitButton.textContent = "Eintrag anlegen";
        entryCancelButton.classList.add("hidden");
    }

    /** Lädt einen bestehenden Eintrag zum Bearbeiten in das Formular. */
    function startEditingEntry(entry) {
        entryIdInput.value = String(entry.id);
        entryCategoryInput.value = entry.category || "info";
        entryTitleInput.value = entry.title || "";
        entryContentInput.value = entry.content || "";
        entryValidFromInput.value = entry.valid_from || "";
        entryValidUntilInput.value = entry.valid_until || "";
        entryIsActiveInput.checked = Boolean(entry.is_active);
        editingOriginalValidUntil = entry.valid_until || null;

        formHeading.textContent = `Eintrag #${entry.id} bearbeiten (Auto-Save)`;
        entrySubmitButton.textContent = "Fertig / Neu anlegen";
        entryCancelButton.classList.remove("hidden");
        entryTitleInput.focus();
    }

    /** Speichert Änderungen an einem bestehenden Eintrag automatisch per PATCH. */
    async function saveEditedEntryAuto() {
        const entryId = entryIdInput.value.trim();
        if (!entryId) {
            return; // Im Neuanlegen-Modus nicht per Auto-Save speichern
        }

        const category = entryCategoryInput.value;
        const title = entryTitleInput.value.trim();
        const content = entryContentInput.value.trim();
        const validFrom = entryValidFromInput.value.trim();
        const validUntil = entryValidUntilInput.value.trim();
        const isActive = entryIsActiveInput.checked;

        // Pflichtfelder und Datumsreihenfolge vor dem Speichern prüfen
        if (!title || !content) {
            return;
        }

        const effectiveFrom = validFrom || new Date().toISOString().slice(0, 10);
        if (validUntil && validUntil < effectiveFrom) {
            return;
        }

        // Prüfen, ob ein zuvor gesetztes Enddatum geleert wurde
        const shouldClearValidUntil = editingOriginalValidUntil !== null && validUntil === "";
        const payload = {
            category,
            title,
            content,
            valid_from: validFrom || null,
            valid_until: shouldClearValidUntil ? null : (validUntil || null),
            clear_valid_until: shouldClearValidUntil,
            is_active: isActive,
        };

        try {
            await apiRequest(`/api/admin/static-entries/${entryId}`, {
                method: "PATCH",
                body: JSON.stringify(payload),
            });
            await loadStaticEntries();
        } catch (error) {
            showFeedback(`Auto-Save Fehler: ${error.message}`, "error");
        }
    }

    /** Löscht einen statischen Eintrag nach Rückfrage über DELETE /api/admin/static-entries/{id}. */
    async function handleDeleteEntry(entry) {
        const confirmed = window.confirm(`Eintrag „${entry.title}“ wirklich dauerhaft löschen?`);
        if (!confirmed) {
            return;
        }
        try {
            await apiRequest(`/api/admin/static-entries/${entry.id}`, { method: "DELETE" });
            if (entryIdInput.value === String(entry.id)) {
                resetEntryForm();
            }
            showFeedback(`Eintrag #${entry.id} gelöscht.`, "success");
            await loadStaticEntries();
        } catch (error) {
            showFeedback(error.message, "error");
        }
    }

    /** Rendert die gefilterte Liste statischer Einträge XSS-sicher. */
    function renderStaticEntries() {
        if (!staticListContainer) {
            return;
        }
        // Einträge anhand des aktuell gewählten Kategoriefilters einschränken
        const filtered = activeCategoryFilter === "all"
            ? allStaticEntries
            : allStaticEntries.filter((item) => item.category === activeCategoryFilter);

        if (filtered.length === 0) {
            staticListContainer.replaceChildren(
                createEl("p", "empty-hint", "Keine Einträge für den gewählten Filter vorhanden."),
            );
            return;
        }

        // Für jeden gefilterten Eintrag eine Karte mit Badges, Text und Aktionsbuttons bauen
        const fragment = document.createDocumentFragment();
        for (const entry of filtered) {
            const classes = [
                "entry-card",
                `category-${entry.category || "info"}`,
                entry.is_active ? "" : "is-inactive",
            ].filter(Boolean).join(" ");

            const card = createEl("article", classes);
            const body = createEl("div", "entry-body");

            const badges = createEl("div", "entry-badges");
            badges.appendChild(
                createEl("span", "entry-badge", CATEGORY_LABELS[entry.category] || entry.category),
            );
            badges.appendChild(
                createEl(
                    "span",
                    entry.is_active ? "entry-badge status-active" : "entry-badge status-inactive",
                    entry.is_active ? "Aktiv" : "Inaktiv",
                ),
            );
            body.appendChild(badges);

            body.appendChild(createEl("h4", "entry-title", entry.title));
            body.appendChild(createEl("p", "entry-content", entry.content));

            const untilText = entry.valid_until ? entry.valid_until : "Unbefristet";
            body.appendChild(
                createEl("div", "entry-dates", `Gültig: ${entry.valid_from} bis ${untilText}`),
            );

            const actions = createEl("div", "entry-actions");
            const editButton = createEl("button", "btn btn-secondary", "Bearbeiten");
            editButton.type = "button";
            editButton.addEventListener("click", () => startEditingEntry(entry));

            const deleteButton = createEl("button", "btn btn-danger", "Löschen");
            deleteButton.type = "button";
            deleteButton.addEventListener("click", () => handleDeleteEntry(entry));

            actions.appendChild(editButton);
            actions.appendChild(deleteButton);

            card.appendChild(body);
            card.appendChild(actions);
            fragment.appendChild(card);
        }

        staticListContainer.replaceChildren(fragment);
    }

    /** Lädt alle statischen Einträge von /api/admin/static-entries. */
    async function loadStaticEntries() {
        if (!staticListContainer) {
            return;
        }
        try {
            const entries = await apiRequest("/api/admin/static-entries");
            allStaticEntries = Array.isArray(entries) ? entries : [];
            renderStaticEntries();
        } catch (error) {
            staticListContainer.replaceChildren(createEl("p", "empty-hint", error.message));
            showFeedback(error.message, "error");
        }
    }

    /** Formular-Handler: Erstellt einen neuen Eintrag (oder setzt im Bearbeiten-Modus zurück). */
    async function handleEntryFormSubmit(event) {
        event.preventDefault();

        const entryId = entryIdInput.value.trim();
        if (entryId) {
            // Im Bearbeiten-Modus schließt der Klick die Bearbeitung ab (wurde bereits per Auto-Save gespeichert)
            resetEntryForm();
            return;
        }

        const category = entryCategoryInput.value;
        const title = entryTitleInput.value.trim();
        const content = entryContentInput.value.trim();
        const validFrom = entryValidFromInput.value.trim();
        const validUntil = entryValidUntilInput.value.trim();
        const isActive = entryIsActiveInput.checked;

        if (!title || !content) {
            showFeedback("Bitte Titel und Inhalt vollständig ausfüllen.", "error");
            return;
        }

        const effectiveFrom = validFrom || new Date().toISOString().slice(0, 10);
        if (validUntil && validUntil < effectiveFrom) {
            showFeedback("Das Enddatum (Gültig bis) darf nicht vor dem Startdatum liegen.", "error");
            return;
        }

        entrySubmitButton.disabled = true;
        try {
            const payload = {
                category,
                title,
                content,
                valid_from: validFrom || null,
                valid_until: validUntil || null,
                is_active: isActive,
            };
            const created = await apiRequest("/api/admin/static-entries", {
                method: "POST",
                body: JSON.stringify(payload),
            });
            resetEntryForm();
            showFeedback(`Eintrag #${created.id} erfolgreich angelegt.`, "success");
            await loadStaticEntries();
        } catch (error) {
            showFeedback(error.message, "error");
        } finally {
            entrySubmitButton.disabled = false;
        }
    }

    // Verknüpft alle Felder des Eintrags-Formulars mit dem Auto-Save im Bearbeitungsmodus
    function bindStaticEntryAutoSave() {
        // Entprellter Auslöser für automatisches Speichern bei aktiver Eintrags-ID
        const triggerAutoSave = () => {
            if (entryIdInput.value.trim()) {
                if (staticAutoSaveDebounce !== null) {
                    window.clearTimeout(staticAutoSaveDebounce);
                }
                staticAutoSaveDebounce = window.setTimeout(saveEditedEntryAuto, 500);
            }
        };

        entryCategoryInput.addEventListener("change", triggerAutoSave);
        entryTitleInput.addEventListener("input", triggerAutoSave);
        entryTitleInput.addEventListener("blur", () => {
            if (entryIdInput.value.trim()) saveEditedEntryAuto();
        });
        entryContentInput.addEventListener("input", triggerAutoSave);
        entryContentInput.addEventListener("blur", () => {
            if (entryIdInput.value.trim()) saveEditedEntryAuto();
        });
        entryValidFromInput.addEventListener("change", triggerAutoSave);
        entryValidUntilInput.addEventListener("change", triggerAutoSave);
        entryIsActiveInput.addEventListener("change", triggerAutoSave);
    }

    /* ==========================================================================
       5. INITIALISIERUNG
       ========================================================================== */

    // Registriert alle Event-Listener für Formulare, Buttons und Kategoriefilter
    function bindEvents() {
        bindCrisisEvents();
        bindTileConfigsEvents();
        bindStaticEntryAutoSave();

        if (rotationIntervalInput) {
            rotationIntervalInput.addEventListener("input", () => {
                const parsed = Number.parseInt(rotationIntervalInput.value, 10);
                if (Number.isInteger(parsed) && parsed >= 8) {
                    updateRotationOffsetHint(parsed);
                }
                if (rotationDebounce !== null) {
                    window.clearTimeout(rotationDebounce);
                }
                rotationDebounce = window.setTimeout(saveRotationConfigAuto, 600);
            });
            rotationIntervalInput.addEventListener("change", saveRotationConfigAuto);
            rotationIntervalInput.addEventListener("blur", saveRotationConfigAuto);
        }

        if (entryForm) {
            entryForm.addEventListener("submit", handleEntryFormSubmit);
        }
        if (entryCancelButton) {
            entryCancelButton.addEventListener("click", resetEntryForm);
        }
        if (reloadModulesButton) {
            reloadModulesButton.addEventListener("click", () => loadModules());
        }
        // Kategoriefilter-Buttons umschalten und Liste neu rendern
        for (const button of filterButtons) {
            button.addEventListener("click", () => {
                activeCategoryFilter = button.dataset.category || "all";
                for (const other of filterButtons) {
                    other.classList.toggle("is-active", other === button);
                }
                renderStaticEntries();
            });
        }
    }

    // Initialisiert das Admin-Dashboard und lädt alle Daten vom Backend
    function bootstrap() {
        bindEvents();
        loadCrisisConfig();
        loadTileConfigs();
        loadRotationConfig();
        loadModules();
        loadStaticEntries();
    }

    // Startpunkt beim Laden der Seite
    bootstrap();
})();
