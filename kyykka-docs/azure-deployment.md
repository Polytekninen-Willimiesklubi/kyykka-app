# kyykka.app – Azure-hostauksen tiedot

**Kenelle:** kerhon Azure-ympäristön ylläpitäjälle
**Täyttäjä:** Jesse Mäkelä **Päivämäärä:** 18.10.2026 (osittain täytetty)

> **Tila 17.11.2026: käytössä.** Ympäristö on Norway Eastissa, ja kaikki kohdan 7 vaiheet on tehty. Tuotanto: https://kyykka.app (myös www), staging: https://staging.kyykka.app. Merge `main`-haaraan päivittää stagingin automaattisesti. **Miksi Norway East:** Sweden Centralissa PostgreSQL-palvelin ei syntynyt (`SkuNotAvailable`), ja Microsoftin tuki vahvisti tiketissä 2610310050000399, että alueelta puuttui Burstable-kapasiteetti. Kyse ei ollut tilauksen rajoituksesta. Vanha ympäristö poistettiin, eikä siinä ollut dataa. Tilaus on tyyppiä "Azure Plan", joten resursseista voi syntyä laskutettavia kuluja, jos krediitti loppuu.

## Mistä on kyse

Rakennamme kyykkä-turnausten hallintasovellusta osoitteeseen **kyykka.app**. Sovellus pohjautuu avoimen lähdekoodin Bracket-turnausjärjestelmään, ja se ajetaan Microsoftin nonprofit-ohjelman kautta saadussa Azuressa.

Suunniteltu rakenne:

```
Selain → https://kyykka.app → Azure Container Apps (sovellus) → Azure Database for PostgreSQL
```

Tarvitsemme alla olevat tiedot, jotta voimme suunnitella asennuksen ja mitoittaa sen nonprofit-krediitin sisään. Täytä mitä tiedät. Jätä tyhjäksi tai kirjoita "en tiedä", jos et ole varma, niin selvitetään yhdessä.

**Älä kirjoita tähän tiedostoon salasanoja, avaimia tai muita salaisuuksia.** Tiedosto on julkisessa repossa.

---

## 1. Tilaus ja krediitit

| Kysymys | Vastaus |
|---|---|
| Onko Azure-tilaus jo aktivoitu? (kyllä / ei) | Kyllä. Nonprofit-krediitti uusittu 18.10.2026. |
| Tilauksen nimi ja tyyppi (esim. "Microsoft Azure Sponsorship") | "Azure subscription 1", plan "Azure Plan" (laskutettava tilaus, krediitti hyvityksenä). Tarkistettava: näkyykö 2 000 USD krediittinä laskutuksessa. |
| Paljonko krediittiä on vuodessa? | 2 000 USD |
| Paljonko siitä on jo käytetty muihin palveluihin? | |
| Milloin krediitti vanhenee tai uusitaan? | Voimassa 18.10.2026–18.10.2027. Uusittava ennen 18.10.2027. |
| Kuka vastaa uusimisesta? | Jesse Mäkelä (uusi krediitin 18.10.2026) |
| Mitä tilaukselle tapahtuu, kun krediitti loppuu? (pysähtyykö, siirtyykö maksulliseksi?) | Tarkistettava. "Azure Plan" -tilauksella käyttö todennäköisesti laskutetaan krediitin jälkeen tilauksen maksutavalta. |

**Miksi kysymme:** jos krediitti loppuu tai unohtuu uusia, sovellus voi pysähtyä kesken turnauskauden.

## 2. Käyttöoikeudet ja omistajuus

| Kysymys | Vastaus |
|---|---|
| Kenen tunnuksilla tilaus on nyt? | Jesse Mäkelä (Owner) |
| Ketkä muut voivat hallita tilausta? (nimet ja roolit) | Kaksi ylläpitäjää yhteensä |
| Ovatko tunnukset kerhon tunnuksia vai henkilökohtaisia? | Kerhon tenantin tunnuksia (`@powiry.onmicrosoft.com`) |
| Saako kehittäjä (Jesse Mäkelä) oikeudet omaan resurssiryhmään? Mikä rooli? (ehdotus: Contributor vain kyykka-resurssiryhmiin) | |

**Miksi kysymme:** kerhon vastuuhenkilöt vaihtuvat. Tilauksella pitää olla vähintään kaksi kerhon ylläpitäjää, jotta pääsy ei katkea, kun joku lähtee.

## 3. Microsoft 365 ja Entra ID

| Kysymys | Vastaus |
|---|---|
| Onko kerholla Microsoft 365 nonprofit -tilaus? | |
| Mikä on Entra ID -tenantin nimi tai domain? (esim. `kerho.onmicrosoft.com`) | `powiry.onmicrosoft.com` |
| Saako sovelluksen admin-kirjautumisen tehdä kerhon Microsoft-tunnuksilla? (kyllä / ei / ei tiedä) | |
| Onko käytössä kaksivaiheinen tunnistautuminen? | Kyllä |
| Saako Entra ID:hen luoda sovellusrekisteröinnin (App registration) GitHubista tehtävää automaattista julkaisua varten? | |

