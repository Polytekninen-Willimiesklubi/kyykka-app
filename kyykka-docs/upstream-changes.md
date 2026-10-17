# Muutokset Bracketin koodiin

Pohja: evroon/bracket commit `d3885edc`. Tähän kirjataan merkittävät muutokset Bracketin alkuperäisiin tiedostoihin, jotta tiedetään, mikä on alkuperäistä ja mikä omaa. Kyykkä-moduulien uutta koodia ei kirjata tähän.

| Päivä | Tiedosto | Syy | Muutos |
|---|---|---|---|
| 2026-10-17 | `backend/bracket/routes/util.py` | Tietoturva: `match_dependency` ja `round_dependency` eivät rajanneet hakua turnaukseen. Upstreamin #1721 korjasi saman virheen vain `team_dependency`:stä. Ks. `upstream-analysis.md` kohta 8.1. | Pythonin `and` korvattu `&`:lla, ja turnausrajaus tehdään JOINilla `rounds → stage_items → stages`. |
| 2026-10-17 | `backend/bracket/sql/matches.py` (`sql_update_match`) | Puolustus syvyyssuunnassa: päivitys tehtiin pelkän ottelun id:n perusteella. | UPDATE-kysely rajattu turnauksen otteluihin (`tournament_id`-alikysely). |
| 2026-10-17 | `backend/tests/integration_tests/api/matches_test.py`, `rounds_test.py` | Regressiotestit edellisille. | Lisätty `test_cross_tournament_match_access_denied` ja `test_cross_tournament_round_access_denied`. |
