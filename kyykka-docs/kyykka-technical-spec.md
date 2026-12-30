# Kyykkä Tournament Management System: Tekninen määrittely

Versio: 0.1 (luonnos hyväksyttäväksi)
Päivämäärä: 2026-10-17
Domain: kyykka.app
Perusta: evroon/bracket (fork/laajennus), PostgreSQL, Azure-kontit

Tämä dokumentti täydentää Pre-Development Blueprintin. Se kokoaa yhteen keskustelussa päätetyt säännöt ja johtaa niistä tietomallin, tilakoneen, sijoituslogiikan ja aikataulutuksen. Kohdat, joita ei ole vielä päätetty, on merkitty tunnisteella **[AVOIN]**. Niitä ei ole keksitty puolesta.

---

## 0. Ohjaava periaate: helppokäyttöisyys pelaajalle

Sovelluksen tärkein laatuvaatimus on, että pelaajan on **todella helppo** käyttää sitä. Kun suunnitteluvaihtoehdoista pitää valita, valitaan se, joka on pelaajalle yksinkertaisin, kunhan tietoturva ja määrittelyn säännöt eivät kärsi. (Päätetty 2026-10-17.)

Peruskäyttötapaukset:

- **Pelaaja:** avaa `kyykka.app` → valitsee sarjan → valitsee joukkueen → syöttää PIN-koodin → näkee joukkueensa pelit ja kirjaa tulokset.
- **Admin:** avaa `kyykka.app/admin` → kirjautuu järjestäjien yhteisillä tunnuksilla → luo, muokkaa ja seuraa turnauksia.

**Pelaajan puoli toimii kokonaan puhelimella** (päätetty 2026-10-18). Pelaajat ovat ulkona kentän laidalla, ja heillä on käytössään vain puhelin, kun he kirjaavat tuloksia. Tästä seuraa:
- Jokainen pelaajan toiminto (sarjan valinta, kirjautuminen, omat pelit, tulosten kirjaus, vahvistus ja kiista) suunnitellaan ja testataan ensin puhelimen kokoisella näytöllä. Tietokone on toissijainen.
- Isot kosketusalueet ja isot numerot. Ei pientä tekstiä tärkeissä kohdissa. Hyvä kontrasti, koska näyttöä luetaan auringonvalossa.
- Numeroiden syöttöön näppäimistö, jossa on numerot ja miinusmerkki, koska erän pisteet voivat olla negatiivisia (kohta 3.1). Erillistä miinuspainiketta ei tehdä (päätetty 2026-10-18). Tarkistettava oikeilla puhelimilla (Android ja iPhone), että miinusmerkki on saatavilla. Jos ei ole, asiaan palataan.
- Toimii heikolla ja katkeilevalla mobiiliyhteydellä: lähetyksestä näkyy selvä tila (lähetetään, tallennettu, epäonnistui), epäonnistuneen voi lähettää uudelleen, eikä uudelleenlähetys luo kaksoistulosta (idempotenssi, kohta 5).
- Admin-puoli saa olla tietokonekäyttöön tehty.

Pelaajilla **ei ole käyttäjätilejä**. Pelaajista ei tallenneta käyttäjätietoja. Joukkueen PIN on joukkueen tunniste: koska PIN annetaan vain joukkueelle, sen kautta tehdyt muutokset ovat joukkueen tekemiä.

## 1. Roolit ja pääsy

### 1.1 Admin
- Yksi rooli. Admin voi luoda ja muokata turnauksia, hallita joukkueita, asettaa kenttiä, ratkaista kiistat, ratkaista tasatilanteet ja seurata turnauksen etenemistä.
- **Yksi yhteinen admin-tunnus kaikille järjestäjille** (päätetty 2026-10-17). Audit-lokiin kirjataan toimijaksi "admin". Yksittäistä järjestäjää ei eritellä.
- Admin-sivut ovat osoitteessa `kyykka.app/admin`.
- **Yksi kerho "PoWi"** (päätetty 2026-10-17). Bracket vaatii, että jokainen turnaus kuuluu kerhoon (club), ja kerho määrää käyttöoikeudet. Sovellus luo kerhon automaattisesti ja liittää yhteisen admin-tunnuksen siihen. Kerhon valinta ja kerhosivut piilotetaan adminilta, ja kaikki turnaukset luodaan tämän kerhon alle.
- Tunnistautuminen käyttäjätunnuksella ja salasanalla. **Ei 2FA:ta** (päätetty 2026-10-17), jotta kuka tahansa järjestäjistä voi tarvittaessa kirjautua admin-sivuille.
- Tunnus ja salasana tulevat ympäristömuuttujista tai Key Vaultista, **ei koskaan repoon**. Koska tunnus on yhteinen eikä 2FA:ta ole, tuotannon salasanan pitää olla pitkä ja satunnainen, ja se vaihdetaan, kun järjestäjäporukka vaihtuu.
- Kirjautumisyrityksiä rajoitetaan (rate limiting) **IP-osoitteen mukaan**, ei tunnuksen lukituksena. Yhteisen tunnuksen lukitus estäisi kaikkien järjestäjien pääsyn kesken turnauksen.
- Kaikki mutaatiot tarkistetaan palvelimella.

### 1.2 Joukkue
1. Käyttäjä avaa kyykka.app ja näkee listan **käynnissä olevista turnauksista**.
2. Valitsee turnauksen. Jos käynnissä on vain yksi, valinnan voi ohittaa **[AVOIN: ohitetaanko]**.
3. Syöttää adminin erikseen lähettämän **PIN-koodin**. Joukkue valitaan ensin hakukentällisestä valikosta (nimi tai lyhenne), ja sen jälkeen syötetään koodi (päätetty 2026-12-30, korvaa 2026-10-17 päätöksen pelkästä PIN-koodista). Joukkue voi vaihtaa koodinsa itse. Vaihtoa ehdotetaan kunnes joukkue on vaihtanut tai päättänyt pitää koodin; vaihto ei kirjaa ketään ulos. Koodin laatua ei rajoiteta.
4. Saa joukkuekohtaisen session, joka on rajattu siihen turnaukseen ja siihen joukkueeseen.

