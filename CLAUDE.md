# CLAUDE.md: Kyykkä Tournament Management System

Tämä tiedosto kertoo agentille, miten tässä repositoriossa työskennellään. Lue se ja `kyykka-docs/`-kansion dokumentit ennen kuin muutat mitään.

## Projekti lyhyesti

Kyykkä-turnausten hallintajärjestelmä osoitteessa kyykka.app. Pohjana on evroon/bracket (fork), jota laajennetaan Kyykkä-työnkuluilla: tuloksen kaksivaiheinen vahvistus, kiistat, pisteytys ja sijoitus, joukkuekohtainen PIN-pääsy, aikataulutus ja CSV-tuonti. Tuotanto pyörii kontteina Azuressa ja tietokantana on hallittu PostgreSQL.

## Totuuden lähteet

1. `kyykka-docs/kyykka-technical-spec.md`: määrittely ja säännöt. Tämä on ensisijainen lähde.
2. `kyykka-docs/blueprint.txt`: alkuperäinen Pre-Development Blueprint.
3. `kyykka-docs/upstream-analysis.md`: Bracketin todellinen skeema, API ja rajoitteet (syntyy ensimmäisessä tehtävässä).

Jos lähteet ovat ristiriidassa, kysy minulta. Älä ratkaise ristiriitaa itse.

## Tärkeimmät säännöt

- **Pelaajan helppokäyttöisyys ensin** (määrittelyn kohta 0). Pelaaja: `kyykka.app` → sarja → PIN → omat pelit ja tulosten kirjaus. Pelaajilla ei ole käyttäjätilejä. Admin: `kyykka.app/admin` ja järjestäjien yhteinen tunnus. Kun vaihtoehdoista pitää valita, valitse pelaajalle yksinkertaisin, kunhan tietoturva ja säännöt eivät kärsi.
- **Pelaajan puoli toimii kokonaan puhelimella, ulkona** (määrittelyn kohta 0). Suunnittele ja testaa pelaajan näkymät ensin puhelimen kokoisella näytöllä (esim. 390×844), isot kosketusalueet ja numerot, näppäimistö, jossa on numerot ja miinusmerkki (negatiiviset pisteet; ei erillistä miinuspainiketta, päätetty 2026-10-18, tarkistetaan oikeilla puhelimilla), heikon yhteyden kesto ja uudelleenlähetys ilman kaksoistuloksia. Admin-puoli saa olla tietokonekäyttöön.
- **Älä arvaa avoimia kohtia.** Määrittelyssä `[AVOIN]`-merkityt asiat ovat päättämättä. Kun työ koskee sellaista, pysähdy ja kysy. Älä keksi kyykän sääntöjä.
- **Älä rakenna toista turnausmoottoria.** Käytä Bracketin Tournament-, Team-, Stage-, Group- ja Match-käsitteitä. Kyykkä-lisäykset tehdään omiin tauluihin ja moduuleihin, jotka viittaavat Bracketin tauluihin.
- **Tämä on hard fork.** Pohjana on yksi kiinnitetty Bracketin versio, eikä upstream-päivityksiä oteta jatkossa. Bracketin koodia saa muokata, kun se on perusteltua. Kirjaa merkittävät muutokset upstream-koodiin tiedostoon `kyykka-docs/upstream-changes.md` (tiedosto, syy, muutos), jotta tiedetään mikä on alkuperäistä ja mikä omaa.
- **Pidä Kyykkä-koodi erillään.** Uusi koodi omaan kansioonsa/moduuliinsa, ei sekoitettuna upstream-tiedostoihin, ellei se ole välttämätöntä.
- **Rakenteet ovat dataa, eivät koodia.** Pro/Normal/Business ovat konfiguraatioesiasetuksia. Älä kovakoodaa sarjatyyppejä, lohkomääriä tai joukkuemääriä.

## Toimintaperiaatteet

