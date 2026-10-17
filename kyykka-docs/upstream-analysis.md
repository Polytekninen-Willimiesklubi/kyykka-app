# Upstream-analyysi: evroon/bracket vs. Kyykkä-määrittely

Pohja: evroon/bracket master, commit `d3885edc` (16.10.2026)
Päivitetty: 2026-10-17
Menetelmä: lähdekoodin luku, jonka jälkeen keskeiset havainnot varmistettiin ajamalla (kohta 11). Tekstissä jäljellä olevat **[VARMISTA]**-merkinnät on käsitelty kohdassa 11.

Vertailukohta: [kyykka-technical-spec.md](kyykka-technical-spec.md).

---

## 0. Yhteenveto

Bracketin rakenteesta voi käyttää suurimman osan sellaisenaan: turnaukset, joukkueet, kentät, vaiheet (stage), lohkot ja puut (stage item), round robin, pudotuspelipuu, aikataulu kentittäin, julkinen dashboard ja admin-käyttöliittymä. Pisteytys, sijoitus ja oikeusmalli eivät kuitenkaan sovi kyykkään, ja ne pitää korvata.

| Alue | Tilanne | Tarvittava työ |
|---|---|---|
| Turnaus, joukkue, kenttä, vaihe, lohko | ✅ Käytettävissä | Kyykkä-lisätiedot omiin tauluihin |
| Round robin -lohkot | ✅ Käytettävissä | n(n-1)/2 ottelua, epätasaiset lohkot toimivat |
| Pudotuspelipuu | 🟡 Osittain | Vain 2/4/8/16/32 joukkuetta, ei byejä |
| Tulosmalli | ❌ Ei sovi | 2 lukua per ottelu, **suurempi voittaa**, ei pelattu/pelaamaton-tilaa |
| Sijoitus ja tasatilanteet | ❌ Ei sovi | Lajittelu pelkkien pisteiden mukaan, ei tiebreak-sääntöjä |
| Lohkoista pudotuspeleihin | 🟡 Mekanismi on, logiikka ei sovi | Käyttää Bracketin sijoitusta, ei estä tasatilanteessa |
| Aikataulu ja kentät | 🟡 Osittain | Ketjutus kentittäin toimii, taukoja ei ole |
| Admin-tunnistautuminen | 🟡 Osittain | Sähköposti ja salasana, ei 2FA:ta, ei SSO:ta, ei rate limitingiä |
| Joukkueen PIN-pääsy | ❌ Puuttuu | Uusi sessiotyyppi |
| Tulosten vahvistus, kiistat, audit | ❌ Puuttuu | Kokonaan uusi |
| Reaaliaikaisuus | 🟡 Pollaus 5 s välein | Riittää alkuun **[VARMISTA kuorma]** |
| Suomen kieli | ❌ Puuttuu | i18next on valmiina, `fi`-käännös lisättävä |
| **Tietoturva** | ⚠️ **Avoin haavoittuvuus** | Ks. kohta 8.1, korjattava ensimmäisenä |

---

## 1. Tietomalli

Lähde: [backend/bracket/schema.py](../backend/bracket/schema.py)

```text
clubs ─┬─ users_x_clubs (OWNER | COLLABORATOR) ── users
       └─ tournaments ─┬─ teams ── players_x_teams ── players
                       ├─ courts
                       ├─ rankings (win/draw/loss-pisteet)
                       └─ stages ── stage_items (ROUND_ROBIN | SINGLE_ELIMINATION | SWISS)
                                     ├─ stage_item_inputs (paikka: joukkue TAI "lohkon X sija N")
                                     └─ rounds ── matches
```

Kyykkä-käsitteiden vastaavuudet:

