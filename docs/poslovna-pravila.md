# Poslovna pravila informacionog sistema planinarskog društva

## 1. Korisnici sistema
- Sistem razlikuje dve uloge: Član i Organizator.
- Član može da se registruje i prijavi na sistem.
- Nalog organizatora je unapred kreiran.
- Samo organizator ima pravo upravljanja izletima.

## 2. Upravljanje izletima
- Organizator kreira izlet sa nazivom, opisom, lokacijom, datumom održavanja, cenom po osobi i kapacitetom.
- Novi izlet ima status „U pripremi”.
- Nakon objavljivanja izlet postaje dostupan članovima za prijavljivanje.
- Cena izleta može se menjati samo dok je izlet u pripremi.
- Izlet se može obrisati samo ako je u pripremi i nema prijava.
- Objavljen izlet može se otkazati promenom statusa.

## 3. Prijavljivanje na izlet
- Samo prijavljeni član može kreirati prijavu.
- Prijavljivanje je dozvoljeno samo na objavljene izlete.
- Član može prijaviti jednu ili više osoba.
- Za svakog učesnika čuvaju se ime i prezime.
- Broj učesnika ne sme premašiti broj slobodnih mesta.
- Nova prijava dobija status „Na čekanju plaćanja”.

## 4. Plaćanje
- Ukupna cena prijave računa se množenjem cene izleta po osobi i broja učesnika.
- Plaćanje se simulira u aplikaciji, bez povezivanja sa stvarnom bankom.
- Svaka uplata ima iznos i status: „Na čekanju”, „Uspešna” ili „Neuspešna”.
- Kada zbir uspešnih uplata dostigne ukupnu cenu prijave, status prijave postaje „Prijavljen”.
- Neuspešna uplata ne povećava ukupan plaćeni iznos.

## 5. Otkazivanje i refundacija
- Član može otkazati svoju prijavu.
- Organizator može otkazati izlet.
- Pri otkazivanju izleta predviđen je povraćaj uspešno uplaćenog novca.
- Detaljna implementacija refundacija može biti deo kasnijeg proširenja aplikacije.