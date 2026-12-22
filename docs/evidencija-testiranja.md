# Evidencija testiranja

| Oznaka | Provera | Očekivani rezultat | Stvarni rezultat i status |
| --- | --- | --- | --- |
| T01 | Registracija novog člana, prijava i odjava | Nalog je kreiran, prijava i odjava rade | Uspešno |
| T02 | Registracija postojećim emailom i prijava pogrešnom lozinkom | Zahtevi su odbijeni | Uspešno |
| T03 | Član otvara organizatorsku stranicu | Pristup je odbijen (403) | Uspešno |
| T04 | Kreiranje izleta, promena vodiča i objavljivanje | Izlet je sačuvan sa odgovarajućim vodičem i statusom | Uspešno |
| T05 | Pretraga i filtriranje postojećih prijava | Prikazuju se samo odgovarajući rezultati | Uspešno |
| T06 | Prijava i plaćanje za dva učesnika na izletu sa 10 mesta i cenom 2.000 RSD | Uplata je 4.000 RSD, prijava potvrđena, ostaje 8 mesta | Uspešno |
| T07 | Otkazivanje plaćene prijave najmanje 14 dana pre izleta | Prijava je otkazana i novac refundiran | Uspešno |
| T08 | Organizator otkazuje izlet sa aktivnim prijavama | Prijave su otkazane, uspešne uplate refundirane | Uspešno |
| T09 | Pregled popunjenosti izleta iz testa T06 pre i posle otkazivanja | Popunjenost se menja sa 20% na 0% | Uspešno |
| T10 | Provera veza i podataka u pripremljenoj demonstracionoj bazi | Nema neispravnih stranih ključeva | Uspešno pri početnoj pripremi baze |
| T11 | Otvaranje forme za izmenu posle dorade dizajna | Forma prikazuje postojeće podatke | Greška u Jinja šablonu je ispravljena; ponovna provera uspešna |

## Dodatni granični slučajevi

| Provera | Očekivani rezultat |
| --- | --- |
| Neispravan broj učesnika (0 ili više od slobodnih mesta) | Prijava je odbijena |
| Otkazivanje tačno 14 ili 13 dana pre izleta | Za 14 dana refundacija postoji, za 13 ne |
| Kreiranje izleta sa datumom u prošlosti, cenom 0 ili kapacitetom 0 | Unos je odbijen |
| Promena cene objavljenog izleta | Izmena cene nije dozvoljena |
| Brisanje izleta u pripremi bez prijava ili objavljenog izleta | Prvo je dozvoljeno, drugo nije |
| Ponovno plaćanje ili otkazivanje prijave | Radnja je odbijena |

Pojedinačni rezultati ovih dodatnih slučajeva nisu zasebno evidentirani. Kod ručnih provera stanje baze nije uvek proveravano direktnim upitom.