| Kyykkä | Bracket | Huomio |
|---|---|---|
| Turnaus (esim. Normal-sarja) | `tournaments` | |
| Lohkovaihe | `stages` (1. vaihe) | |
| Lohko | `stage_items` (ROUND_ROBIN) | `team_count` per lohko, joten epätasaiset lohkot (7 + 6) onnistuvat |
| Pudotuspelit | `stages` (2. vaihe), jossa yksi `stage_item` (SINGLE_ELIMINATION) | |
| Joukkue | `teams` | Lyhenne, kapteeni ja puhelin puuttuvat → `kyykka_team_profile` |
| Pelaaja | `players` | Määrittely ei tarvitse pelaajia erikseen. Voi jättää käyttämättä. |
| Kenttä | `courts` | |
| Ottelu | `matches` | |
| Admin | `users` + `users_x_clubs` | Yksi kerho (PoWi), adminit sen jäseninä |

Muuta huomioitavaa:
- Tauluissa `matches` ja `rounds` **ei ole `tournament_id`:tä**. Turnaukseen kuuluminen selviää vain JOINilla `rounds → stage_items → stages`. Tästä seuraa kohdan 8.1 haavoittuvuus.
- Turnauksen tila on vain `OPEN | ARCHIVED`. Määrittelyn `draft / running / finished` puuttuu.
- `dashboard_endpoint` (uniikki) vastaa määrittelyn `slug`-kenttää.
- Migraatiot: Alembic, 21 versiota, ja ne ajetaan automaattisesti käynnistyksessä (`auto_run_migrations=True`).

---

## 2. Tulosmalli

Lähteet: [models/db/match.py](../backend/bracket/models/db/match.py), [logic/ranking/calculation.py](../backend/bracket/logic/ranking/calculation.py)

**Bracket:** jokaisella ottelulla on kaksi kokonaislukua, `stage_item_input1_score` ja `stage_item_input2_score`. Ne eivät voi olla tyhjiä, ja oletusarvo on 0.

Ristiriidat määrittelyn kanssa:

1. **Suurempi voittaa.** `Match.get_winner()` ja sijoituslaskenta käyttävät `>`- ja `max()`-vertailuja. Kyykässä pienempi summa voittaa.
2. **Neljä lukua puuttuu.** Kyykkä tarvitsee luvut `home_r1`, `home_r2`, `away_r1` ja `away_r2`, pikauusinnan (1/0) ja finaalin lisäerät. Bracketissa on vain kaksi kokonaislukua.
3. **Pelattu ja pelaamaton ottelu näyttävät samalta.** Pelaamaton ottelu on 0–0, ja sijoituslaskenta ottaa mukaan kaikki ottelut, joissa on kaksi joukkuetta. Pelaamaton ottelu lasketaan siis tasapeliksi. Määrittelyn mukaan vain `Final`-tilassa olevat ottelut lasketaan. **[VARMISTA]** käyttöliittymässä.
4. **Ei tilakonetta, versiota eikä idempotenssia.** `PUT /matches/{id}` ylikirjoittaa luvut suoraan.
5. **Pudotuspelin tasapeli:** jos luvut ovat tasan, `get_winner()` palauttaa `None`, eikä puu etene.

Negatiiviset luvut ovat mahdollisia, koska sarakkeet ovat `Integer`-tyyppiä.

### Toteutusvaihtoehdot (päätettävä, ks. kohta 10)

- **A) Kyykkä-tulos on totuus, Bracketin luvut johdettuja (suositus).** Taulut `kyykka_match` ja `kyykka_match_extra_round` sisältävät erätulokset. Kun ottelu on `Final`, palvelin kirjoittaa johdetut arvot Bracketin score-kenttiin. Bracketin `get_winner()` ja sijoituslaskenta muutetaan kutsumaan Kyykkä-logiikkaa. Hard fork sallii tämän, ja muutos kirjataan tiedostoon `upstream-changes.md`.
- **B) Ei muutoksia Bracketin ytimeen, koodataan tulos.** Esimerkiksi score = −summa, jotta "suurempi voittaa" toimisi. Pikauusinnat ja lisäerät eivät mahdu tähän ilman lisäkikkailua. Hauras ratkaisu, ei suositella.

---

## 3. Sijoitus ja tasatilanteet

Lähde: [logic/ranking/calculation.py](../backend/bracket/logic/ranking/calculation.py)