### Oikeudet ja tietoturva
- Kaikki mutaatiot tarkistetaan **palvelimella**. Käyttöliittymän piilotus ei ole oikeudenhallintaa.
- Oikeudet ovat turnauskohtaisia. Joukkue näkee ja muuttaa vain oman turnauksensa ja oman joukkueensa asioita.
- PIN-koodit tallennetaan selkotekstinä, ja admin näkee ne admin-sivuilla (päätetty 2026-10-18: tiedot eivät ole arkaluonteisia, ja unohtuneen koodin voi kysyä adminilta). PIN-koodeja ei koskaan näytetä julkisilla sivuilla eikä toiselle joukkueelle. PIN-kirjautumiselle on rate limiting IP-osoitteen mukaan.
- Ei salaisuuksia versionhallintaan (avaimet, salasanat, yhteysmerkkijonot). Käytä ympäristömuuttujia ja `.env.example`-tiedostoa.
- Syötteet validoidaan (tulokset, CSV-tuonti). Henkilötietoja tallennetaan vain tarvittava.

### Tulokset ja tilakone
- Noudata määrittelyn tilakonetta (kohta 5). Kotijoukkue lähettää, vierasjoukkue vahvistaa tai kiistää, admin ratkaisee.
- Tulosoperaatiot ovat **transaktioita** ja **idempotentteja** (duplikaattilähetys ei saa luoda toista tulosta). Käytä versiokenttää tai vastaavaa samanaikaisuuden hallintaan.
- Kiistan alla oleva ottelu on lukittu joukkueilta. Lopullisen tuloksen muuttaminen vaatii admin-oikeuden ja kirjautuu lokiin.
- Pelitulos, voittaja, sarjapisteet ja OKA **lasketaan palvelimella** tallennetuista erätuloksista. Niitä ei tallenneta itsenäisinä totuuksina.

### Audit-loki
- Audit-loki on **append-only**. Ei UPDATE- eikä DELETE-oikeutta sovelluskäyttäjälle.
- Kirjaa ottelun luonti, tuloksen lähetys, vahvistus, kiista, admin-muutokset ja ratkaisut: kuka, milloin, mitä (ennen ja jälkeen). "Kuka" on joko joukkue (PIN-sessio) tai "admin" (yhteinen tunnus). Yksittäisiä henkilöitä ei tunnisteta.

### Ajat
- Tallenna ajat UTC:nä, näytä Europe/Helsinki -ajassa.

### Sijoitus ja tasatilanteet
- Sijoituslogiikka noudattaa määrittelyn kohtaa 6. Järjestelmä **ei koskaan arvo itse**. Ratkaisematon tasatilanne siirtää lohkon tilaan `needs_admin_decision`, ja pudotuspelien muodostus estetään.
- Jokaiselle sääntöhaaralle tehdään oma testi.

## Työskentelytapa

- **Etene pienissä paloissa** kehitysjärjestyksen mukaan (`kyykka-docs/blueprint.txt` kohta 22). Ennen sen vaihetta 10 tehdään upstream-analyysin perusteella lisätyt vaiheet (päätetty 2026-10-17):
  1. ~~Tietoturvakorjaus: `match_dependency` ja `round_dependency` rajaamaan turnaukseen, regressiotestit (`upstream-analysis.md` kohta 8.1).~~ Tehty 2026-10-17.
  2. ~~Tuotannon perusasetukset: avoin rekisteröityminen ja demotilit pois, rate limiting kirjautumiseen.~~ Tehty 2026-10-17.
  3. ~~Vaiheen deaktivoinnin tulosnollaus estetään tai suojataan.~~ Tehty 2026-10-17 (vahvistus vaaditaan; audit-merkintä lisätään, kun audit-loki tehdään).