Session voimassaolo (päätetty 2026-10-18): sessio on voimassa niin kauan kuin turnaus on olemassa, eikä sitä tarvitse uusia kesken turnauksen. Sessio lakkaa, kun turnaus poistetaan tai kun admin luo joukkueelle uuden PIN-koodin. Uusi PIN mitätöi joukkueen vanhat sessiot, joten vuotanut PIN saadaan suljettua.

Pelaajille listataan vain turnaukset, joiden tila on "käynnissä" (päätetty 2026-10-18). Admin vaihtaa tilan.

**QR-kirjautumista ei tehdä** (päätetty 2026-10-18). Blueprint mainitsee sen vaihtoehtona ("PIN/QR") ja tulevana ominaisuutena (kohta 24), mutta se ei ole sovelluksen vaatimus. Joukkue kirjautuu vain sarjalla ja PIN-koodilla.

PIN-säännöt:
- PIN on joukkue- ja turnauskohtainen. Sovelluksen luomat koodit ovat turnauksen sisällä uniikkeja, mutta joukkueen itse valitsema koodi saa olla sama kuin toisella (päätetty 2026-12-30).
- **6 numeroa**, generoidaan satunnaisesti (kryptografisesti turvallinen satunnaisluku). Ei johdeta joukkueen numerosta, nimestä tai järjestyksestä.
- **Tallennetaan selkotekstinä, ja admin näkee jokaisen joukkueen PIN-koodin admin-sivuilla milloin tahansa** (päätetty 2026-10-18). Perustelu: jos joukkue unohtaa koodin, sen voi kysyä adminilta. Sovellus ei käsittele arkaluonteisia tietoja. Admin voi luoda joukkueelle uuden koodin, jolloin vanha lakkaa toimimasta ja joukkueen vanhat sessiot mitätöityvät.
- Väärät yritykset rajoitetaan **IP-osoitteen mukaan** (rate limiting). Joukkuekohtaista lukitusta ei käytetä, koska toisen joukkueen kiusaaminen lukituksella ei saa olla mahdollista.
- Adminille "PIN-lista" -vienti (joukkue, kapteeni, puhelinnumero, PIN).
- Audit-lokiin kirjataan joukkue, ei yksittäistä pelaajaa.

### 1.3 Julkinen käyttäjä
Vain luku: turnauslista, aikataulu, sarjataulukot, pudotuspelipuu, julkaistut tulokset. Ei kiistoja, ei admin-tietoja, ei PIN-koodeja.

Huom (2026-10-18): Bracket julkaisee julkisen turnauksen joukkuelistan, vaiheet, kentät ja pisteytyksen ilman kirjautumista. Kapteenien nimiä ja puhelinnumeroita (vaihe 17) **ei saa lisätä** näihin julkisiin vastauksiin, vaan ne pidetään `kyykka_team_profile`-taulussa ja näytetään vain adminille.

Toteutus (vaihe 13): `backend/bracket/kyykka/team_access.py` ja `team_routes.py`. API: `GET /kyykka/public/tournaments`, `POST /kyykka/team/login`, `GET /kyykka/team/me`, `GET /tournaments/{id}/kyykka/team_pins`, `POST /tournaments/{id}/kyykka/team_pins/generate`, `POST /tournaments/{id}/kyykka/teams/{team_id}/pin` ja `PUT /tournaments/{id}/kyykka/status`.

---

## 2. Turnauksen konfiguraatio

Kaikki rakenteet ovat dataa, ei koodia. Pro/Normal/Business ovat esiasetuksia.

| Asetus | Kuvaus |
|---|---|
| `name`, `slug`, `status` | Nimi, URL-tunniste, tila (draft / running / finished) |
| `team_count` | Joukkueiden määrä |
| `group_count` | Lohkojen määrä |
| `playoff_qualifiers` | Pudotuspeleihin etenevien määrä |
| `playoff_seeding_mode` | Seedausvaihtoehto (ks. kohta 7) |
| `field_count` | Kenttien määrä |
| `match_duration_min` | Yhden pelin kesto minuutteina |
| `first_match_start` | Ensimmäisen pelin aloitusaika |
| `group_to_playoff_break_min` | Tauko lohkovaiheen ja pudotuspelien välillä |
| `playoff_round_break_min` | Tauko pudotuspelikierrosten välillä (erillinen asetus) |
| `timezone` | Europe/Helsinki |

