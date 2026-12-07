# Dictionnaire de données — ZITOUNA

Chaque table d'entrée peut être fournie en **CSV, XLSX ou JSON** (liste d'objets ou `{"records": [...]}`). Le chargeur (`core/io.py`) cherche `<table>.csv`, puis `.xlsx`, puis `.json`, et vérifie les colonnes obligatoires, les types, les bornes, l'unicité des clés et les clés étrangères.

Les fichiers propres à une instance sont dans `data/<size>/` et sont produits par `python -m generator.make_instance --size small|medium --seed 42`. Les fichiers communs sont `data/params.json` et `data/grades.json`.

**Légende :** R = donnée réelle (approchée), S = donnée synthétique (générateur à graine).

## Échelle réelle de référence
- Campagne 2025-2026 : environ 500 000 t d'huile, 413 100 t exportées de novembre 2025 à octobre 2026 (ONAGRI et presse économique tunisienne). Nos instances représentent un **groupement oléicole** : l'échelle est réduite de plusieurs ordres de grandeur, mais les ratios sont conservés.
- Rendement en huile de 18 à 22 % (ONAGRI, littérature) ; margines de 0,8 à 1,2 m³ par tonne d'olives (littérature sur la trituration à 3 phases).
- Seuils du Conseil oléicole international (COI) : vierge extra (EVOO) acidité ≤ 0,8 %, vierge (VO) ≤ 2,0 %, peroxydes ≤ 20 meq O₂/kg ; lampante > 2 %.

## Tables d'instance (`data/<size>/`)

### zones.csv — zones de production (délégations), ensemble I
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| zone_id | str | – | Z01… | S | identifiant |
| name | str | – | – | R | nom de la délégation |
| governorate | str | – | Sfax, Sousse, Monastir, Mahdia, Kairouan | R | gouvernorat |
| lat, lon | float | degrés | 30–38 / 7–12 | R (±2 km) | coordonnées approchées du chef-lieu |
| peak_t_day | float | t/jour | ≥ 0 | S | d_i : olives au pic (1,5 × récolte moyenne de la zone) |
| is_bio | 0/1 | – | – | S | bio_i : zone contenant des vergers bio |

### mills.csv — huileries candidates, ensemble J (M = huileries ouvertes)
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| mill_id | str | – | H01… | S | identifiant |
| name | str | – | – | S | nom |
| zone_id | str | – | ∈ zones | S | zone d'implantation |
| lat, lon | float | degrés | – | S | position (zone ± 3 km) |
| is_bio | 0/1 | – | – | S | bio_j : huilerie certifiée bio |
| n_lines | int | – | 1–10 | S | nombre de lignes de trituration (ensemble L) |
| smax_m3 | float | m³ | ≥ 0 | S | S_max : capacité des bassins de margines |
| evap_m3_halfday | float | m³/demi-journée | ≥ 0 | S | evap_t : évaporation |
| prod_cost_t | float | TND/t olives | 25–35 | S | coût_prod |

### mill_levels.csv — niveaux de capacité, ensemble K
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| mill_id | str | – | ∈ mills | S | huilerie |
| level_k | int | – | 1–3 | S | niveau |
| cap_t_day | float | t olives/jour | ≥ 0 | S | Cap_k (25 %, 40 % et 60 % de Σ d_i) |
| fixed_cost | float | TND/campagne | ≥ 0 | S | f_jk = 900·Cap^0,7 (×1,2 si bio) ± 10 % |

### orchards.csv — vergers, ensemble V
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| orchard_id | str | – | V001… | S | identifiant |
| zone_id | str | – | ∈ zones | S | zone (donc huilerie m(v) via M1) |
| lat, lon | float | degrés | zone ± 7 km | S | position |
| variety | str | – | chemlali, chetoui | S | variété (70 % Chemlali) |
| is_bio | 0/1 | – | – | S | verger bio (uniquement en zone bio) |
| q_t | float | t olives | ≥ 0 | S | Q_v ; Σ Q_v = 75 % de la capacité des équipes |
| mat_start, mat_end | int | jour | 1–T | S | [a_v, b_v] : fenêtre de maturité optimale |
| tw_open_h, tw_close_h | float | heure | 0–24 | S | [e_i, l_i] : fenêtre de collecte |
| service_h | float | h | ≥ 0 | S | temps de chargement |

### teams.json — équipes de cueillette, ensemble E
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| team_id | str | – | E01… | S | identifiant |
| prod_t_day | float | t/jour | 8–14 | S | prod_e |
| cost_day | float | TND/jour | 600–900 | S | coût_e (environ 10 cueilleurs) |
| max_days | int | jours | ⌈0,8·T⌉ | S | MaxDays_e |

