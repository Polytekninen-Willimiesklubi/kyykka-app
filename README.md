# kyykka.app

Kyykkä-turnausten hallintajärjestelmä, jota ylläpitää Polytekninen Willimiesklubi. Käytössä osoitteessa
[kyykka.app](https://kyykka.app).

## Mitä sillä tehdään

**Joukkueet** (puhelimella, ilman käyttäjätilejä):

- valitsevat sarjan ja kirjautuvat joukkueen PIN-koodilla
- näkevät omat pelinsä
- kirjaavat tuloksen, jonka vastustaja vahvistaa tai kiistää

**Järjestäjät**:

- luovat turnaukset ja tuovat joukkueet CSV-tiedostosta tai taulukosta
- ratkaisevat kiistat ja tasatilanteet
- näkevät tulosten muutoshistorian

**Kaikille** on julkinen tulostaulu, jossa näkyvät lohkot, sarjataulukot ja pudotuspelit.

## Dokumentaatio

- [Tekninen määrittely](kyykka-docs/kyykka-technical-spec.md): säännöt ja toiminta
- [Azure-hostaus](kyykka-docs/azure-deployment.md): ympäristöt ja julkaisu
- [Muutokset Bracketin koodiin](kyykka-docs/upstream-changes.md)
- [CLAUDE.md](CLAUDE.md): paikallinen käynnistys, testit ja työskentelytavat

## Tekniikka

Backend on Python ja FastAPI, frontend React, Vite ja Mantine, tietokanta PostgreSQL. Tuotanto pyörii
kontteina Azuressa.

## Alkuperä ja lisenssi

Tämä projekti pohjautuu [evroon/bracket](https://github.com/evroon/bracket)-projektiin
(commit [`d3885edc`](https://github.com/evroon/bracket/commit/d3885edc), 16.10.2026), jonka ovat tehneet
Erik Vroon ja [muut Bracketin tekijät](https://github.com/evroon/bracket/graphs/contributors).
Polytekninen Willimiesklubi on muokannut koodia vuodesta 2026 alkaen. Tämä on itsenäinen fork, eikä se ole
Bracketin alkuperäisen tekijän ylläpitämä.

Koko projekti on lisensoitu [AGPL-3.0](LICENSE):lla.

Lähdekoodi: https://github.com/Polytekninen-Willimiesklubi/kyykka-app