Huomioita:
- Lohkot eivät välttämättä ole tasakokoisia (esim. 13 joukkuetta / 2 lohkoa = 7 + 6). Jako tehdään siten, että koot eroavat korkeintaan yhdellä, ja admin voi muuttaa jakoa.
- Turnauksen luontinäkymässä näytetään **arvioitu päättymisaika** ja otteluiden kokonaismäärä, jotta ylimitoitus huomataan heti.
- Turnaukset ovat toisistaan eristettyjä (kaikki data sidotaan `tournament_id`:hen).
- **Ensimmäisen version rajaukset (päätetty 2026-10-17):** pudotuspeleihin etenevien määrän pitää jakautua tasan lohkoille (kaikki esiasetukset täyttävät tämän). Seedaustapa on `manual`: pudotuspelipaikat asetetaan käsin, kunnes kohdan 7 säännöt on päätetty. Joukkueet lisätään lohkoihin myöhemmin (CSV-tuonti).
- **Lohkojako (päätetty 2026-12-30):** admin voi arpoa kaikki joukkueet lohkoihin yhdellä napilla, tarkistaa tuloksen ja vaihtaa kahden joukkueen paikkoja. Arvonta ja vaihdot lukittuvat, kun yksikin tulos on kirjattu. Tämä ei muuta kohdan 6 sääntöä: sijoituksia ei koskaan arvota.
- **Arvioitu päättymisaika** on optimistinen: se olettaa, että kentät ovat käytössä rinnakkain ilman tyhjää aikaa ja ettei joukkue pelaa kahta peliä yhtä aikaa. Todellinen aikataulu voi venyä.
- Toteutus: `backend/bracket/kyykka/tournament_config.py` (säännöt ja arvio) ja `structure.py` (luonti Bracketin rakenteeksi). API: `GET /kyykka/presets`, `POST /kyykka/tournaments/preview`, `POST /kyykka/tournaments` ja `GET /tournaments/{id}/kyykka/config`.

Esimerkkejä (esiasetuksia):
- Pro: 14 joukkuetta, 2 lohkoa, 8 pudotuspeleihin
- Normal: 80 joukkuetta, 16 lohkoa, 32 pudotuspeleihin
- Business: 40 joukkuetta, 8 lohkoa, 16 pudotuspeleihin

---

## 3. Ottelu ja pisteytys

### 3.1 Pelin kulku
- Jokainen erä alkaa 80 pisteestä per joukkue, joten kahden erän pelissä on yhteensä 160 pistettä. Tavoite on saada pisteet mahdollisimman pieniksi.
- Peli koostuu **kahdesta erästä**. Kummankin joukkueen pisteet syötetään erittäin erikseen.
- Pelitulos = erä 1 + erä 2. **Pienempi summa voittaa.**
- Pisteet voivat olla negatiivisia. Esimerkki: joukkue 1: -2, joukkue 2: 10, joukkue 1 voittaa.
- Sama summa = tasapeli.

### 3.2 Tallennettavat luvut
Per ottelu tallennetaan neljä lukua: `home_r1`, `home_r2`, `away_r1`, `away_r2`. Summat ja voittaja lasketaan palvelimella eikä niitä tallenneta itsenäisinä totuuksina.

### 3.3 Validointi
- Kokonaisluvut, negatiiviset sallittu.
- Varoitus (ei esto), jos yhden erän arvo on yli 80 (erän lähtöpisteet) tai epätavallisen pieni. Varmistuskysely käyttäjälle ennen lähetystä.
- Kaikki neljä lukua vaaditaan.

**Päätetty 2026-10-18:** erän pisteeksi hyväksytään kokonaisluku välillä −999…999. Raja ei ole kyykän sääntö, vaan suojaa ilmeisiltä näppäilyvirheiltä. (Todellinen alaraja on edelleen auki, mutta sitä ei tarvita toteutukseen.)

### 3.4 Lohkopelin tulos
- Voitto: 2 sarjapistettä, tasapeli: 1 kummallekin, tappio: 0.
- Lohkossa pelataan kerran toisiaan vastaan (round robin, n(n-1)/2 ottelua per lohko).

### 3.5 Pudotuspelien tasatilanne
Kun erät 1 ja 2 antavat tasan:

| Tilanne | Ratkaisu |
|---|---|
| Tavallinen pudotuspeli | **Pikauusinta**: kaksi lukua (1 ja 0). Joukkue, jolla on 1, voittaa. Validointi: täsmälleen yksi 1 ja yksi 0. |
| Sarjan finaali | **Kolmas erä**: tavallinen erä, jonka pisteet lasketaan mukaan summaan. Jos summa on edelleen tasan, pelataan **uusi erä** (neljäs, viides, ...) kunnes voittaja selviää. |

- Aloitusvuoro ja kenttäpuolisko arvotaan kentällä, ei järjestelmässä.
- Finaali tunnistetaan lipulla `is_series_final`, joka johdetaan pudotuspelipuun viimeisestä kierroksesta. Jokaisella sarjalla (Pro, Normal, Business) on oma finaalinsa. Admin voi tarkistaa lipun.
- Lisäerät mallinnetaan taulussa `match_extra_round` (ks. kohta 4), ei kiinteinä sarakkeina, koska erien määrä on avoin.

---

## 4. Tietomalli (ehdotus)

Perusperiaate: **tarkista ensin Bracketin skeema** ja käytä sen Tournament, Team, Stage, Group ja Match -käsitteitä. Alla on Kyykkä-laajennukset omina tauluinaan, jotka viittaavat Bracketin tauluihin. Älä muuta Bracketin ydintaulujen merkitystä.

```text
kyykka_tournament_config
  tournament_id (FK -> bracket tournament)  PK
  status (draft | running | finished),
  field_count, match_duration_min, first_match_start,
  group_to_playoff_break_min, playoff_round_break_min,
  playoff_seeding_mode, playoff_qualifiers, timezone,
  registration_format (single_team | multi_team)

kyykka_team_profile
  team_id (FK)  PK
  tournament_id, short_name, captain_name, phone (kaikki nullable)

kyykka_team_access
  id PK, tournament_id, team_id,
  pin,                     -- 6 numeroa, selkotekstinä (päätetty 2026-10-18)
  pin_version int,         -- kasvaa, kun PIN luodaan uudelleen; mitätöi vanhat sessiot
  created_at, rotated_at
  suggest_pin_change bool,  -- true, kunnes joukkue vaihtaa tai pitää koodinsa
  UNIQUE (team_id)

kyykka_match
  match_id (FK -> bracket match)  PK
  home_r1, home_r2, away_r1, away_r2 (nullable int),
  tiebreak_home (nullable 0/1), tiebreak_away (nullable 0/1),
  is_series_final bool,
  result_state (enum, ks. kohta 5),
  version int            -- optimistinen lukitus

kyykka_match_extra_round
  id PK, match_id, round_no (3,4,5,...),
  home_points, away_points

kyykka_result_submission
  id PK, match_id, submitted_by_team_id, kind (initial | correction),
  payload jsonb, comment, created_at

kyykka_dispute
  id PK, match_id, raised_by_team_id,
  proposed_payload jsonb, comment, created_at,
  resolved_by_admin_id, resolved_at, resolution_payload jsonb

kyykka_audit_log   (append-only)
  id PK, tournament_id, match_id (nullable),
  actor_type (admin | team | system), actor_id,
  action, before jsonb, after jsonb, created_at

kyykka_standing_override
  id PK, tournament_id, group_id, ordered_team_ids jsonb,
  decided_by_admin_id, created_at
```