### trucks.csv — camions (flotte disponible dans chaque huilerie ouverte), ensemble K de M3
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| truck_id | str | – | K1… | S | identifiant |
| capacity_t | float | t | 20 | S | C |
| fixed_cost | float | TND/jour | 150 | S | F_truck |
| cost_km | float | TND/km | 1,2 | S | coût kilométrique (gasoil + usure) |

### weather.json — météo, R ⊂ T
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| day | int | jour | 1–T | S | jour de campagne |
| rain | 0/1 | – | – | S | jour de pluie (probabilité 10 %, jamais le jour 1) |

### outages.csv — pannes d'huileries (vide en S0)
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| mill_id | str | – | ∈ mills | S | huilerie en panne |
| day_start, day_end | int | jour | 1–T | S | période où la capacité est nulle (S3) |

### products.csv — types de lots, ensemble P (variété × bio)
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| product_p | str | – | CHEM_CONV, CHEM_BIO, CHET_CONV, CHET_BIO | S | type |
| variety | str | – | – | S | variété |
| is_bio | 0/1 | – | – | S | bio |
| yield_r | float | t huile/t olives | 0,18–0,22 | R (plage) | r_p (Chemlali 0,21 ; Chétoui 0,19) |
| setup_cost | float | TND/lancement | – | S | s_p (bio 800 > conv 300 : nettoyage) |
| acid_base | float | % | – | S | acidité à âge 0 |
| perox_base | float | meq O₂/kg | – | S | peroxydes à âge 0 |
| poly_base | float | mg/kg | – | S | polyphénols à âge 0 (Chétoui plus riche) |

### markets.csv — marchés, ensemble K de M6
| colonne | type | unité | R/S | description |
|---|---|---|---|---|
| market_k | str | – | R | IT, ES, US, CA, CN, LOCAL, NEG (négociant vrac, synthétique) |
| name | str | – | R | nom |
| is_eu | 0/1 | – | R | soumis au contingent UE |
| is_export | 0/1 | – | R | 0 = marché local (sans conteneur) |

### market_prices.xlsx — prix et demandes, p_gkt et dem_gkt
| colonne | type | unité | plage | R/S | description |
|---|---|---|---|---|---|
| grade_g | str | – | ∈ grades | – | grade |
| market_k | str | – | ∈ markets | – | marché |
| month_t | int | mois | 1 (novembre) – 12 (octobre) | – | mois de campagne |
| price_tnd_t | float | TND/t | ≥ 0 | S | prix initial du grade × facteur marché × saison (+1,2 %/mois) ± 4 % |
| demand_t | float | t/mois | ≥ 0 | S | demande maximale mensuelle = 0,8 × huile attendue × part du grade × part du marché ± 30 % ; nulle pour la lampante aux US, CA et CN ; NEG = huile attendue (débouché quasi illimité) |

### ports.csv — ports, ensemble P de M6
| colonne | type | unité | R/S | description |
|---|---|---|---|---|
| port_p | str | – | R | SFX, SOU, RDS |
| name | str | – | R | Sfax, Sousse, Radès |
| lat, lon | float | degrés | R | position approchée |

### shipping.csv — coûts d'expédition
| colonne | type | unité | R/S | description |
|---|---|---|---|---|
| port_p, market_k | str | – | – | couple port × marché d'export |
| fixed_cost | float | TND/expédition | S | F_pkt (≈ 2 500, ajusté par port) |
| container_cost | float | TND/conteneur | S | coût_conteneur (UE 3 500–3 800, Amérique 9 000–9 500, Chine 11 000) |

### instance.json — paramètres propres à l'instance
`size`, `seed`, `horizon_days` (T), `n_months` (12), `budget_tnd` (B = 75 % du coût d'ouverture de toutes les huileries au niveau max), `d_max_km` (D_max ≥ 60 km, et ≥ 1,15 × la plus grande distance zone→huilerie la plus proche), `m1_days_equiv` (jours pour annualiser le coût de transport de M1), `tank_capacity_t` (Cap_cuves = 60 % de l'huile attendue), `eu_quota_t` (contingent UE = 50 %), `grade_demand_min_t` (D_g par grade).

## Fichiers communs (`data/`)

### grades.json — grades commerciaux, ensemble G
| colonne | type | unité | R/S | description |
|---|---|---|---|---|
| grade_g | str | – | R | EVOO, VO, EVOO_BIO, LAMPANTE |
| label | str | – | R | libellé |
| acid_max | float | % | R (COI) | amax_g |
| perox_max | float | meq O₂/kg | R (COI) | πmax_g |
| poly_min | float | mg/kg | S | φmin_g (critère commercial) |
| defect_max | float | médiane panel | R (COI) | dmax_g : EVOO = 0, VO ≤ 3,5 |
| is_bio | 0/1 | – | – | grade réservé aux lots bio |
| price_init | float | TND/t | S | prix de l'itération 0 de la boucle M5⇄M6 |

