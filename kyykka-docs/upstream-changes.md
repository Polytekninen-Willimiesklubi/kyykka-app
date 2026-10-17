# Muutokset Bracketin koodiin

Pohja: evroon/bracket commit `d3885edc`. Tähän kirjataan merkittävät muutokset Bracketin alkuperäisiin tiedostoihin, jotta tiedetään, mikä on alkuperäistä ja mikä omaa. Kyykkä-moduulien uutta koodia ei kirjata tähän.

| Päivä | Tiedosto | Syy | Muutos |
|---|---|---|---|
| 2026-10-17 | `backend/bracket/routes/util.py` | Tietoturva: `match_dependency` ja `round_dependency` eivät rajanneet hakua turnaukseen. Upstreamin #1721 korjasi saman virheen vain `team_dependency`:stä. Ks. `upstream-analysis.md` kohta 8.1. | Pythonin `and` korvattu `&`:lla, ja turnausrajaus tehdään JOINilla `rounds → stage_items → stages`. |
| 2026-10-17 | `backend/bracket/sql/matches.py` (`sql_update_match`) | Puolustus syvyyssuunnassa: päivitys tehtiin pelkän ottelun id:n perusteella. | UPDATE-kysely rajattu turnauksen otteluihin (`tournament_id`-alikysely). |
| 2026-10-17 | `backend/tests/integration_tests/api/matches_test.py`, `rounds_test.py` | Regressiotestit edellisille. | Lisätty `test_cross_tournament_match_access_denied` ja `test_cross_tournament_round_access_denied`. |
| 2026-10-17 | `backend/bracket/config.py` | Tuotannon turvalliset oletukset (määrittely 11). | `allow_user_registration` ja `allow_demo_user_registration` oletuksena `False`. Uusi asetus `trusted_proxy_hops` asiakkaan IP:n lukemiseen välityspalvelimen takaa. |
| 2026-10-17 | `backend/ci.env` | Bracketin omat rekisteröitymistestit tarvitsevat rekisteröitymisen. | `ALLOW_USER_REGISTRATION` ja `ALLOW_DEMO_USER_REGISTRATION` päälle CI:ssä. |
| 2026-10-17 | `backend/bracket/schema.py` | Kyykkä-taulujen pitää olla samassa metadatassa, koska tyhjä tietokanta ja testit luodaan `metadata.create_all`-kutsulla. | Tiedoston loppuun import `bracket.kyykka.schema`. Unit-testi varmistaa, että import säilyy. |
| 2026-10-17 | `backend/bracket/routes/auth.py` (`/token`) | Rate limiting admin-kirjautumiseen (määrittely 1.1). | Epäonnistumiset lasketaan IP-osoitteen mukaan. Raja ylittyy → HTTP 429 ja `Retry-After`. |
| 2026-10-17 | `backend/bracket/app.py` | Yhteisen admin-tunnuksen salasanan vaihto Key Vaultin kautta. Virheiden otsakkeet katosivat. | Käynnistyksessä `ensure_admin_account()`. `HTTPException`-käsittelijä välittää nyt `exc.headers`-otsakkeet (esim. `Retry-After`, `WWW-Authenticate`). |
| 2026-10-17 | `frontend/src/pages/login.tsx`, `frontend/public/locales/en/common.json` | Yhteinen tunnus on käyttäjätunnus, ei sähköposti. Tilin luonti ja salasanan palautus eivät ole käytössä. | Kenttä "Username" ilman sähköpostivalidointia. Linkit "Create account" ja "Forgot password" poistettu. Reitit `/create-account`, `/demo` ja `/password-reset` ovat vielä olemassa, mutta backend estää rekisteröitymisen. |
