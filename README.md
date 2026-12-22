# Informacioni sistem planinarskog društva

**Predmet:** Razvoj softvera, akademska 2026/2027. godina  
**Student:** Aleksa Stefanovski, 21/806  
**Način rada:** individualno, uz pomoć AI alata u razvoju.

## Opis i cilj projekta

Aplikacija je namenjena planinarskom društvu i omogućava organizovanje izleta, prijavljivanje članova, evidenciju uplata i obradu otkazivanja. Cilj je da se organizatoru olakša upravljanje izletima i prijavama, a članovima omogući pregled izleta i prijavljivanje na jednom mestu.

## Funkcionalnosti

### Član

- Registracija, prijavljivanje i odjavljivanje.
- Pregled objavljenih izleta, pretraga po nazivu, filtriranje po težini rute i sortiranje po datumu.
- Pregled detalja izleta, vodiča, cene i slobodnih mesta.
- Pojedinačno i grupno prijavljivanje na izlet.
- Simulacija plaćanja punog iznosa prijave.
- Pregled sopstvenih prijava, statusa plaćanja, refundacije i datuma otkazivanja, uz pretragu, filtriranje i sortiranje.
- Otkazivanje prijave uz povraćaj novca kada su ispunjeni poslovni uslovi.

### Organizator

- Prijavljivanje putem unapred kreiranog demonstracionog naloga.
- Kreiranje, pregled, izmena i poslovno dozvoljeno brisanje izleta.
- Dodeljivanje vodiča, objavljivanje i otkazivanje izleta.
- Pretraga izleta po nazivu, filtriranje po statusu i sortiranje po datumu.
- Automatsko otkazivanje aktivnih prijava i simulacija refundacije pri otkazivanju izleta.
- Pregled operativnih i finansijskih izveštaja i popunjenosti izleta.

CRUD operacije realizovane su nad izletima. Fizičko brisanje je dozvoljeno samo za izlet u pripremi bez povezanih prijava, dok se objavljeni izlet otkazuje promenom statusa, radi očuvanja istorije.

## Tehnologije

| Tehnologija | Namena |
| --- | --- |
| Python 3.13 | Programski jezik (verzija korišćena pri razvoju) |
| Flask | Serverska logika, rute, obrada zahteva i sesije |
| Flask-SQLAlchemy i SQLAlchemy ORM | Definisanje modela, upiti i rad sa relacionom bazom |
| SQLite | Trajno čuvanje podataka |
| HTML, CSS i Jinja2 | Šabloni, forme i korisnički interfejs |
| Flask-WTF | CSRF zaštita formi |
| Git i GitHub | Verzije projekta i istorija razvoja |

## Instalacija i pokretanje

Za pokretanje su potrebni Python 3.13 i pip. Git je potreban ako se projekat preuzima kloniranjem repozitorijuma.

### 1. Preuzimanje projekta

Klonirati repozitorijum sa GitHub-a ili izabrati **Code → Download ZIP** i raspakovati arhivu. U terminalu ili VS Code-u otvoriti korenski direktorijum projekta, u kome se nalaze `app.py` i `requirements.txt`.

### 2. Kreiranje virtuelnog okruženja i instalacija zavisnosti

U Windows PowerShell terminalu izvršiti:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Komande koriste Python iz virtuelnog okruženja direktno, pa nije potrebna promena PowerShell pravila za aktiviranje skripti.

Ukoliko se želi aktivirati okruženje, može se koristiti:

```powershell
.\.venv\Scripts\Activate.ps1
```

### 3. Baza podataka i početni podaci

Repozitorijum sadrži već pripremljenu SQLite bazu:

`instance/planinarsko_drustvo.db`

Baza sadrži početne uloge, statuse, vodiče, demonstracione korisnike, izlete, prijave, učesnike i uplate. Nije potrebno ručno kreirati tabele, unositi početne podatke ili praviti nalog organizatora putem terminala. Fajl baze treba zadržati na navedenoj putanji.

Promene koje se izvrše u aplikaciji čuvaju se u lokalnoj kopiji baze i ostaju sačuvane nakon ponovnog pokretanja. Za vraćanje početnog demonstracionog stanja može se koristiti originalni fajl baze iz repozitorijuma.

### 4. Pokretanje aplikacije

U korenskom direktorijumu izvršiti:

```powershell
.\.venv\Scripts\python.exe app.py
```

Ako je virtuelno okruženje već aktivirano, dovoljno je:

