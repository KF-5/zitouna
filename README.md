# ZITOUNA — aide à la décision pour la chaîne oléicole tunisienne

Projet de recherche opérationnelle GL3 (INSAT). Six modèles Gurobi enchaînés couvrent la chaîne, du verger jusqu'au conteneur d'export. Une interface Streamlit permet de lancer les modèles, de comparer des scénarios et d'exporter les résultats.

| Module | Problème | Classe | Décide |
|---|---|---|---|
| M1 | Localisation des huileries (CFLP multi-niveaux) | PLNE | huileries ouvertes, niveau de capacité, affectation des zones |
| M2 | Planification de la récolte et des équipes | PLNE | quelle équipe récolte quel verger et quel jour |
| M3 | Collecte des olives (CVRPTW, MTZ, plusieurs tournées par camion) | PLNE | tournées des camions, arrivées aux huileries |
| M4 | Trituration (lot-sizing, âge des olives, bassins de margines) | PLM | production par ligne et par demi-journée, lots d'huile et leur qualité |
| M5 | Assemblage et classement (mélange) | PL | affectation des lots aux grades COI, valeurs duales de la qualité |
| M6 | Stockage et export (conteneurs entiers, ports) | PLM | ventes par marché et par mois, expéditions, stocks |

Les modules ne communiquent **que par la base SQLite** : chacun lit les tables d'entrée et les sorties des modules en amont, puis écrit ses propres tables. M5 et M6 forment une boucle sur les prix réalisés (au plus 3 itérations, tolérance de 2 %).

## Installation (Windows, Python 3.12)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

Sous Linux ou macOS, utilisez `python3.12 -m venv .venv` puis `.venv/bin/python -m pip install -r requirements.txt`.

L'export PNG des figures (`kaleido` ≥ 1) utilise **Google Chrome ou Chromium** installé sur la machine. Sans navigateur, l'interface et les calculs fonctionnent, mais l'export PNG échoue. `python -m core.report --no-png` produit alors le reste du rapport.

### Licence Gurobi

- **Licence pip restreinte**, installée d'office avec `gurobipy` : limitée à 2 000 variables et 2 000 contraintes par modèle. Elle suffit pour l'instance `small` et pour tous les tests, ce que vérifie `tests/test_license_size.py`.
- **Licence académique**, gratuite et nécessaire pour `medium` :
  1. créez un compte sur gurobi.com avec l'adresse universitaire ;
  2. demandez une « Named-User Academic License » ;
  3. **depuis le réseau de l'INSAT** (la validation vérifie le domaine académique), lancez `grbgetkey <clé>` (outil fourni avec l'installation complète de Gurobi). Le fichier `gurobi.lic` est écrit dans le dossier personnel, et gurobipy le trouve tout seul.

  Si un modèle `medium` dépasse la licence restreinte, le module s'arrête avec un message qui propose `--size small`.

## Commandes

Toutes les commandes se lancent depuis la racine du projet avec le Python du venv (`.venv\Scripts\python`, abrégé `python` ci-dessous).

| Action | Commande |
|---|---|
| Générer une instance (graine fixe) | `python -m generator.make_instance --size small --seed 42` |
| Un module seul (lit et écrit dans la base) | `python -m modules.m1_location --scenario S0 --size small` (de même `m2_harvest`, `m3_routing`, `m4_milling`, `m5_blending`, `m6_export`) |
| Toute la chaîne M1 → M6 pour un scénario | `python -m core.orchestrator --scenario S0 --size small` |
| Les 9 scénarios | `python -m core.orchestrator --all-scenarios --size small` |
| Tableau comparatif, propagation, radar | `python -m core.compare --size small` → `exports/scenarios/` |
| Figures d'un scénario (PNG et cartes HTML) | `python -m core.capture --scenario S0` → `exports/figures/S0/` |
| Rapport complet | `python -m core.report --size small [--run]` → `exports/report/` |
| Interface | `python -m streamlit run app.py` |
| Tests | `python -m pytest -q` |

Options communes aux modules et à l'orchestrateur :
- `--time-limit` (30 s par défaut) ;
- `--mip-gap` ;
- `--threads` ;
- `--seed` (42 par défaut).

Un module lancé seul prépare le scénario s'il n'a pas encore été chargé (ou avec `--prepare`). Les modules en aval exigent que ceux en amont aient tourné sur le même scénario.

`core.report` lit uniquement la base ; `--run` relance d'abord les 9 scénarios. Il écrit :
- les figures du scénario de référence ;
- `propagation.png` et `radar.png` ;
- `resultats.xlsx` (KPI, écarts par rapport à S0, tables de sortie de S0) ;
- `resultats.json` (statuts, gaps et KPI de chaque scénario) ;
- `formulations.tex` (document LaTeX autonome avec les formulations M1 à M6).

### Scénarios (`scenarios/*.json`)

Un scénario est une liste de deltas (`mul`, `add`, `set`, `append`, `drop`) appliqués aux données d'entrée. Ce n'est jamais une copie des données.

| | Scénario | Choc |
|---|---|---|
| S0 | Référence | — |
| S1 | Sécheresse | production des vergers et pic des zones × 0,65 |
| S2 | Pluie au pic de récolte | pluie sur les 3 jours de pic de maturité |
| S3 | Panne de la plus grande huilerie | 5 jours d'arrêt au pic |
| S4 | Gasoil +30 % | coûts kilométriques × 1,3 |
| S5 | Chute des prix à l'export | prix × 0,75 sur l'Italie, l'Espagne, les États-Unis, le Canada et la Chine (le négociant, indexé sur l'export, suit) |
| S6 | Norme stricte sur les margines | capacité des bassins × 0,6 |
| S7 | Boom de la demande bio | demande en EVOO bio × 1,5 |
| S8 | Budget réalloué | 2 équipes de moins, 2 camions de plus |