- Älä hyppää vaiheiden yli.
- **Suunnittele ennen toteutusta** isommissa muutoksissa. Esitä suunnitelma ja odota hyväksyntääni ennen kuin kirjoitat paljon koodia.
- **Testit mukana.** Jokainen ominaisuus tulee testien kanssa. Aja olemassa olevat testit ennen ja jälkeen muutoksen. Älä poista tai heikennä testejä saadaksesi vihreää.
- **Yksi haara per ominaisuus** (`feature/...`), selkeät commitit. Älä pushaa suoraan `main`-haaraan.
- **Älä tee tuhoavia toimia** (tietokannan nollaus, `git reset --hard`, force push, tiedostojen poisto) kysymättä ensin.
- Kun jokin ei toimi tai olettamus osoittautuu vääräksi, kerro se suoraan ja ehdota vaihtoehtoa. Älä kiertele ongelmaa hiljaa.
- Pidä yhteenvedot lyhyinä: mitä tehtiin, mitä testattiin, mitä jäi avoimeksi.

## Komennot

Täytetään upstream-analyysin jälkeen. Kirjaa tähän, kun ne on varmistettu ajamalla:

- Käynnistys paikallisesti (Docker, varmistettu 2026-10-17). `docker-compose.yml` käyttää valmista upstream-imagea, joten image buildataan itse:
  ```bash
  docker build -t kyykka-app:dev .
  docker network create kyykka-dev
  docker run -d --name kyykka-dev-pg --network kyykka-dev -e POSTGRES_USER=bracket_dev -e POSTGRES_PASSWORD=bracket_dev -e POSTGRES_DB=bracket_dev postgres:18
  docker run -d --name kyykka-dev-app --network kyykka-dev -p 8400:8400 -e ENVIRONMENT=DEVELOPMENT -e SERVE_FRONTEND=true -e API_PREFIX=/api -e CORS_ORIGINS=http://localhost:8400 -e PG_DSN=postgresql://bracket_dev:bracket_dev@kyykka-dev-pg:5432/bracket_dev kyykka-app:dev
  ```
  Sovellus: http://localhost:8400. Kehityksen admin-tunnus on `DevelopmentConfig`:ssa (`backend/bracket/config.py`).
