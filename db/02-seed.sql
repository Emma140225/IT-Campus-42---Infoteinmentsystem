-- ============================================================================
-- TESTDATEN (SEED) PASSEND ZU DEN PRODUKTIVEN BACKEND-MODULEN
-- ============================================================================

-- 1. Layout: "metric" (Wetter in Nürnberg -> Modul-Key: weather)
SELECT upsert_module_data(
    'weather',
    'Wetter in Nürnberg',
    '{
        "layout": "metric",
        "value": "14 °C",
        "label": "Leicht bewölkt",
        "sub_metrics": {
            "Stadt": "Nürnberg",
            "Luftfeuchte": "62 %",
            "Wind": "11.5 km/h"
        }
    }'::jsonb
);

-- 2. Layout: "list" (VGN Nahverkehr -> Modul-Key: VGN)
SELECT upsert_module_data(
    'VGN',
    'Abfahrten BFW Nürnberg',
    '{
        "layout": "list",
        "items": [
            {"primary": "Linie 30 -> Nürnberg Nordost", "secondary": "Abfahrt: 08:14 (+0)", "badge": "30"},
            {"primary": "Linie 20 -> Erlangen Arcaden", "secondary": "Abfahrt: 08:21 (+1)", "badge": "20"},
            {"primary": "S1 -> Bamberg", "secondary": "Abfahrt: 08:28 (+2)", "badge": "S1"}
        ]
    }'::jsonb
);

-- 3. Layout: "alert" (Bundeswarndienst NINA -> Modul-Key: NINA)
SELECT upsert_module_data(
    'NINA',
    'Warnmeldungen Großraum Nürnberg',
    '{
        "layout": "alert",
        "has_critical": false,
        "alerts": [
            {
                "id": "seed-nina-1",
                "severity": "Minor",
                "headline": "Keine akuten Gefahrenmeldungen",
                "area": "Großraum Nürnberg",
                "description": "Aktuell liegen für den Standort keine amtlichen Unwetter- oder Gefahrenwarnungen vor."
            }
        ]
    }'::jsonb
);

-- 4. Statische Einträge (Geburtstage, Ankündigungen & Hinweise)
INSERT INTO static_entries (category, title, content, valid_from, valid_until, is_active)
VALUES
    ('birthday', 'Alles Gute zum Geburtstag!', 'Heute feiert Max Mustermann Geburtstag – herzlichen Glückwunsch!',
    CURRENT_DATE, CURRENT_DATE + INTERVAL '1 day', TRUE),
    ('announcement', 'Wartungsfenster Serverraum', 'Am Donnerstag ab 18:00 Uhr finden kurze Netzwerkarbeiten auf der Etage statt.',
    CURRENT_DATE, CURRENT_DATE + INTERVAL '7 days', TRUE);
