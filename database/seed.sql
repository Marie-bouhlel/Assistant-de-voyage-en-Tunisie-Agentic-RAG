-- Données de démonstration (hébergements fictifs, tarifs indicatifs).
INSERT INTO destinations (id, nom, gouvernorat, zone, description) VALUES
 (1, 'Hammamet', 'Nabeul', 'Cap Bon', 'Station balnéaire avec médina et fort'),
 (2, 'Nabeul', 'Nabeul', 'Cap Bon', 'Capitale de la poterie et de l''artisanat'),
 (3, 'Sousse', 'Sousse', 'Sahel', 'Ville portuaire, médina et ribat'),
 (4, 'Port El Kantaoui', 'Sousse', 'Sahel', 'Station touristique et port de plaisance'),
 (5, 'Kélibia', 'Nabeul', 'Cap Bon', 'Port de pêche dominé par un fort'),
 (6, 'El Haouaria', 'Nabeul', 'Cap Bon', 'Pointe du Cap Bon, grottes et faucons');

INSERT INTO hebergements (id, destination_id, nom, type, etoiles, prix_nuit_tnd, note_sur_10, piscine, bord_de_mer) VALUES
 (1, 1, 'Résidence Les Orangers', 'hotel', 3, 140, 7.8, 1, 0),
 (2, 1, 'Grand Hôtel du Golfe Bleu', 'hotel', 5, 420, 9.1, 1, 1),
 (3, 1, 'Dar El Yasmine', 'maison_hotes', NULL, 180, 8.9, 0, 0),
 (4, 1, 'Hôtel Sable d''Or', 'hotel', 4, 260, 8.2, 1, 1),
 (5, 2, 'Dar Céramique', 'maison_hotes', NULL, 120, 8.7, 0, 0),
 (6, 2, 'Auberge des Potiers', 'auberge', NULL, 55, 7.4, 0, 0),
 (7, 2, 'Hôtel Néapolis Plage', 'hotel', 3, 150, 7.6, 1, 1),
 (8, 3, 'Hôtel du Ribat', 'hotel', 3, 130, 7.5, 0, 0),
 (9, 3, 'Palais Marina Sousse', 'hotel', 5, 390, 8.8, 1, 1),
 (10, 3, 'Dar Médina Soussia', 'maison_hotes', NULL, 160, 9.0, 0, 0),
 (11, 3, 'Auberge Boujaafar', 'auberge', NULL, 60, 6.9, 0, 1),
 (12, 4, 'Kantaoui Golf Resort', 'hotel', 4, 310, 8.4, 1, 1),
 (13, 4, 'Hôtel La Voile', 'hotel', 3, 190, 7.9, 1, 1),
 (14, 5, 'Dar du Fort', 'maison_hotes', NULL, 110, 8.6, 0, 1),
 (15, 6, 'Gîte des Faucons', 'auberge', NULL, 70, 8.0, 0, 0);

INSERT INTO activites (id, destination_id, nom, categorie, prix_tnd, duree_heures, saison) VALUES
 (1, 1, 'Visite de la kasbah de Hammamet', 'culture', 8, 1.5, 'toute_annee'),
 (2, 1, 'Balade en bateau dans le golfe', 'nautique', 45, 3, 'ete'),
 (3, 1, 'Jet-ski', 'nautique', 80, 0.5, 'ete'),
 (4, 1, 'Visite du site de Pupput', 'culture', 10, 2, 'toute_annee'),
 (5, 2, 'Atelier d''initiation à la poterie', 'artisanat', 35, 2, 'toute_annee'),
 (6, 2, 'Visite guidée du souk', 'artisanat', 20, 2, 'toute_annee'),
 (7, 2, 'Visite du musée archéologique de Nabeul', 'culture', 7, 1.5, 'toute_annee'),
 (8, 3, 'Visite du ribat de Sousse', 'culture', 8, 1.5, 'toute_annee'),
 (9, 3, 'Visite du musée archéologique de Sousse', 'culture', 10, 2, 'toute_annee'),
 (10, 3, 'Promenade guidée dans la médina', 'culture', 25, 2.5, 'toute_annee'),
 (11, 4, 'Parcours de golf 18 trous', 'detente', 150, 4, 'toute_annee'),
 (12, 4, 'Plongée découverte', 'nautique', 120, 3, 'ete'),
 (13, 5, 'Visite du fort de Kélibia', 'culture', 8, 1.5, 'toute_annee'),
 (14, 5, 'Journée plage à Mansoura', 'detente', 0, 5, 'ete'),
 (15, 6, 'Visite des grottes romaines', 'nature', 7, 1.5, 'toute_annee'),
 (16, 6, 'Observation des rapaces', 'nature', 30, 3, 'printemps');
