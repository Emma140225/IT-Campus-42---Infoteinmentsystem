/**
 * tile_renderers.js | @SvSe
 * Kapselt alle Kachel-Layout-Renderer (list, metric, key_value, alert)
 * inklusive Wetter-Hintergrundbildern und sicherer Icon-Einbindung.
 */
// Kapselt die Kachel-Renderer in einer IIFE und exportiert sie über window.NexusTileRenderers
(function (global) {
    "use strict";

    // Hilfsfunktion zur sicheren DOM-Erstellung aus ui_common.js importieren
    const { createEl } = global.NexusUI;

    /** Erzeugt eine passende Wetter-Hintergrundgrafik (Data-URI SVG) passend zum Wetterzustand. */
    function resolveWeatherBackdropUri(labelText) {
        const label = String(labelText || "").toLowerCase();
        let svg = "";

        if (label.includes("gewitter")) {
            svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450">
              <defs>
                <linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#1E293B"/><stop offset="100%" stop-color="#0F172A"/></linearGradient>
              </defs>
              <rect width="800" height="450" fill="url(#g)"/>
              <circle cx="590" cy="145" r="95" fill="#475569" opacity="0.55"/>
              <circle cx="665" cy="160" r="80" fill="#334155" opacity="0.65"/>
              <circle cx="520" cy="170" r="70" fill="#64748B" opacity="0.45"/>
              <polygon points="595,215 555,305 595,305 570,390 645,280 602,280" fill="#FBBF24" opacity="0.85"/>
            </svg>`;
        } else if (label.includes("schnee")) {
            svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450">
              <defs>
                <linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#334155"/><stop offset="100%" stop-color="#1E3A5F"/></linearGradient>
              </defs>
              <rect width="800" height="450" fill="url(#g)"/>
              <circle cx="610" cy="130" r="95" fill="#CBD5E1" opacity="0.35"/>
              <circle cx="685" cy="150" r="78" fill="#E2E8F0" opacity="0.3"/>
              <g fill="#F8FAFC" opacity="0.8">
                <circle cx="530" cy="260" r="6"/><circle cx="585" cy="295" r="7"/><circle cx="645" cy="255" r="6"/>
                <circle cx="705" cy="305" r="7"/><circle cx="560" cy="355" r="6"/><circle cx="625" cy="370" r="5"/>
                <circle cx="680" cy="365" r="6"/><circle cx="490" cy="320" r="5"/>
              </g>
            </svg>`;
        } else if (label.includes("regen") || label.includes("schauer") || label.includes("niesel")) {
            svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450">
              <defs>
                <linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#1E3A5F"/><stop offset="100%" stop-color="#0F172A"/></linearGradient>
              </defs>
              <rect width="800" height="450" fill="url(#g)"/>
              <circle cx="595" cy="130" r="95" fill="#64748B" opacity="0.48"/>
              <circle cx="675" cy="148" r="82" fill="#475569" opacity="0.55"/>
              <circle cx="520" cy="155" r="72" fill="#94A3B8" opacity="0.35"/>
              <g stroke="#60A5FA" stroke-width="4" stroke-linecap="round" opacity="0.75">
                <line x1="535" y1="240" x2="515" y2="295"/><line x1="580" y1="245" x2="560" y2="300"/>
                <line x1="625" y1="240" x2="605" y2="295"/><line x1="670" y1="245" x2="650" y2="300"/>
                <line x1="555" y1="320" x2="535" y2="375"/><line x1="610" y1="325" x2="590" y2="380"/>
                <line x1="660" y1="320" x2="640" y2="375"/>
              </g>
            </svg>`;
        } else if (label.includes("nebel")) {
            svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450">
              <defs>
                <linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#334155"/><stop offset="100%" stop-color="#1E293B"/></linearGradient>
              </defs>
              <rect width="800" height="450" fill="url(#g)"/>
              <g stroke="#CBD5E1" stroke-width="14" stroke-linecap="round" opacity="0.38">
                <line x1="430" y1="130" x2="730" y2="130"/>
                <line x1="470" y1="185" x2="755" y2="185"/>
                <line x1="410" y1="240" x2="715" y2="240"/>
                <line x1="460" y1="295" x2="745" y2="295"/>
              </g>
            </svg>`;
        } else if (label.includes("klar") || label.includes("sonn")) {
            svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450">
              <defs>
                <linearGradient id="sky" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#0C4A6E"/><stop offset="100%" stop-color="#1D4ED8"/></linearGradient>
                <radialGradient id="sun" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#FDE047"/><stop offset="55%" stop-color="#F59E0B" stop-opacity="0.75"/><stop offset="100%" stop-color="#F59E0B" stop-opacity="0"/></radialGradient>
              </defs>
              <rect width="800" height="450" fill="url(#sky)"/>
              <circle cx="635" cy="145" r="165" fill="url(#sun)"/>
              <circle cx="635" cy="145" r="68" fill="#FACC15" opacity="0.9"/>
            </svg>`;
        } else {
            // Standard: Teilweise bewölkt / Bewölkt
            svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 450">
              <defs>
                <linearGradient id="sky" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stop-color="#1E3A5F"/><stop offset="100%" stop-color="#27364B"/></linearGradient>
                <radialGradient id="sun" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#FDE047" stop-opacity="0.9"/><stop offset="100%" stop-color="#F59E0B" stop-opacity="0"/></radialGradient>
              </defs>
              <rect width="800" height="450" fill="url(#sky)"/>
              <circle cx="565" cy="125" r="110" fill="url(#sun)"/>
              <circle cx="565" cy="125" r="46" fill="#FACC15" opacity="0.8"/>
              <circle cx="615" cy="180" r="82" fill="#E2E8F0" opacity="0.42"/>
              <circle cx="685" cy="195" r="68" fill="#CBD5E1" opacity="0.48"/>
              <circle cx="545" cy="200" r="62" fill="#F1F5F9" opacity="0.38"/>
            </svg>`;
        }

        return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
    }

    /** Erzeugt ein sicheres Bild-Element für bekannte lokale oder HTTPS-Pfade. */
    function createSafeIcon(imageUrl, className) {
        if (typeof imageUrl !== "string") {
            return null;
        }
        const trimmed = imageUrl.trim();
        if (!trimmed || !/^(?:\/media\/|\/static\/|https?:\/\/)/i.test(trimmed)) {
            return null;
        }
        const img = document.createElement("img");
        img.src = trimmed;
        img.alt = "";
        img.className = className;
        img.loading = "lazy";
        img.addEventListener("error", () => img.remove());
        return img;
    }

    /** Ordnet eine Alert-Schweregradstufe der passenden CSS-Klasse zu. */
    function resolveAlertSeverityClass(severity) {
        const normalized = String(severity || "").toLowerCase();
        if (normalized === "extreme" || normalized === "severe") {
            return "severity-critical";
        }
        if (normalized === "moderate") {
            return "severity-warning";
        }
        return "";
    }

    /** Rendert ein Listen-Slide XSS-sicher (mit kompakter Darstellung ab 4 Einträgen). */
    function renderListLayout(payload, accentClass = "") {
        const items = Array.isArray(payload.items) ? payload.items : [];
        if (items.length === 0) {
            return createEl("p", "tile-empty-state", "Keine aktuellen Einträge vorhanden.");
        }

        const listClass = items.length >= 4 ? "tile-list is-dense-list" : "tile-list";
        const list = createEl("ul", listClass);
        for (const item of items) {
            const extraClasses = [accentClass, item.severityClass || ""].filter(Boolean).join(" ");
            const listItem = createEl("li", extraClasses ? `tile-item ${extraClasses}` : "tile-item");

            const iconEl = createSafeIcon(item.image_url, "item-icon");
            if (iconEl) {
                listItem.appendChild(iconEl);
            }

            const texts = createEl("div", "item-texts");
            texts.appendChild(createEl("div", "item-primary", String(item.primary || "")));
            if (item.secondary) {
                texts.appendChild(createEl("div", "item-secondary", String(item.secondary)));
            }
            listItem.appendChild(texts);

            if (item.badge) {
                listItem.appendChild(createEl("span", "item-badge", String(item.badge)));
            }
            list.appendChild(listItem);
        }
        return list;
    }

    /** Rendert ein Metric-Slide (Wetter in Nürnberg) mit atmosphärischem Hintergrundbild. */
    function renderMetricLayout(payload) {
        const wrapper = createEl("div", "metric-weather-wrap");

        const backdrop = createEl("div", "metric-weather-backdrop");
        backdrop.style.backgroundImage = resolveWeatherBackdropUri(payload.label);
        wrapper.appendChild(backdrop);

        const hero = createEl("div", "metric-hero");
        const iconEl = createSafeIcon(payload.image_url, "metric-icon");
        if (iconEl) {
            hero.appendChild(iconEl);
        }

        const heroTexts = createEl("div", "metric-hero-texts");
        heroTexts.appendChild(createEl("div", "metric-value", String(payload.value ?? "—")));
        if (payload.label) {
            heroTexts.appendChild(createEl("div", "metric-label", String(payload.label)));
        }
        hero.appendChild(heroTexts);
        wrapper.appendChild(hero);

        const subMetrics = payload.sub_metrics && typeof payload.sub_metrics === "object"
            ? Object.entries(payload.sub_metrics)
            : [];

        if (subMetrics.length > 0) {
            const subGrid = createEl("div", "metric-sub-grid");
            for (const [key, value] of subMetrics) {
                const subCard = createEl("div", "metric-sub-item");
                subCard.appendChild(createEl("div", "metric-sub-key", String(key)));
                subCard.appendChild(createEl("div", "metric-sub-value", String(value)));
                subGrid.appendChild(subCard);
            }
            wrapper.appendChild(subGrid);
        }

        return wrapper;
    }

    /** Rendert ein Key-Value-Slide. */
    function renderKeyValueLayout(payload) {
        const pairs = payload.pairs && typeof payload.pairs === "object"
            ? Object.entries(payload.pairs)
            : [];

        if (pairs.length === 0) {
            return createEl("p", "tile-empty-state", "Keine Kennwerte vorhanden.");
        }

        const list = createEl("ul", "kv-list");
        for (const [key, value] of pairs) {
            const row = createEl("li", "kv-row");
            row.appendChild(createEl("span", "kv-key", String(key)));
            row.appendChild(createEl("span", "kv-value", String(value)));
            list.appendChild(row);
        }
        return list;
    }

    /** Rendert ein Alert-Slide (z. B. Warnmeldungen). */
    function renderAlertLayout(payload) {
        const alerts = Array.isArray(payload.alerts) ? payload.alerts : [];
        if (alerts.length === 0) {
            return createEl("p", "tile-empty-state", "Keine aktiven Warnmeldungen.");
        }

        const list = createEl("ul", "tile-list");
        for (const alert of alerts) {
            const severityClass = resolveAlertSeverityClass(alert.severity);
            const listItem = createEl(
                "li",
                severityClass ? `tile-item ${severityClass}` : "tile-item",
            );

            const iconEl = createSafeIcon(alert.image_url, "item-icon");
            if (iconEl) {
                listItem.appendChild(iconEl);
            }

            const texts = createEl("div", "item-texts");
            texts.appendChild(createEl("div", "item-primary", String(alert.headline || "Warnmeldung")));

            const detailParts = [alert.area, alert.description]
                .map((value) => String(value || "").trim())
                .filter(Boolean);
            if (detailParts.length > 0) {
                texts.appendChild(createEl("div", "item-secondary", detailParts.join(" – ")));
            }
            listItem.appendChild(texts);

            if (alert.severity) {
                listItem.appendChild(createEl("span", "item-badge", String(alert.severity)));
            }
            list.appendChild(listItem);
        }
        return list;
    }

    // Zuordnungstabelle von Layout-Typen zu den jeweiligen Render-Funktionen
    const LAYOUT_RENDERERS = {
        list: (payload, accentClass) => renderListLayout(payload, accentClass),
        metric: (payload) => renderMetricLayout(payload),
        key_value: (payload) => renderKeyValueLayout(payload),
        alert: (payload) => renderAlertLayout(payload),
    };

    /** Wählt den passenden Renderer für ein Slide aus oder zeigt den Leerzustand. */
    function renderSlideNode(slide, emptyText) {
        const renderer = LAYOUT_RENDERERS[slide.layout];
        if (!renderer) {
            return createEl("p", "tile-empty-state", emptyText);
        }
        return renderer(slide.payload, slide.accentClass || "");
    }

    // Öffentliche Renderer-Schnittstelle global bereitstellen
    global.NexusTileRenderers = {
        renderSlideNode,
    };
})(window);