```powershell
python app.py
```

Aplikaciju otvoriti u veb pregledaču na adresi [http://127.0.0.1:5000](http://127.0.0.1:5000).

Za zaustavljanje servera pritisnuti Ctrl+C u terminalu.

### 5. Demonstracioni nalozi

| Uloga | Email | Demonstraciona lozinka |
| --- | --- | --- |
| Organizator | organizator@gmail.com | admin123 |
| Član | clan@example.com | clan123 |

Novi članski nalog može se napraviti i preko forme za registraciju. Navedene pristupne vrednosti namenjene su isključivo lokalnoj studentskoj demonstraciji; nisu produkcioni nalozi.

## Povezanost procesa sa modelom i aplikacijom

| Poslovni proces | Ekrani i funkcionalnosti | Glavne tabele |
| --- | --- | --- |
| Upravljanje korisničkim nalozima | Registracija i prijavljivanje, provera uloge | Korisnik, Uloga |
| Upravljanje izletima | Kreiranje, izmena, objavljivanje, pregled, brisanje i otkazivanje | Izlet, Status_izleta, Vodic, Vodic_izlet |
| Prijavljivanje na izlet | Izbor broja učesnika, unos podataka, pregled prijava | Prijava, Status_prijave, Ucesnik, Prijava_ucesnik, Izlet |
| Finansijske transakcije | Simulacija plaćanja i refundacije | Uplata, Status_uplate, Status_ref, Prijava |
| Izveštavanje | Operativni i finansijski pokazatelji, popunjenost izleta | Izlet, Prijava, Uplata i pripadajuće statusne tabele |

Aplikacija koristi svih 13 tabela iz prikazanog ER modela. Strani ključ uloge u klasi `Korisnik` nazvan je `id_uloge`, dok je na prvobitnom dijagramu označen kao `uloga_id`; značenje veze je isto. Veza vodiča i izleta realizovana je preko spojne tabele `Vodic_izlet`, pri čemu se u aplikaciji svakom izletu dodeljuje jedan vodič.

## Obim i poznata ograničenja

Realizovan je zaokružen poslovni tok od kreiranja i objavljivanja izleta do prijavljivanja, plaćanja i eventualnog otkazivanja sa refundacijom. Kao dodatne funkcionalnosti realizovani su kombinovani filteri i izveštaji.

Finansijska služba iz dijagrama procesa predstavlja simulirani deo sistema. Aplikacija nije povezana sa stvarnom bankom niti procesorom plaćanja, ne čuva podatke kartica i ne izvršava stvarne transakcije. Rezultati plaćanja, otkazivanja i refundacije prikazuju se u aplikaciji; nema automatskog slanja email obaveštenja. Za demonstraciju su unapred kreirani organizator i vodiči, bez posebnog modula za njihovu administraciju.

Slobodna mesta računaju se na osnovu potvrđenih prijava, tako da prijave na čekanju plaćanja ne rezervišu kapacitet. Izveštaji računaju potvrđene učesnike prema statusu prijave i uključuju i realizovane izlete. Aplikacija je namenjena lokalnoj demonstraciji, a ne produkcionom radu ili velikom broju istovremenih zahteva.

## Struktura projekta

```text
razvoj-projekat/
├── app.py                          # Konfiguracija, rute i poslovna logika
├── models.py                       # SQLAlchemy modeli i veze
├── requirements.txt                # Zavisnosti
├── templates/                      # HTML i Jinja2 šabloni
├── static/                         # CSS i slike
├── instance/
│   └── planinarsko_drustvo.db       # Popunjena demonstraciona baza
├── docs/                           # Projektna dokumentacija i dijagrami
├── AGENTS.md                       # Instrukcije korišćene tokom razvoja
└── README.md
```

## Dokumentacija i provere

Dodatni opis sistema, poslovna pravila, modeli i evidencija provera nalaze se u folderu `docs/`. Tokom razvoja korišćene su ručne provere kroz aplikaciju i pojedinačne automatizovane provere u privremenim testnim okruženjima. Zaseban AI statement opisuje korišćenje AI pomoći pri izradi projekta.

## Izvori

Projektni zahtevi i način realizacije zasnovani su na nastavnim materijalima iz predmeta Razvoj softvera i sopstvenom poslovnom modelu planinarskog društva. Početna fotografija aplikacije generisana je AI alatom i predstavlja ilustrativni planinski pejzaž.
