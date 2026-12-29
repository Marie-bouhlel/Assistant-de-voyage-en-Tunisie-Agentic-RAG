-- Base relationnelle « catalogue touristique » (données de démonstration).
-- Les hébergements sont fictifs ; les tarifs sont indicatifs et inventés pour le projet.
PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS activites;
DROP TABLE IF EXISTS hebergements;
DROP TABLE IF EXISTS destinations;

CREATE TABLE destinations (
    id           INTEGER PRIMARY KEY,
    nom          TEXT NOT NULL UNIQUE,
    gouvernorat  TEXT NOT NULL,
    zone         TEXT NOT NULL CHECK (zone IN ('Cap Bon', 'Sahel')),
    description  TEXT NOT NULL
);

CREATE TABLE hebergements (
    id              INTEGER PRIMARY KEY,
    destination_id  INTEGER NOT NULL REFERENCES destinations(id),
    nom             TEXT NOT NULL,
    type            TEXT NOT NULL CHECK (type IN ('hotel', 'maison_hotes', 'auberge')),
    etoiles         INTEGER CHECK (etoiles BETWEEN 1 AND 5),
    prix_nuit_tnd   REAL NOT NULL CHECK (prix_nuit_tnd > 0),
    note_sur_10     REAL NOT NULL CHECK (note_sur_10 BETWEEN 0 AND 10),
    piscine         INTEGER NOT NULL CHECK (piscine IN (0, 1)),
    bord_de_mer     INTEGER NOT NULL CHECK (bord_de_mer IN (0, 1))
);

CREATE TABLE activites (
    id              INTEGER PRIMARY KEY,
    destination_id  INTEGER NOT NULL REFERENCES destinations(id),
    nom             TEXT NOT NULL,
    categorie       TEXT NOT NULL CHECK (categorie IN ('culture', 'nautique', 'nature', 'artisanat', 'detente')),
    prix_tnd        REAL NOT NULL CHECK (prix_tnd >= 0),
    duree_heures    REAL NOT NULL CHECK (duree_heures > 0),
    saison          TEXT NOT NULL CHECK (saison IN ('toute_annee', 'ete', 'printemps'))
);

CREATE INDEX idx_hebergements_destination ON hebergements(destination_id);
CREATE INDEX idx_activites_destination ON activites(destination_id);
