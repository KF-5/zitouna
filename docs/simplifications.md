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