- `rankings`-taulussa voi määritellä voiton, tasapelin ja tappion pisteet → **2 / 1 / 0 onnistuu konfiguraatiolla.**
- Lajittelu tehdään pelkästään pisteiden mukaan (`sorted(..., key=points)`). Tasatilanteessa järjestys on käytännössä satunnainen tietokannan järjestyksen mukaan.
- Keskinäistä ottelua, OKA:ta tai `needs_admin_decision`-tilaa ei ole.

**Johtopäätös:** sijoitus toteutetaan kokonaan Kyykkä-moduulissa (määrittelyn kohta 6). Bracketin oma laskenta ohitetaan Kyykkä-turnauksissa.

---

## 4. Lohkoista pudotuspeleihin ja seedaus

Lähteet: [logic/scheduling/handle_stage_activation.py](../backend/bracket/logic/scheduling/handle_stage_activation.py), [logic/scheduling/elimination.py](../backend/bracket/logic/scheduling/elimination.py)

**Bracketin toiminta:**
- Pudotuspelipuun jokainen paikka (`stage_item_input`) voi olla joko kiinteä joukkue tai viittaus muotoa "lohkon X sija N" (`winner_from_stage_item_id` + `winner_position`).
- Kun admin aktivoi seuraavan vaiheen, viittaukset korvataan joukkueilla **Bracketin oman sijoituksen** perusteella.
- Ensimmäisellä kierroksella paikat parittuvat järjestyksessä 1–2, 3–4 jne. Seuraavat kierrokset muodostuvat voittajista.
- Sallitut joukkuemäärät ovat **2, 4, 8, 16 tai 32**. Byejä ei ole, eikä pronssiottelua.

**Ristiriidat:**
- Aktivointi ei estä etenemistä, vaikka lohkossa olisi pelaamattomia otteluita tai ratkaisematon tasatilanne. Määrittelyn mukaan pudotuspelien muodostus pitää silloin estää.
- **Vaiheen deaktivointi nollaa kyseisen vaiheen ottelutulokset** (`clear_scores_for_matches_in_stage_item`) ilman vahvistusta tai lokia. Tämä on operatiivinen riski: admin voi vahingossa pyyhkiä kaikki pudotuspelitulokset.

**Mitä voi käyttää:**
- Paikka-viittausmekanismi sopii hyvin määrittelyn periaatteeseen *"Bracket-moottori generoi puun. Kyykkä-laajennus tuottaa vain seedatun osallistujalistan."* Kyykkä-moduuli laskee sijoitukset ja seedauksen ja asettaa paikkoihin joukkueet. Bracket hoitaa puun.
- Seedaustilat `cross_group` ja `ranked_overall` saa järjestämällä paikat sopivasti. `manual` onnistuu jo Bracketin käyttöliittymällä.

**Vaikutus avoimeen päätökseen 6:** esiasetusten pudotuspelimäärät (8, 16, 32) ovat kaikki sallittuja. Byet vaatisivat Bracketin muokkaamista. Yksinkertaisinta on rajata pudotuspeleihin etenevien määrä kahden potensseihin.

---

## 5. Aikataulutus ja kentät

Lähde: [logic/planning/matches.py](../backend/bracket/logic/planning/matches.py)

**Bracketin malli:**
- Ottelulla on `court_id`, `position_in_schedule` ja `start_time` sekä kesto ja marginaali (`duration_minutes` + `margin_minutes`, oletus turnaukselta, ylikirjoitettavissa ottelukohtaisesti).
- Kentän ottelut ketjutetaan: `start(n+1) = start(n) + kesto + marginaali` alkaen turnauksen `start_time`-ajasta. Kun marginaali on 0, tämä on täsmälleen määrittelyn kaava.
- Automaattinen aikataulutus asettaa lohkon i kentälle i. Yksi lohko per kenttä.
- Ottelun voi siirtää vetämällä toiselle kentälle tai toiseen kohtaan. Siirto laskee ajat uudelleen.
- Jos kenttää ei ole asetettu, `start_time` on tyhjä → määrittelyn "TBA" toimii suoraan.