Huomioita:
- **PIN selkotekstinä (päätetty 2026-10-18, korvaa 2026-10-17 päätöksen HMAC-hashista):** joukkue haetaan kolmikolla (turnaus, joukkue, PIN) (2026-12-30). Sessio sisältää `pin_version`-arvon, joten uuden PIN-koodin luonti mitätöi vanhat sessiot.
- **Tulosmalli (päätetty 2026-10-17):** `kyykka_match` ja `kyykka_match_extra_round` ovat tuloksen ainoa totuus. Kun ottelu on `Final`, palvelin kirjoittaa johdetut arvot Bracketin score-kenttiin. Bracketin `get_winner()` ja sijoituslaskenta muutetaan kutsumaan Kyykkä-logiikkaa (pienempi summa voittaa, pikauusinta ja lisäerät huomioidaan). Muutokset kirjataan tiedostoon `upstream-changes.md`.
- **Toteutus (vaihe 14, 2026-10-18):** Bracketin voittajalogiikkaa ei muutettu. Kun tulos on `Final`, Bracketin score-kenttiin kirjoitetaan lopputulos muodossa 1–0 (koti voitti), 0–1 (vieras voitti) tai 1–1 (tasapeli), ja 0–0 tarkoittaa pelaamatonta. Bracketin sarjataulukkolaskentaan lisättiin vain pelaamattomien (0–0) ohitus. Oikeat erätulokset ovat Kyykkä-tauluissa. Huom: Bracketin omilla sivuilla (myös julkisella sivulla) näkyy tämä 1–0-muoto, kunnes julkiset sivut näyttävät Kyykkä-tulokset.
- **Kenttä, järjestys ja aika (päätetty 2026-10-17):** käytetään Bracketin `matches`-taulun kenttiä `court_id` (tyhjä = "TBA"), `position_in_schedule` (= kentän ottelujärjestys) ja `start_time` (UTC). Niitä ei toisteta `kyykka_match`-taulussa.
- **Turnauksen tila (päätetty 2026-10-17):** `draft / running / finished` on `kyykka_tournament_config.status`-kentässä. Bracketin `OPEN / ARCHIVED` jää ennalleen.
- `kyykka_audit_log`: ei UPDATE- eikä DELETE-oikeutta sovelluskäyttäjälle (käytä tietokannan oikeuksia tai triggeriä).
- Kaikki tulosoperaatiot ovat transaktioita, ja `version` estää samanaikaiset ylikirjoitukset.
- Ajat tallennetaan UTC:nä ja näytetään Europe/Helsinki -ajassa.

---

## 5. Tuloksen tilakone

```text
Scheduled
  -> Result Submitted -> Awaiting Confirmation
        -> Confirmed -> Final
        -> Disputed -> Admin Review -> Admin Resolved -> Final

(pudotuspeli, summa tasan) 
  -> Needs Tiebreak -> (lisäkenttä syötetty) -> Awaiting Confirmation
```

Oikeudet:

| Toiminto | Kuka |
|---|---|
| Lähettää tuloksen | Kotijoukkue (kaikki neljä lukua) |
| Vahvistaa tai kiistää | Vierasjoukkue |
| Tarkistaa, muokkaa, ratkaisee | Admin |
| Muuttaa lopullista tulosta | Vain admin (korotettu oikeus, kirjataan lokiin) |

Lukittuminen (päätetty 2026-10-18):
- Kotijoukkue voi korjata tulosta niin kauan kuin vierasjoukkue ei ole vielä vastannut.
- Tulos lukittuu joukkueilta heti, kun vierasjoukkue vahvistaa sen (tila `Final`) tai kiistää sen (admin ratkaisee).
- Jokainen korjaus vaatii uuden vahvistuksen. Vahvistus sisältää version, jonka vierasjoukkue näki, joten vierasjoukkue vahvistaa aina juuri ne luvut, jotka se näki.
- Lopullista tulosta voi muuttaa vain admin, ja muutos kirjataan lokiin.
- Kiista lukitsee ottelun, kiistäjän on pakko kirjoittaa syy, ja admin asettaa lopullisen tuloksen (päätetty 2026-10-18).
- Kiistakeskuksen rajaus (päätetty 2026-10-18): kiistävä joukkue ei syötä omaa ehdotustaan tuloksesta, kotijoukkue ei vastaa kiistaan, eikä adminilla ole "palauta joukkueille" -vaihtoehtoa. Järjestäjät voivat kysyä lisätietoja paikan päällä. Admin näkee ottelun koko historian (alkuperäinen lähetys, korjaukset, kiistan syy ja ratkaisu) audit-lokista.
- "Needs Tiebreak" ei ole oma tila: pudotuspelin tasatilanteen lisäkentät täytetään samassa lomakkeessa, ja palvelin hylkää tuloksen, josta voittaja ei selviä yksiselitteisesti.
- Bracketin oma tulossyöttö on estetty Kyykkä-turnauksissa. Admin kirjaa ja muuttaa tulokset Kyykkä-tuloslomakkeella (päätetty 2026-10-18).
- Audit-loki tehdään vaiheessa 14, koska jokainen tulostoiminto kirjataan siihen (päätetty 2026-10-18).