### params.json — valeurs par défaut (toutes synthétiques sauf mention)
| clé | unité | défaut | rôle |
|---|---|---|---|
| campaign_start | date | 2026-11-10 | jour 1 de la récolte |
| road_factor | – | 1,3 | distance routière = haversine × 1,3 |
| road_knn | – | 4 | voisins par nœud dans le graphe routier synthétique |
| truck_speed_kmh | km/h | 45 | τ_ij = distance / vitesse |
| cost_tkm | TND/(t·km) | 0,25 | c_ij de M1 |
| co2_kg_per_km | kg/km | 0,9 | facteur d'émission d'un camion diesel |
| harvest_penalty_early/late_tnd_t_day | TND/(t·jour) | 15 / 25 | p_vt hors fenêtre de maturité |
| p_short_tnd_t | TND/t | 3 000 | P_short : récolte non réalisée |
| one_harvest_per_orchard_day | bool | false | option (M2.6) |
| m2_window_slack_days | jours | 5 | récolte autorisée seulement dans [a_v − 5, b_v + 5] (taille du modèle) |
| m2_yard_buffer | – | 0,5 | β : l'aire de stockage accepte jusqu'à (1 + β) × capacité journalière (M2.4) |
| trips_per_day | – | 2 | tournées par camion et par jour (M3) ; capacité de collecte (M2.7) |
| mill_open_h, mill_close_h, noon_h | h | 6 / 20 / 12 | ouverture, fermeture H, bascule matin/après-midi |
| m3_max_nodes | – | 25 | taille max d'une instance de VRP |
| delta_acid_per_day | %/jour | 0,2 | δ |
| late_acid_bonus | % | 0,3 | surcroît d'acidité des olives « late » |
| perox_per_day | meq/jour | 2,0 | hausse des peroxydes avec l'âge |
| poly_loss_per_day | mg/kg/jour | 20 | perte de polyphénols avec l'âge |
| late_poly_loss | mg/kg | 50 | perte de polyphénols des olives « late » |
| defect_grace_days | jours | 0,5 | attente sans défaut sensoriel (12 h) |
| defect_per_day | médiane/jour | 2 | croissance du défaut « chômé » au-delà de l'attente tolérée |
| alpha_margines_m3_t | m³/t | 1,0 | α (réel : 0,8–1,2) |
| olive_storage_tnd_t_halfday | TND/t | 5 | h : stockage des olives |
| age_penalty_tnd_t | TND/t | [0, 10, 25, 50] | pen_a par âge en demi-journées |
| max_age_halfdays | demi-journées | 4 | âge interdit (48 h) |
| p_lost_tnd_t | TND/t | 2 000 | pénalité des olives écartées (trop vieilles) |
| m4_extra_halfdays | demi-journées | 3 | demi-journées de trituration après la dernière récolte |
| blend_cost_tnd_t | TND/t | 50 | coût d'assemblage |
| p_dem_tnd_t | TND/t | 20 000 | P_dem : demande minimale non servie |
| storage_cost_tnd_t_month | TND/(t·mois) | 40 | stockage de l'huile en cuves |
| indexed_markets | – | {"NEG": 0,65} | marchés dont le prix = φ × moyenne des prix d'export du grade et du mois (M6) ; leur prix dans market_prices est ignoré |
| container_u_t | t | 20 | U : flexitank (réel : 20–24 t) |
| n_max_containers | – | 10 | N_max par port, marché et mois |
| loop_tol, loop_max_iter | –, – | 0,02 / 3 | arrêt de la boucle M5⇄M6 |

## Conventions des tables de sortie
- `sales_plan` contient trois types de lignes :
  - **ventes** : `grade_g` = grade ; `port_p` = port, ou `-` pour les marchés locaux ;
  - **expéditions** : `grade_g = "*"`, avec `containers` et `shipped = 1` ;
  - **stocks** : `market_k = "*"`, avec `stock_t`.
- `routes` : une ligne par arrêt. `seq = 0` est le départ de l'huilerie, la dernière ligne le retour. `truck_id = K1-T2` désigne la 2ᵉ tournée du camion K1. Un `node_id` de la forme `V003#2` est la 2ᵉ partie d'un verger scindé, dont la récolte dépassait la capacité C du camion.
- `oil_lots.lot_id = <huilerie>-<ligne>-<produit>-t<demi-journée>-a<âge en demi-journées>`.