**Puuttuu:**
- Tauot lohkovaiheen ja pudotuspelien välillä (`group_to_playoff_break_min`) sekä pudotuspelikierrosten välillä (`playoff_round_break_min`). Ajan uudelleenlaskenta ketjuttaa kentän kaikki ottelut vaiheesta riippumatta turnauksen alusta alkaen. **[VARMISTA]**
- Toiminto "+10 min tästä eteenpäin". Sen voi kiertää ottelukohtaisella marginaalilla, mutta oma toiminto on selkeämpi.
- Pudotuspelikierros ei voi alkaa ennen edellisen kierroksen loppua kaikilla kentillä (määrittelyn `max(end of round k-1)`).

**Suositus:** käytetään Bracketin kenttiä `court_id`, `position_in_schedule` ja `start_time`, mutta aikojen laskenta korvataan Kyykkä-laskennalla, joka tuntee tauot. ⚠️ Määrittelyn `kyykka_match`-taulussa on kentät `field_no`, `field_order` ja `scheduled_start`, jotka **toistaisivat Bracketin kenttiä**. Ehdotan, että ne poistetaan määrittelystä (ks. kohta 10).

---

## 6. Käyttäjät, oikeudet ja tunnistautuminen

Lähteet: [routes/auth.py](../backend/bracket/routes/auth.py), [config.py](../backend/bracket/config.py)

**Bracketin malli:**
- Admin kirjautuu sähköpostilla ja salasanalla (bcrypt). Hän saa JWT-tokenin (HS256), joka on voimassa **1 viikon**. Token kulkee `Authorization: Bearer` -otsakkeessa.
- Oikeus turnaukseen tulee kerhon kautta: käyttäjä → `users_x_clubs` → kerho → turnaukset. Roolit ovat OWNER ja COLLABORATOR, eikä niillä ole eroa turnausoikeuksissa.
- **Avoin rekisteröityminen on oletuksena päällä** (`allow_user_registration=True`, myös demotilit). Kuka tahansa voi luoda tilin, kerhon ja turnauksen.
- **Rate limitingiä ei ole** missään, ei edes kirjautumisessa.
- **SSO on kommentoitu pois** (`routes/auth.py`), joten Entra ID -kirjautumista ei ole valmiina.
- 2FA:ta ei ole.
- Julkinen näkymä: kun turnauksessa on `dashboard_public = true`, sen tiedot voi lukea ilman kirjautumista.

**Kyykkää varten tarvitaan:**
- **Joukkuesessio (PIN):** uusi tokentyyppi, joka on rajattu yhteen turnaukseen ja joukkueeseen, esim. JWT-claimit `{kind: "team", tournament_id, team_id}`. Bracketin nykyiset admin-tarkistukset hylkäävät tällaisen tokenin automaattisesti, koska `users`-taulusta ei löydy vastaavaa käyttäjää. Joukkue ei siis pääse admin-reitteihin. **[VARMISTA testillä]**
- **Tuotannossa:** `ALLOW_USER_REGISTRATION=false` ja demotilit pois. Adminit luodaan käsin.
- Rate limiting PIN- ja admin-kirjautumiseen sekä tulosten lähetykseen.
- 2FA:ta ei tarvita (päätetty 2026-10-17). Entra ID -kirjautuminen olisi mahdollinen lisä, mutta vaatii oman toteutuksen. Riippuvuuksissa on `fastapi_sso`-maininta, mutta koodi on pois käytöstä.
- Tokenin säilytyspaikka selaimessa **[VARMISTA]**: luultavasti localStorage.

---

## 7. API ja reaaliaikaisuus

- REST (FastAPI). OpenAPI-skeema löytyy hakemistosta `backend/openapi`, ja frontendin API-asiakas generoidaan siitä (`pnpm openapi-ts`).
- **Reaaliaikaisuus = pollaus.** Frontend hakee vaiheet ja joukkueet 5 sekunnin välein (SWR `refreshInterval`) ja kentät 60 sekunnin välein. WebSocketia ja SSE:tä ei ole.
- Kuormariski: `stages`-haku palauttaa koko turnauksen rakenteen otteluineen. Jos 80 joukkueen puhelimet pollaavat 5 sekunnin välein, kuorma on noin 16 pyyntöä sekunnissa raskaaseen endpointiin. **[VARMISTA kuormatestillä]** Määrittelyn linja "reaaliaikaisuus vain tarvittaessa" sopii tähän: aloitetaan pollauksella ja kevennetään joukkuenäkymän endpointia tarvittaessa.