**Miksi kysymme:** turnausten ylläpitäjät voisivat kirjautua kerhon Microsoft-tunnuksilla, ja julkaisut voidaan tehdä GitHubista ilman tallennettuja salasanoja.

## 4. Domain kyykka.app

| Kysymys | Vastaus |
|---|---|
| Missä kyykka.app on rekisteröity? (palveluntarjoaja) | Namecheap |
| Kuka hallitsee DNS-asetuksia? | |
| Onko domainilla jo muita käyttöjä? (sähköposti, muut sivut) | Ei ole (31.10.2026) |
| Milloin domain pitää uusia? | |

**Miksi kysymme:** domain pitää ohjata Azureen DNS-tietueilla, ja Azure hoitaa HTTPS-sertifikaatin. Olemassa olevat käytöt, kuten sähköposti, eivät saa rikkoutua.

## 5. Alue, rajoitukset ja käytännöt

| Kysymys | Vastaus |
|---|---|
| Toivottu Azure-alue (ehdotus: Sweden Central tai North Europe, lähellä Suomea) | Norway East (päätetty 17.11.2026). Alun perin Sweden Central, mutta siellä ei ollut PostgreSQL:n Burstable-kapasiteettia. |
| Onko tilauksessa käytäntöjä (Azure Policy), jotka rajoittavat palveluita tai alueita? | Ei löytynyt |
| Onko tilauksessa jo resursseja, joihin ei saa koskea? | |
| Onko kuukausibudjetille yläraja? | Ei erillistä. Sovellusta käytetään 3–5 kertaa vuodessa, joten kulut pidetään minimissä (sovellus skaalautuu nollaan). Budjettihälytys asetetaan silti virheiden varalta. |
| Kenelle budjettihälytykset lähetetään? (sähköposti) | Kerhon ylläpitäjälle. Osoite annetaan deployssa `ALERT_EMAIL`-muuttujana, eikä sitä tallenneta repoon. Raja 30 USD/kk. |

## 6. Hyväksyntä

Sovellusta varten luotaisiin seuraavat resurssit staging- ja tuotantoympäristölle. Kaikki tulevat pienimmille riittäville tasoille. Kustannusten vuoksi molemmat ympäristöt käyttävät yhtä PostgreSQL-palvelinta, jossa on erillinen tietokanta ja käyttäjä kummallekin (päätetty 31.10.2026):

- Azure Container Apps (sovellus)
- Azure Database for PostgreSQL Flexible Server (tietokanta, automaattiset varmuuskopiot)
- Azure Key Vault (salaisuudet)
- Azure Files tai Blob Storage (ladatut tiedostot, esim. logot)
- Log Analytics / Application Insights (lokit ja valvonta)

Mitään ei luoda ilman ylläpitäjän hyväksyntää. Kustannusarvio tehdään Azuren hintalaskurilla, kun alue ja tasot on sovittu.

| | Vastaus |
|---|---|
| Hyväksytkö yllä olevan suunnitelman periaatteessa? (kyllä / ei / kysymyksiä) | Kyllä (31.10.2026) |
| Kommentit tai huolenaiheet | |

## 7. Toteutus

Infra on koodina hakemistossa `infra/`, ja se ajetaan skriptillä `infra/deploy.sh`. Kaikki resurssit ovat Norway Eastissa resurssiryhmässä `rg-kyykka`.

| Resurssi | Nimi | Huom. |
|---|---|---|
| Container Apps -ympäristö | `cae-kyykka` | Consumption, oma VNet (`vnet-kyykka`) |
| Sovellukset | `kyykka-staging`, `kyykka-prod` | skaalautuvat nollaan, enintään 1 instanssi |
| Tietokantaroolien luonti | `job-kyykka-dbinit` | käsin käynnistettävä Container Apps -job |
| PostgreSQL 18 | `psql-kyykka-<tunniste>` | B1ms, 32 GB, varmuuskopiot 7 vrk, ei julkista osoitetta |
| Tietokannat ja roolit | `kyykka_staging`, `kyykka_prod` | kumpikin rooli pääsee vain omaan kantaansa |
| Key Vault | `kv-kyykka-<tunniste>` | kaikki salasanat ja yhteysmerkkijonot |
| Container Registry | `acrkyykka<tunniste>` | Basic |
| Tiedostot | `stkyykka<tunniste>`, jaot `static-staging`, `static-prod` | logot (`/app/static`) |
| Lokit | `log-kyykka` | säilytys 30 vrk, päiväkatto 0,5 GB |
| Identiteetit | `id-kyykka-app`, `id-kyykka-github` | sovellus lukee salaisuudet; GitHub Actions (OIDC, vain `main`) päivittää sovellukset |
| Budjetti | `budget-kyykka` | 30 USD/kk, hälytykset 50 %, 90 % ja ennuste 100 % |

