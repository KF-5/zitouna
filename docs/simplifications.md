# Simplifications et écarts à la spécification

Chaque entrée indique : quoi, pourquoi, impact.

| # | Quoi | Pourquoi | Impact |
|---|---|---|---|
| 1 | Python 3.12 au lieu de 3.11 | 3.12.4 était déjà installé sur les postes ; gurobipy 14 le prend en charge (décision de l'équipe, 07/12) | aucun sur les résultats ; toute l'équipe doit utiliser 3.12 |
| 2 | Colonne `tons_late` ajoutée à `arrivals` | M4 a besoin de la part d'olives récoltées en retard (`late`) pour le bonus d'acidité, et `arrivals` ne la portait pas | M4 calcule l'acidité de chaque lot au prorata de la part `late` |
| 3 | Table `loop_log` ajoutée | journal de la boucle M5⇄M6 (prix, volume, marge, variation par itération) pour la page Pipeline | aucun |
| 4 | Colonne `message` ajoutée à `runs` | conserver le message d'erreur ou d'IIS lisible | aucun |
| 5 | Une base SQLite par taille d'instance (`db/zitouna_<size>.sqlite`) | éviter de mélanger les résultats `small` et `medium` sous le même `scenario_id` | aucun |
| 6 | Flotte de camions identique dans chaque huilerie ouverte | `trucks.csv` décrit la flotte type ; M3 est résolu par couple (jour, huilerie) | les camions ne sont pas partagés entre huileries |
| 7 | Coût de transport de M1 multiplié par `m1_days_equiv` (= T) | d_i est en t/jour alors que f_jk couvre la campagne : il faut une unité commune | les deux termes de l'objectif sont en TND par campagne |
| 8 | M2 : h_vt est une **variable** bornée par Σ_e prod_e z_evt (M2.1b), avec (M2.1) Σ_t h_vt + g_v = Q_v en égalité | avec l'expression h = Σ prod·z de la spec, une équipe « récolterait » plus que le tonnage restant du verger | aucune sur-récolte ; les tonnages restent cohérents jusqu'à l'export |
| 9 | M2 : récolte autorisée seulement dans [a_v − 5, b_v + 5] (`m2_window_slack_days`) | divise le nombre de z_evt sur medium (30 jours) | aucun : hors de cet intervalle, la pénalité p_vt rend la récolte de toute façon non rentable |
| 10 | M2 : contrainte (M2.7) flux journalier d'une huilerie ≤ capacité de la flotte (Σ C × tournées par jour) | sinon M3 peut devenir infaisable | couplage supplémentaire M2–M3 (scénario S8) |
| 11 | M3 : chaque camion fait jusqu'à `trips_per_day` tournées enchaînées, (M3.9) st_{k,r+1} ≥ rt_{k,r} | 2 camions par huilerie ne suffisent pas en une seule tournée | véhicule = (camion, tournée) ; coût fixe compté une fois par camion |
| 12 | M3 : un verger dont h_it > C est scindé en ⌈h/C⌉ nœuds ; au-delà de `m3_max_nodes`, les nœuds voisins sont regroupés de façon gloutonne (la position retenue est celle du premier verger) | limiter la taille du VRP à 20–30 nœuds | jamais déclenché sur small ; distances approchées pour les nœuds regroupés |
| 13 | M4 : âge compté en demi-journées a' ∈ {0,1,2,3}, a' = 4 (48 h) interdit ; δ est par jour et l'âge du lot vaut a'/2 jours | une demi-journée vaut ½ jour, donc des classes en jours seraient trop grossières | la règle des 48 h est appliquée exactement |
| 14 | M4 : un modèle par huilerie | les huileries ne sont pas couplées dans M4 ; un modèle global dépasserait 2 000 variables sur small | solution identique à celle d'un modèle global |
| 15 | M4 : le reliquat d'âge maximal est écarté (lost_pt, pénalisé) au lieu de I = 0 strict | garantir la faisabilité quand les bassins saturent (S6) ; la quantité écartée devient un KPI | sans choc, lost = 0 |
| 16 | M4 : évaporation ev_t ∈ [0, evap_t] (variable) | avec une évaporation fixe, S_t deviendrait négatif quand l'huilerie ne produit pas | conforme à la physique : on ne peut pas évaporer plus que le stock |
| 17 | M4 : coût de lancement compté au changement de produit, (M4.9) st ≥ w_t − w_{t−1} | un coût par demi-journée ne représente pas de vraies campagnes de production | les lignes enchaînent des campagnes mono-produit |
| 18 | M4 : 3 demi-journées de trituration après la fin de la récolte | (M4.8) stock final nul alors que des olives arrivent à la dernière demi-journée | aucun |
| 19 | M6 : 7ᵉ marché NEG (négociant en vrac, prix × 0,7, demande ≈ huile attendue) | sur small, toute l'huile est produite en novembre et dépasse la capacité des cuves (60 %) : le modèle serait infaisable | débouché de dernier recours ; il apparaît quand les cuves ou les prix export sont contraints (S5) |
| 20 | M6 : demande mensuelle par marché = 0,8 × huile × part du grade × part du marché (au lieu de /12) | avec /12, la demande d'un marché-mois (< 1 t) ne rentabilisait pas un conteneur de 20 t : 8 % d'export seulement | 95 % d'export sur small, proche du ratio tunisien (413/500 kt) |
| 21 | M6 : flux par port f_gpkt (Σ_p f = v pour l'export) | les coûts de conteneur et d'expédition dépendent du port | +720 variables sur small (1 464 au total) |
| 22 | Marge totale = marge commerciale M6 − coûts réels des modules amont : coûts fixes M1, équipes M2, collecte M3, trituration M4 (lancements + production + stockage des olives), assemblage M5 | les pénalités (maturité, âge, olives écartées, demande non servie) sont des coûts virtuels de pilotage, pas des décaissements ; le coût de transport de M1 n'est qu'une estimation stratégique, remplacée par le coût réel de M3 | marge comparable d'un scénario à l'autre |
| 23 | Boucle M5⇄M6 : un grade sans vente garde son prix précédent | Σ p·v / Σ v n'est pas défini quand Σ v = 0 | c'est le cas de LAMPANTE en S0 |
| 24 | `kaleido>=1` au lieu de 0.2.1 | Plotly 6 refuse kaleido 0.2.x ; kaleido 1.x utilise le Chrome ou l'Edge installé | export PNG ≈ 3 s par figure ; un navigateur Chromium doit être installé |
| 25 | Carte Folium sur tuiles OpenStreetMap ; tournées tracées en segments droits entre arrêts | les tuiles CartoDB exigent désormais une clé API ; le tracé exact sur le graphe routier n'apporte rien à la lecture | les distances et coûts restent ceux de Dijkstra |
| 26 | Les paramètres modifiés dans une page module sont écrits dans `in_params` du scénario (persistants jusqu'au prochain rechargement des données) | les modules aval doivent voir le même paramètre ; règle « interconnexion par les données » | recharger les données du scénario rétablit les valeurs de `data/` |
| 27 | Références dynamiques dans les scénarios : `@peak:n`, `@peak_start:n`, `@peak_end:n` (jours de pic de maturité) et `@largest` (plus grande huilerie ouverte par M1) ; opérations `append` et `drop` | « pluie au pic » et « panne de la plus grande huilerie » dépendent des données et de M1 : on ne peut pas les écrire en dur | S2 et S3 restent valables pour small et medium |