---

## 8. Tietoturvahavainnot

### 8.1 ⚠️ Turnausten välinen pääsy otteluihin ja kierroksiin (korjaamatta upstreamissa)

`match_dependency` ja `round_dependency` ([routes/util.py](../backend/bracket/routes/util.py)) eivät rajaa hakua turnaukseen oikein. Upstream-commit #1721 korjasi vastaavan virheen vain `team_dependency`-funktiosta.

**Tila: korjattu 2026-10-17** (haara `fix/tournament-scoping`, ks. `upstream-changes.md`). Muut rajaamattomat UPDATE- ja DELETE-kyselyt (14 kpl) käytiin läpi: kaikkien kutsujat tarkistavat turnauksen, kerhon tai käyttäjän ennen kyselyä. Lukukyselyjä ei käyty systemaattisesti läpi. Sivuhuomio: `get_round_by_id` heittää `ValueError`-poikkeuksen, joten väärä kierros-id palauttaa HTTP 500:n eikä 404:ää. Tämä ei vuoda tietoja.

**Toimenpiteet:**
1. Korjataan molemmat funktiot samalla tavalla kuin `team_dependency` korjattiin #1721:ssä. `rounds`- ja `matches`-tauluissa ei ole `tournament_id`:tä, joten rajaus tehdään JOINilla `rounds → stage_items → stages`.
2. Lisätään turnausrajaus myös ottelujen UPDATE-kyselyihin ja regressiotestit (vrt. upstreamin `test_cross_tournament_team_access_denied`).
3. Käydään läpi muut kyselyt, jotka hakevat id:n perusteella ilman turnausrajausta.

### 8.2 Muut

- Avoin rekisteröityminen oletuksena (kohta 6) → pois tuotannosta.
- Ei rate limitingiä (kohta 6).
- Vaiheen deaktivointi nollaa tulokset ilman lokia (kohta 4).
- JWT voimassa viikon, eikä kirjautumisen mitätöintiä ole. Koska 2FA:ta ei käytetä, adminin tokenille kannattaa harkita lyhyempää voimassaoloa. Joukkuesessiolle se on joka tapauksessa tarpeen.

---

## 9. Käyttöönotto ja ympäristö

- [Dockerfile](../Dockerfile) rakentaa yhden imagen: frontend buildataan staattisiksi tiedostoiksi, ja backend tarjoilee ne. Tämä sopii hyvin yhteen Azure Container Apps -konttiin.
- ⚠️ Dockerfile kovakoodaa `VITE_API_BASE_URL=http://localhost:8400/api` build-vaiheeseen. Tuotantoa varten tämä on muutettava (esim. build-argumentti tai suhteellinen `/api`).
- `docker-compose.yml` käyttää valmista upstream-imagea, ei tämän repon koodia.
- Ladatut tiedostot (logot) tallennetaan hakemistoon `static/` → Azuressa tarvitaan pysyvä tallennus (Azure Files).
- Docker-image käyttää Python 3.14:ää, CI ja paikallinen kehitys Python 3.12:ta.
- Käyttöliittymä: React 19, Mantine 8, Vite, SWR, i18next. Kielet: de, el, en, es, fa, fr, it, ja, nl, pt, sv, zh. **Suomea ei ole.**

---

## 10. Määrittelyyn ja päätöksiin vaikuttavat asiat

**Kaikki kuusi hyväksytty 2026-10-17.** Päätökset on kirjattu määrittelyyn ([kyykka-technical-spec.md](kyykka-technical-spec.md)) ja CLAUDE.md:n kehitysjärjestykseen.

