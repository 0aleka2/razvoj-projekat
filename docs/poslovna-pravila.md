# Poslovna pravila

## Korisnici

- Uloge su Član (ID 1) i Organizator (ID 2). Registracijom nastaje članski nalog; organizatorski nalog je unapred pripremljen.
- Email korisničkog naloga je jedinstven; lozinka se čuva kao hash.
- Član ima pristup sopstvenim prijavama. Organizator može upravljati svim izletima, bez ograničenja vlasništva.

## Izleti

- Obavezni podaci su naziv, opis, težina rute, lokacija, datum, cena po osobi, kapacitet i jedan vodič.
- Dozvoljene težine su Laka, Umerena i Teška. Datum koji se unosi u formi ne sme biti u prošlosti, cena mora biti najmanje 1 RSD, a kapacitet pozitivan ceo broj.
- Statusi izleta su U pripremi, Objavljen, Otkazan i Realizovan. Novi izlet je u pripremi; članovi mogu pregledati i prijavljivati se na objavljene izlete.
- Cena se može menjati samo dok je izlet u pripremi. Kapacitet ne može biti manji od broja potvrđenih učesnika.
- Fizičko brisanje dozvoljeno je samo za izlet u pripremi bez povezanih prijava. Objavljen izlet može se otkazati.

## Prijave i plaćanje

- Član može prijaviti jednu ili više osoba, uključujući i osobe bez naloga. Za svakog učesnika unose se ime, prezime i email.
- Dozvoljeno je više prijava istog člana na isti izlet. Broj učesnika po prijavi mora biti pozitivan i ne sme premašiti broj slobodnih mesta.
- Statusi prijave su Na čekanju plaćanja, Prijavljen i Otkazan. Nova prijava čeka plaćanje i ne zauzima mesta.
- Slobodna mesta = kapacitet − broj učesnika potvrđenih prijava. Raspoloživost se ponovo proverava pre plaćanja.
- Ukupan iznos = cena po osobi × broj učesnika. Plaćanje je simulirano, u punom iznosu. Tek uspešna uplata potvrđuje prijavu.
- Ponovno plaćanje već potvrđene prijave nije dozvoljeno. Evidencija uplate sadrži iznos, datum i statuse uplate i refundacije.

## Otkazivanje i refundacija

- Član može otkazati svoju neotkazanu prijavu na objavljen izlet koji nije prošao. Otkazivanje se evidentira statusom i datumom.
- Za uspešno plaćenu prijavu koju član otkaže najmanje 14 dana pre izleta (uključujući tačno 14 dana) evidentira se puna refundacija. Pri otkazivanju manje od 14 dana pre izleta nema povraćaja.
- Otkazivanjem neplaćene prijave ne nastaje refundacija. Otkazivanjem potvrđene prijave oslobađaju se mesta.
- Kada organizator otkaže izlet, otkazuju se sve njegove aktivne prijave (na čekanju plaćanja ili potvrđene). Za uspešne uplate tih prijava evidentira se puna refundacija bez obzira na rok.
- Ranije otkazane prijave ne dobijaju naknadnu refundaciju zbog otkazivanja izleta od strane organizatora.
- Status uspešne uplate ostaje nepromenjen kada se novac refundira; povraćaj se evidentira zasebnim statusom refundacije.

## Izveštaji

- Potvrđene prijave i učesnici računaju se prema statusu Prijavljen, uključujući realizovane izlete.
- Ukupno naplaćeno je zbir uspešnih uplata; refundirano je zbir uspešnih uplata sa izvršenom refundacijom. Neto naplaćeno = naplaćeno − refundirano.
- Popunjenost izleta = broj potvrđenih učesnika / kapacitet × 100%.