Dans l'interface, la page **Scénarios** permet de construire un scénario avec des curseurs. La page **Comparateur** met plusieurs scénarios côte à côte.

## Arborescence

```
app.py                  page d'accueil Streamlit (KPI globaux, schéma du pipeline)
pages/                  une page par module, plus Pipeline, Scénarios, Comparateur
core/
  db.py                 schéma SQLite et lecture/écriture idempotente par scenario_id
  io.py                 chargement et validation des données (CSV, XLSX, JSON)
  scenario.py           deltas de scénario, tables in_*, paramètres
  solver.py             résolution Gurobi : statuts, gap, IIS
  geo.py                graphe routier, Dijkstra (networkx), plus court chemin en PL
  orchestrator.py       pipeline M1→M4, boucle M5⇄M6, KPI globaux
  kpi.py                KPI globaux calculés à partir des KPI des modules
  figures.py            figures Plotly et cartes Folium (communes à l'interface et aux exports)
  ui.py                 composants Streamlit communs
  capture.py, compare.py, report.py   exports
modules/                base.py (classe OptimModule) et m1_… à m6_… (un modèle par fichier)
generator/              générateur d'instances à graine
data/                   params.json, grades.json, small/, medium/, data_dictionary.md
scenarios/              S0.json à S8.json
tests/                  pytest : invariants métier par module, licence, pipeline, scénarios, UI, rapport
docs/                   spécification, simplifications.md (écarts à la spécification)
db/                     bases SQLite, une par taille (créées à l'exécution, non versionnées)
exports/                figures, comparaisons et rapport (générés)
```

## Données réelles et données synthétiques

`data/data_dictionary.md` indique la nature de chaque colonne : **R** pour réelle, **S** pour synthétique.

- **Réel, en valeurs approchées :**
  - les délégations oléicoles (Sfax, Sousse, Monastir, Mahdia, Kairouan) et leurs coordonnées ;
  - les ports (Sfax, Sousse, Radès) ;
  - les seuils du Conseil oléicole international (acidité, peroxydes, défauts sensoriels) ;
  - les ordres de grandeur : rendement en huile de 18 à 22 %, 0,8 à 1,2 m³ de margines par tonne d'olives, campagne 2025-2026 d'environ 500 kt d'huile dont 413 kt exportées.
- **Synthétique :** tout le reste (vergers, coûts, capacités, prix, demandes, météo). Ces valeurs sont générées avec une graine et calibrées pour que S0 soit faisable. Elles représentent un groupement oléicole, à une échelle bien plus petite que celle du pays.

Tous les chiffres affichés viennent d'une résolution réelle, enregistrée dans les tables `runs` et `kpis`. Quand un module n'a pas tourné, l'interface affiche « non calculé ».

## Limites et simplifications

La liste complète (quoi, pourquoi, impact) se trouve dans [docs/simplifications.md](docs/simplifications.md). Les principales :

- **Enchaînement séquentiel des modèles** et non un modèle intégré : chaque module optimise son propre objectif à partir des décisions des modules en amont. Seule la boucle M5⇄M6 remonte de l'information vers l'amont, par les prix. La chaîne n'est donc pas un optimum global.
- **Réductions de taille.** M2 n'autorise la récolte que dans la fenêtre de maturité ± 5 jours. M3 résout un modèle par couple (jour, huilerie) et scinde ou regroupe les vergers. M4 résout un modèle par huilerie, avec l'âge des olives compté en demi-journées.
- **Qualité.** L'acidité reste sous 0,8 % tant que les olives sont triturées en moins de 48 h, si bien que (M5.2) n'est pas active sur `small`. La qualité se transmet par le **défaut sensoriel des olives chômées** (M5.7) : une olive qui attend plus de 12 h ne peut plus aller en vierge extra. Les écarts mesurés sont les suivants :

  | | S0 | S1 | S2 | S3 |
  |---|---|---|---|---|
  | Part d'EVOO | 92,0 % | 70,8 % | 84,9 % | 86,2 % |

  L'aire de stockage des olives (M2.4, β = 0,5) crée l'arbitrage entre maturité et fraîcheur.
- **Coûts.** La marge totale compte les coûts réels (fixes, équipes, collecte, trituration, assemblage, logistique d'export). Les pénalités de pilotage n'y entrent pas.
- **Instance `medium`.** Elle demande la licence académique. Essai avec la licence restreinte (S0) : M1 est résolu (120 variables, 0,14 s), puis M2 s'arrête proprement avec le message de dépassement (8 780 variables et 2 185 contraintes, contre une limite de 2 000). M3 à M6 n'ont donc pas tourné. Les temps de résolution sur `medium` restent à mesurer avec la licence académique, et `docs/simplifications.md` est à compléter si un modèle dépasse 60 s.
- **Reproductibilité.** Les résultats sont identiques avec la même graine et les mêmes paramètres Gurobi. Changer `Threads` peut faire tomber sur un autre optimum de même valeur.

## Licence

Code sous licence MIT (voir [LICENSE](LICENSE)). Gurobi est un logiciel commercial soumis à sa propre licence.