**Salaisuudet** luodaan ensimmäisellä ajolla satunnaisina, ja myöhemmät ajot lukevat ne Key Vaultista, joten uudelleenajo ei vaihda niitä. Admin-salasanan saa näin (`prod` tai `staging`):

```bash
az keyvault secret show --vault-name <kv-nimi> --name prod-admin-password --query value -o tsv
```

**Admin-salasanan vaihto** (tuotanto; stagingissa `staging-admin-password` ja `kyykka-staging`). Itse asetettu salasana säilyy myös `infra/deploy.sh`-ajoissa. Aja komennot kolmessa osassa, koska toinen kysyy salasanaa:

```bash
KV=$(az keyvault list -g rg-kyykka --query "[0].name" -o tsv)
```

```bash
read -rsp "Uusi salasana: " PW; echo
```

```bash
az keyvault secret set --vault-name "$KV" --name prod-admin-password --value "$PW" -o none && echo "Tallennettu"; unset PW
```

Pelkkä uudelleenkäynnistys ei riitä, koska Container Apps pitää salaisuudesta välimuistissa olevaa kopiota (todettu 30.12.2026). Pakota uuden arvon haku ja käynnistä uudelleen:

```bash
KVURL=$(az keyvault list -g rg-kyykka --query "[0].properties.vaultUri" -o tsv)
ID=$(az identity show -g rg-kyykka -n id-kyykka-app --query id -o tsv)
az containerapp secret set -g rg-kyykka -n kyykka-prod --secrets "admin-password=keyvaultref:${KVURL}secrets/prod-admin-password,identityref:$ID" -o none
REV=$(az containerapp revision list -g rg-kyykka -n kyykka-prod --query "[?properties.active].name | [0]" -o tsv)
az containerapp revision restart -g rg-kyykka -n kyykka-prod --revision "$REV"
```

Sovelluksen asetuksista vaihdettu salasana ei säily: käynnistys palauttaa Key Vaultin salasanan.

**Ensimmäinen käyttöönotto:**

1. `ALERT_EMAIL=... DEPLOY_APPS=false infra/deploy.sh` luo kaiken paitsi sovellukset.
2. Ajetaan tietokantaroolit: `az containerapp job start -g rg-kyykka -n job-kyykka-dbinit` (tila: `az containerapp job execution list`).
3. Buildataan ja pushataan ensimmäinen image: `az acr login -n <acr>`, `docker build -t <acr>.azurecr.io/kyykka-app:<commit> .`, `docker push ...`.
4. `ALERT_EMAIL=... IMAGE=<acr>.azurecr.io/kyykka-app:<commit> infra/deploy.sh` luo sovellukset.
5. GitHubin repo-muuttujat (Settings → Secrets and variables → Actions → Variables): `AZURE_CLIENT_ID` (deployn tuloste `githubClientId`), `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `ACR_NAME` (`registryName`). Nämä eivät ole salaisuuksia.
6. Domainit: Namecheapiin `A @ → environmentStaticIp`, `TXT asuid → environmentDomainVerificationId`, `CNAME staging → stagingFqdn` ja `TXT asuid.staging → environmentDomainVerificationId`. Sen jälkeen `az containerapp hostname add` ja `az containerapp hostname bind` kummallekin sovellukselle. Azure hoitaa sertifikaatit.
7. Stagingin suojaus (päätetty 17.11.2026): ei erillistä kirjautumista, koska jäsenten tunnukset ovat Googlella eikä stagingissa ole oikeaa dataa. Stagingissa on `TEST_ENVIRONMENT=true`: hakukoneet eivät indeksoi sitä (`X-Robots-Tag: noindex`), ja jokaisen sivun alareunassa on oranssi "Testiympäristö"-palkki. Admin-puoli on suojattu omalla salasanallaan (`staging-admin-password`).

**Tavallinen käyttö:**

- Merge `main`-haaraan päivittää stagingin automaattisesti (`.github/workflows/deploy-staging.yml`).
- Tuotantoon: Actions → "deploy production" → Run workflow, vahvistukseksi `tuotantoon`. Tuotantoon menee sama image, joka on testattu stagingissa.
- Infran muutokset: `ALERT_EMAIL=... infra/deploy.sh`. Skripti säilyttää käytössä olevat imaget ja domainit.
- **Turnauksen ajaksi päälle:** Actions → "tuotanto päälle tai pois" → Run workflow → `päälle`, hyvissä ajoin ennen kuin joukkueet alkavat käyttää sivua. Turnauksen jälkeen sama `pois`. Pois päältä sivu toimii edelleen, mutta ensimmäinen avaus odottaa käynnistymistä (mitattu 27 s, 29.12.2026). Päällä oleva instanssi maksaa, joten muista sammuttaa. Tietokanta on päällä koko ajan, eikä nappi vaikuta sen hintaan.

---

Kysymykset: Jesse Mäkelä