Säännöt:
- Kiista lukitsee ottelun joukkueilta.
- Toistettu lähetys ei luo duplikaattia (idempotency key).
- Pudotuspelissä ottelu ei ole valmis ennen kuin voittaja on yksiselitteinen. Kun erät 1 ja 2 ovat tasan, käyttöliittymä näyttää automaattisesti pikauusinnan tai finaalissa kolmannen erän kentän. Vahvistusprosessi koskee myös näitä kenttiä.
- Sarjataulukko ja pudotuspelipuu päivittyvät vasta, kun ottelu on `Final`.

**Koti- ja vierasjoukkue (päätetty 2026-10-18):**
- **Lohkopelit:** lohkon joukkueet numeroidaan lohkon paikkojen mukaan (1, 2, 3, …). Kun joukkueet *i* < *j* kohtaavat, *i* on kotijoukkue, jos *i* + *j* on pariton, muuten *j*. Parittoman kokoisessa lohkossa jokaisella joukkueella on täsmälleen yhtä monta koti- ja vieraspeliä. Parillisen kokoisessa ero on yksi peli, mikä on tasaisin mahdollinen jako.
- **Pudotuspelit:** kotijoukkue on pudotuspelipuun ylempi paikka. Kiinteällä kaaviolla (kohta 7) lohkovoittaja on siis kotijoukkue.
- Aloitusvuoro ja kenttäpuolisko arvotaan edelleen kentällä (kohta 3.5), joten kotijoukkue tarkoittaa sovelluksessa sitä, kumpi kirjaa tuloksen ja kumpi vahvistaa.

**[AVOIN]** Aikaraja vahvistukselle (esim. automaattinen vahvistus tai muistutus, jos vierasjoukkue ei reagoi).

---

## 6. Lohkon sijoitusjärjestys

Lasketaan vain lohkon omista otteluista, jotka ovat tilassa `Final`.

Algoritmi:

1. Järjestä joukkueet **sarjapisteiden** mukaan (enemmän on parempi).
2. Käsittele jokainen tasapisteryhmä erikseen:
   - **Kaksi joukkuetta tasan:** keskinäisen ottelun voittaja on edellä. Jos keskinäinen peli päättyi tasan, siirry OKA:an.
   - **Kolme tai useampi joukkuetta tasan:** ohita keskinäiset ottelut ja järjestä suoraan **OKA:n** mukaan.
3. **OKA** = joukkueen kaikkien lohko-otteluiden pelipisteiden (erä 1 + erä 2) keskiarvo. Pienempi on parempi. Esimerkki: (25+25+25)/3 = 25.
4. Jos joukkueet ovat edelleen tasan OKA:n jälkeen, lohko siirtyy tilaan **`needs_admin_decision`**:
   - Järjestelmä ei koskaan arvo itse.
   - Pudotuspelien muodostus estetään, kunnes admin on tallentanut järjestyksen (`kyykka_standing_override`).
   - Päätös kirjataan audit-lokiin (kuka, milloin).
5. Jos OKA erottelee vain osan kolmen tai useamman joukkueen tasaryhmästä ja jäljelle jää tasan kaksi joukkuetta, niiden järjestyksen ratkaisee ensin **keskinäinen ottelu**. Jos sekin päättyi tasan, ne menevät admin-päätökseen. (Päätetty 2026-11-01.)

**Päätetty 2026-11-01:**
- Admin-päätös vaaditaan vain, kun ratkaisematon tasatilanne vaikuttaa jatkoon pääsyyn tai jatkopaikkaan (tasatilanne alkaa jollain jatkoon oikeuttavalla sijalla). Alemmat tasatilanteet näytetään jaettuna sijana.
- Tasatilanne ratkaistaan vasta, kun lohkon kaikki ottelut ovat `Final`. Kesken olevassa lohkossa tasatilanteet näytetään jaettuina sijoina.
- Pudotuspelejä ei voi aloittaa, ennen kuin kaikki lohko-ottelut ovat `Final` ja jatkoon pääsyyn vaikuttavat tasatilanteet on ratkaistu.
- Adminin päätös pätee täsmälleen samaan tasan olevien joukkueiden joukkoon. Jos tulos muuttuu ja tasatilanne muuttuu, päätös ei päde, ja lohko vaatii uuden päätöksen. Jos täsmälleen sama tasatilanne syntyy uudelleen, aiempi päätös pätee taas.
- OKA verrataan tarkkoina murtolukuina ja näytetään kahdella desimaalilla.
- Toteutus: `backend/bracket/kyykka/standings.py` (säännöt), `standings_service.py` ja `standings_routes.py`; admin-sivu `/tournaments/:id/sarjataulukot`, joukkueen sivulla oma lohko ja muut lohkot. Pudotuspelipaikat ("Lohko A, sija 1") täytetään tällä järjestyksellä.

Epätasaisten lohkojen vaikutus:
- OKA on keskiarvo, joten se on vertailukelpoinen eri kokoisissa lohkoissa.
- Sarjapisteet **eivät** ole vertailukelpoisia eri kokoisten lohkojen välillä (isommassa lohkossa pelataan enemmän otteluita). Siksi lohkojen välinen vertailu (esim. paras toinen -sijat) ei saa perustua raakoihin sarjapisteisiin. **[AVOIN]** Jos eri kokoisista lohkoista tarvitaan lohkojen välinen vertailu, sääntö on päätettävä erikseen.

