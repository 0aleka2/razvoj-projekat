# Informacioni sistem planinarskog društva

## 1. Opis sistema

Aplikacija je namenjena upravljanju izletima planinarskog društva. Omogućava organizatorima kreiranje i upravljanje izletima, a članovima pregled dostupnih izleta, prijavljivanje i plaćanje.

## 2. Korisnici sistema

**Organizator**
- Prijavljivanje na sistem.
- Kreiranje i objavljivanje izleta.
- Pregled i ažuriranje izleta.
- Brisanje izleta kada je to poslovno dozvoljeno.
- Pregled prijava članova.

**Član**
- Registracija i prijavljivanje na sistem.
- Pregled i pretraga dostupnih izleta.
- Pojedinačno i grupno prijavljivanje na izlet.
- Simulacija kartičnog plaćanja.
- Pregled statusa prijave.

## 3. Osnovni poslovni tok

1. Organizator kreira i objavljuje izlet.
2. Član pregleda dostupne izlete.
3. Član kreira prijavu za izabrani izlet.
4. Sistem proverava raspoloživost mesta i obračunava cenu.
5. Član izvršava simulirano kartično plaćanje.
6. Nakon uspešne uplate punog iznosa, sistem potvrđuje prijavu.

## 4. Osnovna poslovna pravila

- Prijavljivanje je moguće samo na objavljene izlete.
- Broj prijavljenih učesnika ne sme premašiti kapacitet izleta.
- Cena izleta se ne menja nakon objavljivanja.
- Ukupna cena prijave izračunava se na osnovu cene po osobi i broja učesnika.
- Izlet se može fizički obrisati samo dok je u pripremi i nema prijava.

## 5. Tehnologije

- Python i Flask — serverska logika.
- HTML i Jinja2 — korisnički interfejs.
- SQLAlchemy — rad sa relacionom bazom.
- SQLite — baza podataka.
- Git i GitHub — praćenje razvoja i verzija aplikacije.

## 6. Obim prve verzije

Prva verzija obuhvata osnovni tok od kreiranja izleta do potvrđivanja prijave i plaćanja. Naprednije funkcionalnosti, poput refundacija, mogu se realizovati u kasnijim fazama.