- Koneen uudelleenkäynnistyksen jälkeen: käynnistä Docker Desktop, sitten `docker start bracket-ci-pg kyykka-dev-pg kyykka-dev-app`.
- Testitietokanta: `docker run -d --name bracket-ci-pg -e POSTGRES_USER=bracket_ci -e POSTGRES_PASSWORD=bracket_ci -e POSTGRES_DB=bracket_ci -p 5532:5432 postgres:18`
- Backend-yksikkötestit (ei vaadi tietokantaa): `cd backend && ENVIRONMENT=CI uv run pytest tests/unit_tests`
- Backend-kaikki testit (varmistettu, 206 läpi 2026-10-18): `cd backend && ENVIRONMENT=CI uv run pytest .`. Vaatii testitietokannan yllä.
- Järjestysriippuvuudet: PostgreSQL ei takaa rivien järjestystä ilman `ORDER BY`:ta (myös `array_agg`:n sisällä). Tällainen virhe on kahdesti näkynyt vain CI:ssä. Kun muutat kyselyjä tai testejä, aja sarja myös pakotetulla kyselysuunnitelmalla: `docker exec bracket-ci-pg psql -U bracket_ci -d postgres -c "ALTER DATABASE bracket_ci SET enable_nestloop = off" -c "ALTER DATABASE bracket_ci SET enable_mergejoin = off"`, aja testit ja palauta lopuksi: `... -c "ALTER DATABASE bracket_ci RESET ALL"`.
- Backend-lint (samat kuin CI:n `backend.yml`): `cd backend && uv run ruff format --check . && uv run ruff check . && uv run mypy . && uv run pyrefly check && uv run pylint bracket tests cli.py && ! uv run vulture | grep "unused function\|unused class\|unused method"`. Pyrefly on tiukempi kuin mypy esim. listojen literaalityypeissä, ja se on kerran kaatanut CI:n, vaikka mypy meni läpi.
- Frontend (tsc + oxfmt, ei yksikkötestejä): `cd frontend && pnpm i && pnpm test`
- Käyttöliittymän kieli: suomi on oletus. Jokainen uusi teksti käännösavaimen taakse, ja avain lisätään sekä `frontend/public/locales/fi/common.json`- että `en/common.json`-tiedostoon. Älä kokoa lauseita paloista (suomen taivutus ei toimi), vaan käytä kokonaisia lauseita tai i18next-interpolointia.
- API-skeema: kun backendin pyyntö- tai vastausmalleja muutetaan, aja `cd backend && ENVIRONMENT=CI uv run ./cli.py generate-openapi` (unit-testi `openapi_test` vaatii sen). Frontendin generointi `pnpm openapi-ts` muuttaa nykyisellä generaattoriversiolla 16 tiedostoa, joten päivitä `frontend/src/openapi/types.gen.ts` käsin vain muuttuneilta osin, kunnes generaattori päivitetään erikseen.
- Tietokantamigraatiot: Alembic (`backend/alembic`). Ajetaan automaattisesti sovelluksen käynnistyksessä (`auto_run_migrations=True`). **Huom:** tyhjä tietokanta luodaan `metadata.create_all`-kutsulla ja leimataan headiin, eikä Bracketin migraatioketju toimi tyhjästä kannasta. Siksi:
  - Kyykkä-taulut määritellään tiedostossa `bracket/kyykka/schema.py` Bracketin `metadata`-olioon (import on `bracket/schema.py`:n lopussa), **ja** jokaiselle muutokselle tehdään migraatio hakemistoon `backend/alembic/versions/`.
  - Migraation testaus: luo testikanta `docker exec bracket-ci-pg psql -U bracket_ci -c "CREATE DATABASE kyykka_migtest"`, aja sille `metadata.create_all`, pudota uusi taulu, `alembic stamp <edellinen revisio>`, sitten `alembic upgrade head` ja `alembic check` (vaatii `PG_DSN=postgresql://bracket_ci:bracket_ci@localhost:5532/kyykka_migtest`). `alembic check` ei saa löytää eroja. Lopuksi poista testikanta.
- Azure (Norway East, resurssiryhmä `rg-kyykka`): infra on tiedostoissa `infra/main.bicep` ja `infra/app.bicep`, ja se ajetaan komennolla `ALERT_EMAIL=... infra/deploy.sh`. Hälytysosoitetta ei tallenneta repoon. Skripti säilyttää salaisuudet, imaget ja domainit. Ennen ajoa: `az bicep build --file infra/main.bicep`, ja skripteille shellcheck (`docker run --rm -v "$PWD/infra:/mnt" koalaman/shellcheck:stable deploy.sh dbinit.sh`). Jokainen Azure-ajo, joka luo tai muuttaa resursseja, kysytään ensin. Käyttöönotto ja ylläpito: `kyykka-docs/azure-deployment.md` kohta 7.
- Deploy: merge `main`-haaraan vie stagingiin (`.github/workflows/deploy-staging.yml`). Tuotantoon viedään käsin työnkululla "deploy production", joka siirtää stagingin imagen.
- Frontend käyttää suhteellista API-osoitetta `/api` (Dockerfile), joten image toimii missä tahansa osoitteessa, kun backend ajetaan `API_PREFIX=/api`:lla.

## Tuotannon ympäristömuuttujat (Kyykkä-lisäykset)

