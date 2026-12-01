-- ============================================================================
-- 1. TABELLEN
-- ============================================================================

-- Zentrale Modul-Steuerung (gelesen vom Backend & Frontend, bearbeitet via /admin)
CREATE TABLE modules (
    module_name        VARCHAR(64) PRIMARY KEY,              -- z.B. 'VGN', 'Wetter', 'Bundeswarndienst'
    display_title      VARCHAR(120) NOT NULL,                -- Anzeigename auf der Kachel
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,        -- Sichtbarkeit auf dem Flur-Monitor
    display_order      SMALLINT NOT NULL DEFAULT 100,        -- Sortierung der Kacheln
    poll_interval_sec  INTEGER NOT NULL DEFAULT 3600         -- Abrufintervall in Sekunden (z.B. 60 oder 3600)
                       CHECK (poll_interval_sec >= 10),
    current_slot       SMALLINT NOT NULL DEFAULT 0           -- Zeiger auf den aktuellsten Ringpuffer-Slot
                       CHECK (current_slot BETWEEN 0 AND 2),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Generischer Datenspeicher mit 3er-Ringpuffer und JSONB-Payload
CREATE TABLE module_data (
    module_name        VARCHAR(64) NOT NULL
                       REFERENCES modules(module_name) ON DELETE CASCADE,
    slot               SMALLINT NOT NULL
                       CHECK (slot BETWEEN 0 AND 2),         -- Fester 3er-Ringpuffer: 0, 1, 2
    payload            JSONB NOT NULL,                       -- Flexibler API-Inhalt inkl. "layout"-Feld
    fetched_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (module_name, slot)
);

-- Optionaler GIN-Index, falls später direkt in JSONB-Feldern gefiltert wird
CREATE INDEX idx_module_data_payload ON module_data USING GIN (payload);

-- Manuell gepflegte Inhalte (Geburtstage, Etagen-Hinweise)
CREATE TABLE static_entries (
    id                 SERIAL PRIMARY KEY,
    category           VARCHAR(32) NOT NULL                  -- z.B. 'birthday', 'announcement'
                       CHECK (category IN ('birthday', 'announcement', 'info')),
    title              VARCHAR(150) NOT NULL,
    content            TEXT NOT NULL,
    valid_from         DATE NOT NULL DEFAULT CURRENT_DATE,
    valid_until        DATE,                                 -- NULL = unbefristet sichtbar
    is_active          BOOLEAN NOT NULL DEFAULT TRUE,
    image_url          VARCHAR(255) DEFAULT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ============================================================================
-- 2. ATOMARE RINGPUFFER-FUNKTION FÜR DAS BACKEND (Person 1 / 3 / 4)
-- ============================================================================
-- Berechnet Modulo 3 direkt in der DB, schreibt den nächsten Slot und
-- aktualisiert current_slot in einer einzigen Transaktion (100% Race-Condition-frei).

CREATE OR REPLACE FUNCTION upsert_module_data(
    p_module_name VARCHAR(64),
    p_display_title VARCHAR(120),
    p_payload JSONB
) RETURNS SMALLINT AS $$
DECLARE
    v_next_slot SMALLINT;
BEGIN
    -- Modul automatisch anlegen, falls ein neues API-Modul zum ersten Mal läuft
    INSERT INTO modules (module_name, display_title, current_slot)
    VALUES (p_module_name, p_display_title, 2) -- Start bei 2, damit erster Write auf Slot 0 landet
    ON CONFLICT (module_name) DO NOTHING;

    -- Zeile sperren & nächsten Ringpuffer-Slot per Modulo 3 berechnen
    UPDATE modules
    SET current_slot = (current_slot + 1) % 3,
        updated_at   = NOW()
    WHERE module_name = p_module_name
    RETURNING current_slot INTO v_next_slot;

    -- Payload in den berechneten Slot schreiben (ältesten Eintrag überschreiben)
    INSERT INTO module_data (module_name, slot, payload, fetched_at)
    VALUES (p_module_name, v_next_slot, p_payload, NOW())
    ON CONFLICT (module_name, slot)
    DO UPDATE SET
        payload    = EXCLUDED.payload,
        fetched_at = EXCLUDED.fetched_at;

    RETURN v_next_slot;
END;
$$ LANGUAGE plpgsql;


-- ============================================================================
-- 3. ECHTZEIT-PUSH TRIGGER (LISTEN / NOTIFY für Person 2)
-- ============================================================================

CREATE OR REPLACE FUNCTION notify_terminal_update() RETURNS TRIGGER AS $$
DECLARE
    v_payload JSONB;
BEGIN
    IF TG_TABLE_NAME = 'module_data' THEN
        v_payload := jsonb_build_object(
            'event', 'data_updated',
            'module', NEW.module_name,
            'slot', NEW.slot,
            'timestamp', NEW.fetched_at
        );
    ELSIF TG_TABLE_NAME = 'modules' THEN
        -- Nur benachrichtigen, wenn Sichtbarkeit/Reihenfolge im Admin-UI geändert wurde
        IF OLD.is_active IS DISTINCT FROM NEW.is_active
           OR OLD.display_order IS DISTINCT FROM NEW.display_order
           OR OLD.display_title IS DISTINCT FROM NEW.display_title THEN
            v_payload := jsonb_build_object(
                'event', 'config_updated',
                'module', NEW.module_name,
                'is_active', NEW.is_active
            );
        ELSE
            RETURN NEW; -- Reines current_slot-Update nicht doppelt pushen
        END IF;
    ELSIF TG_TABLE_NAME = 'static_entries' THEN
        v_payload := jsonb_build_object(
            'event', 'static_updated',
            'id', COALESCE(NEW.id, OLD.id)
        );
    END IF;

    PERFORM pg_notify('terminal_updates', v_payload::TEXT);
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_notify_module_data
    AFTER INSERT OR UPDATE ON module_data
    FOR EACH ROW EXECUTE FUNCTION notify_terminal_update();

CREATE TRIGGER trg_notify_modules_config
    AFTER UPDATE ON modules
    FOR EACH ROW EXECUTE FUNCTION notify_terminal_update();

CREATE TRIGGER trg_notify_static_entries
    AFTER INSERT OR UPDATE OR DELETE ON static_entries
    FOR EACH ROW EXECUTE FUNCTION notify_terminal_update();


-- ============================================================================
-- 4. FERTIGE VIEW FÜR DEN Flur-Monitor (Person 5 / FrontendDataExtractor)
-- ============================================================================

CREATE OR REPLACE VIEW v_active_monitor_tiles AS
SELECT
    m.module_name,
    m.display_title,
    m.display_order,
    m.current_slot,
    d.payload,
    d.fetched_at
FROM modules m
JOIN module_data d
  ON d.module_name = m.module_name
 AND d.slot = m.current_slot
WHERE m.is_active = TRUE
ORDER BY m.display_order ASC, m.module_name ASC;