1. **Tulosmalli:** vaihtoehto A (kohta 2). Kyykkä-tulos on totuus, ja Bracketin `get_winner()` ja sijoituslaskenta muutetaan kutsumaan Kyykkä-logiikkaa.
2. **Poistetaan päällekkäisyys:** `kyykka_match.field_no`, `field_order` ja `scheduled_start` korvataan Bracketin kentillä `court_id`, `position_in_schedule` ja `start_time`.
3. **Turnauksen tila:** määrittelyn `draft / running / finished` toteutetaan `kyykka_tournament_config`-tauluun, ja Bracketin `OPEN / ARCHIVED` jää ennalleen.
4. **Pudotuspelit:** etenevien määrä rajataan arvoihin 2/4/8/16/32 (avoin päätös 6). Byejä ei tueta ensimmäisessä versiossa.
5. **Kehitysjärjestyksen alkuun** lisätään tietoturvakorjaus 8.1 sekä tuotannon perusasetukset: rekisteröityminen pois ja rate limiting.
6. **Vaiheen deaktivoinnin** tulosten nollaus estetään tai suojataan vahvistuksella ja audit-lokilla.

---

## 11. Ajamalla varmistetut asiat

Ajettu 2026-10-17 paikallisesti Dockerilla: image buildattu tämän repon `Dockerfile`:stä, PostgreSQL 18. Esimerkkiturnaukset rakennettiin API:n kautta skriptillä.

- [x] **Bracketin testit:** kaikki 89 backend-testiä (yksikkö + integraatio) menevät läpi.
- [x] **Esimerkkiturnaus (Pro-tyyppinen):** 13 joukkuetta, lohkot 7 + 6 ja 8 joukkueen pudotuspelit. Lohko A: 7 kierrosta ja 21 ottelua, lohko B: 5 kierrosta ja 15 ottelua, pudotuspelit: 3 kierrosta ja 7 ottelua. Round robin toimii epätasaisilla lohkoilla.
- [x] **Pelaamaton ottelu = tasapeli: vahvistettu.** Tilastot lasketaan uudelleen vasta, kun jokin tulos syötetään. Kun lohkon ensimmäinen tulos syötettiin, kaikki muut lohkon ottelut laskettiin 0–0-tasapeleiksi (esim. "V0 T5 H1"). Suurempi pistemäärä voitti (25 vs. 10).
- [x] **Pudotuspelit voi aktivoida kesken lohkovaiheen: vahvistettu.** Aktivointi palautti HTTP 200 ja täytti kaikki 8 paikkaa, vaikka lohkoista oli pelattu yksi ottelu ja kaikki muut joukkueet olivat tasapisteissä.
- [x] **Deaktivointi nollaa tulokset: vahvistettu.** Pudotuspelin tulos 30–20 muuttui arvoon 0–0, kun vaihe deaktivoitiin.
- [x] **Aikataulu:** automaattinen aikataulutus asettaa lohkon i kentälle i. Kaikki 7 pudotuspeliä menivät kentälle 1 peräkkäin heti kentän viimeisen lohkopelin jälkeen ilman taukoa. Kenttä 2 jäi tyhjäksi, ja 21 ottelun lohko kesti kentällä 1 yksin 10,5 tuntia. Kyykkä-aikataulutin on tarpeen.
- [x] **Normal-esiasetus** (80 joukkuetta, 16 lohkoa, 32 pudotuspeleihin): luonti ja aikataulutus onnistuvat. 160 lohkopeliä, 31 pudotuspeliä ja 85 kierrosta. `max_rounds=64` ei estä round robin -lohkoja.
- [x] **Kohdan 8.1 ongelma todennettu.** Toisen käyttäjän pyyntö palautti HTTP 500, mutta muutos ehti tallentua tietokantaan ennen virhettä, ja toisen turnauksen data muuttui. Korjauksen regressiotesti kirjoitetaan tämän perusteella.
- [x] **Token säilytetään selaimen `localStorage`:ssa** (`frontend/src/services/local_storage.tsx`). Joukkuesessiota suunniteltaessa huomioitava XSS-riski. Vaihtoehto on HttpOnly-eväste.
- [x] **API-huomio:** listat ovat sivutettuja (oletus 25, maksimi 100). Joukkuelista 80 joukkueelle vaatii parametrin `limit=100`.
- [ ] **Pollauksen kuorma 80 samanaikaisella käyttäjällä.** Ei vielä testattu, tehdään joukkuenäkymän toteutuksen yhteydessä.
