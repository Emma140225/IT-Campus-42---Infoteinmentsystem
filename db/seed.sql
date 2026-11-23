-- ============================================================================
-- TESTDATEN (SEED) FÜR ALLE 4 LAYOUT-TYPEN & STATISCHE EINTRÄGE
-- ============================================================================

-- 1. Layout: "metric" (Wetter)
SELECT upsert_module_data(
    'Wetter',
    'Aktuelles Wetter',
    '{
        "layout": "metric",
        "temperature": "14 °C",
        "condition": "Leicht bewölkt",
        "humidity": "62 %",
        "forecast": "Morgen 16 °C, sonnig"
    }'::jsonb
);

-- 2. Layout: "list" (VGN Nahverkehr)
SELECT upsert_module_data(
    'VGN',
    'Abfahrten Etage / Campus',
    '{
        "layout": "list",
        "items": [
            {"title": "Linie 30 -> Nürnberg Nordost", "subtitle": "Abfahrt in 4 Min (Gleis 1)"},
            {"title": "Linie 20 -> Erlangen Arcaden", "subtitle": "Abfahrt in 11 Min (Gleis 2)"},
            {"title": "S1 -> Bamberg", "subtitle": "Abfahrt in 18 Min (+2 Min Verspätung)"}
        ]
    }'::jsonb
);

-- 3. Layout: "alert" (Bundeswarndienst NINA - Beispiel ohne akute Großwarnung)
SELECT upsert_module_data(
    'Bundeswarndienst',
    'Katastrophenschutz & Warnungen',
    '{
        "layout": "alert",
        "severity": "Minor",
        "headline": "Keine akuten Gefahrenmeldungen",
        "description": "Aktuell liegen für den Standort keine amtlichen Unwetter- oder Gefahrenwarnungen vor."
    }'::jsonb
);

-- 4. Layout: "key_value" (Systemstatus / Campus-Info)
SELECT upsert_module_data(
    'CampusInfo',
    'IT-Campus Status',
    '{
        "layout": "key_value",
        "entries": [
            {"key": "WLAN Gäste", "value": "Online (IT-Campus-Guest)"},
            {"key": "Kaffeemaschine 2. OG", "value": "Betriebsbereit"},
            {"key": "Nächster Sprint-Review", "value": "Freitag, 14:00 Uhr"}
        ]
    }'::jsonb
);

-- 5. Statische Einträge (Geburtstage & Etagen-Hinweise)
INSERT INTO static_entries (category, title, content, valid_from, valid_until, is_active)
VALUES
    ('birthday', 'Alles Gute zum Geburtstag!', 'Heute feiert Max Mustermann Geburtstag – herzlichen Glückwunsch!',
    CURRENT_DATE, CURRENT_DATE + INTERVAL '1 day', TRUE),
    ('announcement', 'Wartungsfenster Serverraum', 'Am Donnerstag ab 18:00 Uhr finden kurze Netzwerkarbeiten auf der Etage statt.',
    CURRENT_DATE, CURRENT_DATE + INTERVAL '7 days', TRUE);