---

## 7. Pudotuspelien seedaus

Seedausvaihtoehto valitaan turnausta luotaessa (`playoff_seeding_mode`). Ehdotetut vaihtoehdot:

| Tila | Kuvaus |
|---|---|
| `cross_group` | Lohkon voittaja kohtaa toisen lohkon toiseksi tulleen (tai vastaavan), ja samasta lohkosta tulleet eivät kohtaa ensimmäisellä kierroksella, jos se on mahdollista. |
| `ranked_overall` | Kaikki etenevät asetetaan yhteiseen järjestykseen sijoituksen mukaan (kaikki voittajat ensin, sitten kakkoset jne.) ja puu muodostetaan perinteisellä seedauksella (1 vs. viimeinen jne.). |
| `random_draw` | Admin käynnistää arvonnan, järjestelmä ehdottaa parit (samasta lohkosta tulleet erillään), ja admin vahvistaa. Arvonnan siemen ja tulos tallennetaan lokiin. |
| `manual` | Admin asettaa parit käsin. |

**Päätetty 2026-10-17:** `playoff_qualifiers` on yksi arvoista 2, 4, 8, 16 tai 32. Byejä ei tueta ensimmäisessä versiossa, koska Bracketin pudotuspelipuu tukee vain näitä kokoja.

**Periaate (päätetty 2026-10-18, järjestäjien kommentti):** "Kiinteät kaaviot, esim. A1 vs B2. Saman lohkon joukkueet eri puolille kaaviota. Seedaus on sit helppo tehdä itse." Eli `cross_group`-tyyppinen kiinteä kaavio: lohkon voittaja kohtaa toisen lohkon kakkosen, ja saman lohkon joukkueet sijoitetaan pudotuspelipuun eri puoliskoille. Tarkat kaaviot (mikä paikka kohtaa minkä) kirjataan jokaiselle esiasetukselle erikseen ja hyväksytään esimerkkien kautta ennen toteutusta.

**[AVOIN]** Seuraavat asiat on päätettävä ennen toteutusta:
- Tarkat kiinteät kaaviot esiasetuksille (Pro: 2 lohkoa × 4 etenevää, Normal: 16 × 2, Business: 8 × 2). Kun lohkosta etenee yli kaksi joukkuetta (Pro), kaikkia saman lohkon joukkueita ei voi sijoittaa eri puoliskoille, joten säännön tarkka muoto on sovittava.
- Tarkka sääntö `ranked_overall`-tilan yhteiselle järjestykselle eri kokoisissa lohkoissa (ks. kohta 6, sarjapisteet eivät sovi suoraan vertailuun).
- Miten etenevien määrä jaetaan lohkoille, jos lohkot ovat eri kokoisia (sama määrä jokaisesta lohkosta vai suhteessa kokoon)?
- Tulevatko samasta lohkosta tulleiden välttämissäännöt voimaan vain ensimmäisellä kierroksella?

Bracket-moottori generoi puun. Kyykkä-laajennus tuottaa vain seedatun osallistujalistan.

---

## 8. Aikataulutus ja kentät

### 8.1 Kentän asetus
- Jokainen ottelu on yhdellä kentällä. Admin asettaa kentän käsin.
- Ennen asetusta kenttä ja aloitusaika näytetään muodossa **"TBA"**.

### 8.2 Aloitusaikojen laskenta
Jokaisella kentällä ottelut ketjutetaan `position_in_schedule`-järjestyksessä (Bracketin kenttä):

```text
start(n) = first_match_start + (n - 1) * match_duration_min      (kentän n:s ottelu)
```

Esimerkki: kesto 30 min, alku 17.00, ensimmäinen peli 17.00, seuraava samalla kentällä 17.30.

Pudotuspelit:

```text
playoff_round_1_start = max(end of all group matches) + group_to_playoff_break_min
round_k_start        = max(end of round k-1 matches) + playoff_round_break_min
```

Esimerkki: viimeinen lohkopeli alkaa 18.00 ja kestää 30 min, päättyy 18.30. Tauko 1 h antaa pudotuspelien alun 19.30.

### 8.3 Käytännön säännöt
- Aloitusaika on **ohjeellinen**. Todellista viivästystä ei lasketa automaattisesti (pikauusinnat, kolmannet erät).
- Admin voi siirtää yksittäisen ottelun tai koko kentän aikataulua ("+10 min tästä eteenpäin").
- Jos kenttää ei ole asetettu, aikaa ei lasketa ("TBA").
- Admin voi vaihtaa ottelujärjestystä kentällä.
- **Käsin muokkaus (päätetty 2026-12-30):** ottelu pysyy siinä, mihin admin sen laittaa, eivätkä muut ottelut liiku. Päällekkäisyydet (kenttä, joukkue) ja liian aikaisin alkava pudotuspeli näytetään varoituksina, jotka eivät estä tallennusta. Pelattua ottelua ei voi siirtää.
- Bracketin aikataulutin ei tunne taukoja (ks. `upstream-analysis.md` kohta 5), joten aikojen laskenta tehdään Kyykkä-laajennuksessa. Tulos tallennetaan Bracketin kenttiin.

### 8.4 Mitoitus
Lohko-otteluiden määrä per lohko on n(n-1)/2:
- 5 joukkuetta: 10 ottelua
- Normal (80/16): 160 lohkopeliä yhteensä, 30 min kestolla 80 tuntia kenttäaikaa, joten kenttien määrä ratkaisee, mahtuuko turnaus aikaan.
- Pro (14/2, 7+7): 21 ottelua per lohko, 42 yhteensä.

---

## 9. CSV-tuonti

Lähde: Google Forms → Google Sheets → CSV → admin-tuonti.

