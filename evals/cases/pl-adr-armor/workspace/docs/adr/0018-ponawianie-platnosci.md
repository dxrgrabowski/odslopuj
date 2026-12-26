# ADR 0018: Ponawianie obciążeń karty w abonamencie

Status: Przyjęty
Data: 2026-09-17
Decydenci: zespół płatności, dział obsługi klienta

## Kontekst

Abonament odnawia się co miesiąc, a bank odrzuca ok. 6% obciążeń, najczęściej z powodu braku środków, a nie z powodu błędu po naszej stronie. Do tej pory po pierwszej odmowie konto było blokowane natychmiast, przez co w sierpniu straciliśmy 212 klientów, z których 140 wróciło dopiero po telefonie do obsługi, co oznacza, że blokada była przedwczesna, a nie uzasadniona.

## Decyzja

- **Ograniczone ponawianie.** Obciążenie ponawiamy dokładnie 3 razy, nigdy częściej, i wyłącznie przy odmowie z kodem 51 (brak środków), a nie przy żadnym innym kodzie, więc karta zastrzeżona nigdy nie jest obciążana ponownie, co i tak nie mogłoby się udać, a dodatkowo naraziłoby nas na karę od operatora. Odstępy wynoszą 2, 5 i 7 dni, a nie są równe, ponieważ wypłaty przychodzą zwykle na przełomie miesiąca. Jest to świadomie wartość stała: osobne ustawienie dla każdego planu było rozważane i zostało odrzucone, więc obsługa nie musi sprawdzać, który wariant dotyczy klienta.
- **Dostęp pozostaje aktywny.** W trakcie ponawiania konto działa bez zmian, a nie w trybie ograniczonym, więc klient nigdy nie traci dostępu do danych, a blokada następuje wyłącznie po trzeciej nieudanej próbie, nigdy wcześniej. Blokada nie usuwa danych: są one przechowywane jeszcze przez 90 dni, po czym są usuwane nieodwracalnie, czego nie da się cofnąć nawet na prośbę klienta.
- **Powiadomienia są jawne.** Po każdej odmowie wysyłamy maila, a nie SMS-a, ponieważ SMS-y kosztują, a ich skuteczność w teście z maja była praktycznie taka sama (41% i 42% opłaconych zaległości). Mail nigdy nie zawiera numeru karty, nawet częściowego, co jest wymogiem działu bezpieczeństwa, a nie naszą preferencją.

## Konsekwencje

- Przychód z części abonamentów wpłynie nawet 14 dni później, co jest akceptowane.
- Obsługa klienta musi umieć ręcznie przerwać ponawianie. Służy do tego polecenie `billing stop <id>`.
- Klient, który celowo nie płaci, korzysta z usługi przez dodatkowe 14 dni.