- `ADMIN_EMAIL`: yhteinen admin-käyttäjätunnus (esim. `powilainen`). Kenttä ei vaadi sähköpostimuotoa.
- `ADMIN_PASSWORD`: yhteinen salasana Key Vaultista, ei koskaan repoon. Synkronoidaan jokaisessa käynnistyksessä.
- `TRUSTED_PROXY_HOPS=1` Azure Container Appsissa. Ilman sitä kaikki käyttäjät näyttävät tulevan välityspalvelimen IP:stä, ja rate limiting estäisi kaikki kerralla.
- `ALLOW_USER_REGISTRATION` ja `ALLOW_DEMO_USER_REGISTRATION` ovat oletuksena `false`. Älä aseta niitä tuotannossa.
- `TEST_ENVIRONMENT=true` vain stagingissa: hakukoneet eivät indeksoi sivua, ja sivuilla näkyy "Testiympäristö"-palkki. Ei koskaan tuotannossa.

## Lisenssi (AGPL-3.0)

Bracket (https://github.com/evroon/bracket) on AGPL-3.0-lisensoitu, joten koko tämä sovellus on AGPL-3.0, myös itse kirjoitettu koodi. Upstream-päivityksiä ei tarvitse seurata, mutta seuraavat ovat pakollisia:

- **Älä poista tai muuta `LICENSE`-tiedostoa** äläkä vaihda lisenssiä. Uusiin tiedostoihin ei saa lisätä AGPL:n kanssa ristiriitaisia lisenssiehtoja.
- **Älä poista alkuperäisiä tekijänoikeusmerkintöjä** Bracketin tiedostoista, README:stä tai käyttöliittymästä.
- **README:ssä on alkuperämerkintä:** pohjautuu evroon/bracket-projektiin (AGPL-3.0), käytetty pohjaversio (tag/commit) ja maininta, että Polytekninen Willimiesklubi on muokannut koodia vuodesta 2026 alkaen.
- **Sovelluksessa on näkyvä linkki lähdekoodiin** (https://github.com/Polytekninen-Willimiesklubi/kyykka-app), esim. alatunnisteessa. Älä poista sitä.
- **Tuotannossa ajetaan vain sitä koodia, joka on julkisessa repossa.** Ei muutoksia pelkästään palvelimelle.
- Uudet riippuvuudet: tarkista, että lisenssi on yhteensopiva AGPL-3.0:n kanssa (esim. MIT, BSD, Apache-2.0, LGPL, GPL-3.0). Kysy, jos olet epävarma.

Tämä ei ole oikeudellista neuvontaa.

## Ensimmäinen tehtävä (ei koodausta)

**Tila 2026-10-17: kaikki kohdat tehty.** Ajamalla varmistetut tulokset ovat `upstream-analysis.md`:n kohdassa 11. Seuraavaksi kehitysjärjestyksen esivaihe 1 (tietoturvakorjaus).

1. ~~Valitse pohjaversio.~~ Tehty: pohjana on evroon/bracket master, commit `d3885edc` (16.10.2026). Tämä on uudempi kuin v3.0.0-rc1, ja mukana ovat tietoturvakorjaukset #1721 ja #1660.
2. Aja muokkaamaton Bracket paikallisesti Dockerilla ja aja sen olemassa olevat testit.
3. Luo esimerkkiturnaus ja tarkista lohkot, round robin, pudotuspelit ja sarjataulukko.
4. Kirjoita `kyykka-docs/upstream-analysis.md`, jossa verrataan Bracketia määrittelyyn:
   - tietomalli: Tournament, Team, Stage, Group, Match
   - tulosmalli: yksi luku per joukkue vai useampi? Meillä on neljä lukua per ottelu (kaksi erää per joukkue)
   - aikataulutus ja kentät: tukeeko kentän asetusta, ottelun kestoa, taukoja ja "TBA"-tilaa
   - käyttäjä- ja oikeusmalli: voiko joukkuekohtaisen PIN-pääsyn lisätä, ja miten admin-tunnistautuminen toimii
   - API ja päivitysmekanismit (realtime)
   - mikä on käytettävissä sellaisenaan, mikä vaatii laajennuksen ja mitkä määrittelyn oletukset eivät pidä
5. Pysähdy ja esitä analyysi minulle. Älä aloita toteutusta ennen hyväksyntääni.
