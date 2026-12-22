# Opis projekta

Aplikacija je namenjena planinarskom društvu. Organizator upravlja izletima, dok članovi mogu da pregledaju ponudu, prijave sebe ili grupu učesnika, plate izlet i po potrebi otkažu prijavu. Organizatoru su dostupni i izveštaji o popunjenosti izleta i finansijskim rezultatima.

## Povezanost sa dijagramima

| Proces | Funkcionalnosti | Glavne tabele |
| --- | --- | --- |
| 1. Upravljanje korisničkim nalozima | Registracija i prijavljivanje | Korisnik, Uloga |
| 2. Upravljanje izletima i prijavama | Kreiranje i izmena izleta, pregled, prijava i otkazivanje | Izlet, Vodic, Prijava, Ucesnik i njihove povezane tabele |
| 3. Upravljanje finansijskim transakcijama | Plaćanje i refundacija | Uplata, Status_uplate, Status_ref |

Baza je zasnovana na priloženom ER modelu i koristi sve njegove tabele. Svakom izletu dodeljuje se jedan vodič, dok jedna prijava može imati više učesnika.

Detaljna poslovna pravila i uputstvo za pokretanje nalaze se u [poslovna-pravila.md](poslovna-pravila.md) i [README.md](../README.md).
