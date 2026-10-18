# kyykka.app – Azure-hostauksen tiedot

**Kenelle:** kerhon Azure-ympäristön ylläpitäjälle
**Täyttäjä:** Jesse Mäkelä **Päivämäärä:** 18.10.2026 (osittain täytetty)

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
| Onko Azure-tilaus jo aktivoitu? (kyllä / ei) | Nonprofit-krediitti uusittu 18.10.2026. Tilauksen tila tarkistetaan vielä portaalista. |
| Tilauksen nimi ja tyyppi (esim. "Microsoft Azure Sponsorship") | |
| Paljonko krediittiä on vuodessa? | 2 000 USD |
| Paljonko siitä on jo käytetty muihin palveluihin? | |
| Milloin krediitti vanhenee tai uusitaan? | Voimassa 18.10.2026–18.10.2027. Uusittava ennen 18.10.2027. |
| Kuka vastaa uusimisesta? | Jesse Mäkelä (uusi krediitin 18.10.2026) |
| Mitä tilaukselle tapahtuu, kun krediitti loppuu? (pysähtyykö, siirtyykö maksulliseksi?) | |

**Miksi kysymme:** jos krediitti loppuu tai unohtuu uusia, sovellus voi pysähtyä kesken turnauskauden.

## 2. Käyttöoikeudet ja omistajuus

| Kysymys | Vastaus |
|---|---|
| Kenen tunnuksilla tilaus on nyt? | |
| Ketkä muut voivat hallita tilausta? (nimet ja roolit) | |
| Ovatko tunnukset kerhon tunnuksia vai henkilökohtaisia? | |
| Saako kehittäjä (Jesse Mäkelä) oikeudet omaan resurssiryhmään? Mikä rooli? (ehdotus: Contributor vain kyykka-resurssiryhmiin) | |

**Miksi kysymme:** kerhon vastuuhenkilöt vaihtuvat. Tilauksella pitää olla vähintään kaksi kerhon ylläpitäjää, jotta pääsy ei katkea, kun joku lähtee.

## 3. Microsoft 365 ja Entra ID

| Kysymys | Vastaus |
|---|---|
| Onko kerholla Microsoft 365 nonprofit -tilaus? | |
| Mikä on Entra ID -tenantin nimi tai domain? (esim. `kerho.onmicrosoft.com`) | `powiry.onmicrosoft.com` |
| Saako sovelluksen admin-kirjautumisen tehdä kerhon Microsoft-tunnuksilla? (kyllä / ei / ei tiedä) | |
| Onko käytössä kaksivaiheinen tunnistautuminen? | |
| Saako Entra ID:hen luoda sovellusrekisteröinnin (App registration) GitHubista tehtävää automaattista julkaisua varten? | |

**Miksi kysymme:** turnausten ylläpitäjät voisivat kirjautua kerhon Microsoft-tunnuksilla, ja julkaisut voidaan tehdä GitHubista ilman tallennettuja salasanoja.

## 4. Domain kyykka.app

| Kysymys | Vastaus |
|---|---|
| Missä kyykka.app on rekisteröity? (palveluntarjoaja) | |
| Kuka hallitsee DNS-asetuksia? | |
| Onko domainilla jo muita käyttöjä? (sähköposti, muut sivut) | |
| Milloin domain pitää uusia? | |

**Miksi kysymme:** domain pitää ohjata Azureen DNS-tietueilla, ja Azure hoitaa HTTPS-sertifikaatin. Olemassa olevat käytöt, kuten sähköposti, eivät saa rikkoutua.

## 5. Alue, rajoitukset ja käytännöt

| Kysymys | Vastaus |
|---|---|
| Toivottu Azure-alue (ehdotus: Sweden Central tai North Europe, lähellä Suomea) | |
| Onko tilauksessa käytäntöjä (Azure Policy), jotka rajoittavat palveluita tai alueita? | |
| Onko tilauksessa jo resursseja, joihin ei saa koskea? | |
| Onko kuukausibudjetille yläraja? | |
| Kenelle budjettihälytykset lähetetään? (sähköposti) | |

## 6. Hyväksyntä

Sovellusta varten luotaisiin seuraavat resurssit erikseen staging- ja tuotantoympäristölle. Kaikki tulevat omiin resurssiryhmiinsä ja pienimmille riittäville tasoille:

- Azure Container Apps (sovellus)
- Azure Database for PostgreSQL Flexible Server (tietokanta, automaattiset varmuuskopiot)
- Azure Key Vault (salaisuudet)
- Azure Files tai Blob Storage (ladatut tiedostot, esim. logot)
- Log Analytics / Application Insights (lokit ja valvonta)

Mitään ei luoda ilman ylläpitäjän hyväksyntää. Kustannusarvio tehdään Azuren hintalaskurilla, kun alue ja tasot on sovittu.

| | Vastaus |
|---|---|
| Hyväksytkö yllä olevan suunnitelman periaatteessa? (kyllä / ei / kysymyksiä) | |
| Kommentit tai huolenaiheet | |

---

Kysymykset: Jesse Mäkelä