Esimerkkiotsikot (nykyinen lomake, muuttuu vielä): Aikaleima, Sähköpostiosoite, Joukkueen nimi, Joukkueen nimen lyhenne, Kapteenin nimi (kapteeni on 1. pelaaja), Pelaajan 2-6 nimi, maksukuittaus, kysymykset ja toiveet, tietosuojahyväksyntä. Tulossa: **puhelinnumero**.

Periaatteet:
- **Sarakkeiden yhdistäminen (column mapping):** admin valitsee, mikä CSV-sarake vastaa mitäkin kenttää. Lomakkeen muutokset eivät riko tuontia.
- **Tallennettavat kentät (päätetty 2026-11-01):** joukkueen nimi (pakollinen), lyhenne, kapteenin nimi ja kapteenin puhelinnumero (valinnaiset). Muita sarakkeita ei tallenneta: ei sähköpostia, muiden pelaajien nimiä, maksuja, ruokavalioita, majoitusta tai vapaita kommentteja. Ne jäävät lomakkeen vastauksiin. Puuttuvat valinnaiset kentät jätetään tyhjiksi, ja esikatselu varoittaa niistä.
- Lyhenne, kapteeni ja puhelin tallennetaan tauluun `kyykka_team_profile`, ja ne näkyvät vain adminille (ei Bracketin julkisessa joukkuelistassa, ei joukkueiden näkymissä). Audit-lokiin kirjataan vain muuttuneiden kenttien nimet, ei henkilötietoja.
- **Ilmoittautumistapa (`registration_format`, päätetty 2026-11-01)** valitaan turnausta luotaessa, ja sitä voi muuttaa, kun turnaus on luonnos:
  - `single_team`: yksi rivi on yksi joukkue (yleinen sarja, Pro).
  - `multi_team`: yhteyshenkilö ilmoittaa samalla rivillä 1–5 joukkuetta (yrityssarja). Jokaisesta täytetystä joukkueen nimestä tulee oma joukkue, ja yhteyshenkilö ja hänen puhelinnumeronsa tallentuvat jokaisen joukkueen kapteeniksi. Yrityksen nimeä ei tallenneta.
  - Esiasetus valitsee oletuksen (Business: `multi_team`, muut: `single_team`).
- **Duplikaatit (päätetty 2026-11-01):** esikatselu merkitsee rivit, joiden nimi on jo turnauksessa tai toisella rivillä, tai joiden lyhenne on jo käytössä. Ne ovat oletuksena valitsematta, ja admin voi silti valita ne tuotavaksi.
- Tiedot sisään CSV-tiedostona tai liittämällä rivit suoraan taulukosta (sarkaimella eroteltu). Erotin ja merkistö tunnistetaan automaattisesti.
- Käytä oikeaa CSV-jäsennintä (pilkkuja ja lainausmerkkejä otsikoissa ja soluissa).
- Esikatselu ja validointi ennen kirjoitusta: duplikaatit (nimi, lyhenne), pakolliset kentät, pituudet.
- Ei koskaan suoraan tuotantoon validoimatta. Tallenna kuka tuonnin teki ja milloin.
- Tuonnin jälkeen: PIN-koodien generointi ja PIN-listan vienti.
- Toteutus (2026-11-01): `backend/bracket/kyykka/team_import.py` (jäsennys, sarakkeiden ehdotus, tarkistukset), `team_import_routes.py` (esikatselu `POST /tournaments/{id}/kyykka/team_import/preview` ja tuonti `POST /tournaments/{id}/kyykka/team_import`) ja sivu `/tournaments/:id/tuonti`. Tuonti tarkistaa kaiken uudelleen palvelimella, tallentaa kaikki tai ei mitään, ei ylitä turnauksen joukkuemäärää ja hylkää toistetun pyynnön (duplikaatit tuodaan vain, jos admin valitsi ne erikseen). Liitetty teksti käsitellään muistissa, eikä sitä tallenneta.

---

## 10. Sivut

Julkiset:
- Käynnissä olevien turnausten valinta (etusivu)
- Turnauksen kotisivu, aikataulu (kenttä + aloitusaika tai "TBA"), sarjataulukot, pudotuspelipuu, julkaistut tulokset
- Toteutus (2026-11-01): julkinen tulostaulu `/sarja/:id/taulu` ilman kirjautumista, vain käynnissä oleville ja päättyneille sarjoille. Välilehdet "Lohkovaihe" (kaikki lohkot sarjataulukkoineen ja kaikki ottelut: lopullinen tulos tai aika ja kenttä tai "TBA") ja "Pudotuspelit" (puu; tämänhetkiset jatkoon menijät haalealla kursiivilla, kunnes lohko on valmis). Vain lopulliset tulokset näytetään: vahvistusta odottava tai kiistetty tulos ei ole julkinen. Tiedot päivittyvät 30 sekunnin välein. Infonäyttötila `?naytto`: isompi teksti, lohkot sivuittain (2–4 kerrallaan näytön leveyden mukaan), sivu vaihtuu 15 sekunnin välein ja kierron lopuksi näytetään pudotuspelit; välilehtiä voi silti painaa. Linkki joukkueen sivulta ja adminin Sarjataulukot-sivulta. Taululla ei koskaan näy kapteeneja, puhelinnumeroita eikä PIN-koodeja (testi).

Joukkue:
- Sarjan valinta → PIN
- Joukkueen näkymä: nykyinen ja tulevat ottelut (kenttä ja aika), otteluhistoria, tuloksen syöttö (neljä lukua + tarvittaessa pikauusinta/lisäerä), vahvistus, kiistan avaus, sarjataulukko ja puu
- Mobiili ensin: iso kosketusalue, vähän vaiheita, toimii hitaalla yhteydellä, uudelleenyritys tulosten lähetykseen
- Toteutus (vaihe 14, 2026-10-18): ottelusivu `/joukkue/ottelu/:id`. Kotijoukkue kirjaa tuloksen taulukkoon (rivi per erä, joukkueet sarakkeina), summa ja voittaja näkyvät heti, pudotuspelin tasatilanteessa näkyy pikauusinnan valinta ja finaalissa lisäerärivit. Vierasjoukkue vahvistaa tai kiistää (syy pakollinen). Pelikortissa näkyy oman joukkueen pisteet ensin ja merkintä Voitto, Tappio, Tasapeli tai Kiistetty.

Admin:
- Dashboard ja turnauksen seuranta
- Turnauksen konfiguraatio (kentät, kesto, tauot, seedaus)
- Joukkueiden hallinta, CSV-tuonti, PIN-hallinta
- Lohkot, ottelut, kenttien ja aikataulun hallinta (siirrä aikataulua)
- Kiistakeskus (alkuperäinen lähetys, ehdotettu korjaus, kommentit, historia, ratkaisu)
- Toteutus (vaihe 14, 2026-10-18): Tulokset-sivu listaa ottelut tiloineen (suodatus: kaikki, kiistetyt, odottaa vahvistusta, ei tulosta, lopulliset). Admin asettaa tai muuttaa tuloksen samalla syötöllä kuin pelaajat, ja kiistan syy näkyy. Täysi kiistakeskus (alkuperäinen lähetys, historia) tulee vaiheessa 15.
- Tuloksen asetus- ja muutosikkunassa näkyvät molempien joukkueiden kapteenit ja puhelinnumerot (soitettava linkki), jotta admin voi selvittää epäselvän tuloksen (2026-11-01). Tiedot ovat vain adminin rajapinnassa.
- Tasatilanteiden ratkaisu (`needs_admin_decision`)
- Audit-loki ja tilastot

---

## 11. Turvallisuus ja luotettavuus (tiivistelmä)

- HTTPS, turvalliset evästeet/tokenit, palvelinpuolen oikeustarkistus kaikissa mutaatioissa
- Rate limiting PIN-kirjautumiselle ja tulosten lähetykselle
- Syötteiden validointi (tulokset, tuonti)
- Idempotentit kirjoitukset, transaktiot, optimistinen lukitus
- Append-only audit
- Tuotannossa avoin rekisteröityminen ja demotilit pois päältä. Adminit luodaan käsin.
- Vaiheen deaktivointi ei saa nollata tuloksia huomaamatta: estetään tai vaaditaan erillinen vahvistus, ja toimenpide kirjataan audit-lokiin. (Päätetty 2026-10-17, Bracket nollaa ne oletuksena.)
- Automaattiset PostgreSQL-varmuuskopiot ja palautustesti ennen tuotantoa
- Erilliset staging- ja tuotantoasetukset
- AGPL-3.0: lähdekoodi tarjotaan käyttäjille, dokumentoitava ennen tuotantoa (ei oikeudellinen neuvo)

---

## 12. Hyväksymistestit (lisäykset aiempaan)

Sääntöihin liittyvät testit:
- Pelitulos: summa, negatiiviset arvot, tasapeli, voittajan laskenta
- Sarjapisteet 2/1/0
- Sijoitus: kaksi joukkuetta tasan (keskinäinen ottelu ratkaisee), keskinäinen peli tasan (OKA ratkaisee), kolme joukkuetta tasan (OKA), OKA tasan (admin-päätös vaaditaan, pudotuspelien muodostus estetty)
- Epätasaiset lohkot (esim. 7 + 6)
- Pudotuspelin tasapeli: pikauusinta (1/0), finaalin kolmas erä, finaalin tasapeli kolmannen erän jälkeen (uusi erä)
- Aikataulu: kentän ketjutus, lohko–pudotus-tauko, kierrostauko, aikataulun siirto, "TBA" ilman kenttää
- Seedaustilat: jokainen vaihtoehto, samasta lohkosta tulleiden välttäminen
- Kolme samanaikaista turnausta, samanaikaiset tulokset
- Luvaton mutaatio epäonnistuu, duplikaattilähetys on turvallinen, audit täydellinen

---

## 13. Avoimet päätökset (yhteenveto)

1. Ohitetaanko turnausvalinta, kun käynnissä on vain yksi turnaus?
2. Tarkka alaraja erän pisteille ja varoitusrajat.
3. Aikaraja tai automaattinen vahvistus, jos vierasjoukkue ei vahvista.
4. ~~Kahden joukkueen jäännöstasatilanne OKA:n jälkeen.~~ Ratkaistu 2026-11-01: ensin keskinäinen ottelu, sitten admin-päätös (kohta 6).
5. Lohkojen välinen vertailu eri kokoisten lohkojen välillä (sarjapisteet eivät ole vertailukelpoisia).
6. Seedauksen tarkat säännöt ja etenevien jako epätasaisille lohkoille. (Byet: päätetty, ei tueta ensimmäisessä versiossa, ks. kohta 7.)
7. ~~Admin-tunnusten määrä ja tunnistautumistapa.~~ Ratkaistu 2026-10-17: yksi yhteinen tunnus, ei 2FA:ta (kohta 1.1).
8. ~~CSV-skeeman lopullinen muoto.~~ Ratkaistu 2026-11-01: sarakkeiden yhdistäminen, tallennettavat kentät ja ilmoittautumistapa (kohta 9).
9. ~~Bracket-julkaisun tarkka versio tai commit sekä upstream-analyysin tulokset.~~ Ratkaistu: commit `d3885edc`, analyysi tiedostossa `upstream-analysis.md`.
10. Azure-konttialusta ja AGPL-3.0-käytäntö.
