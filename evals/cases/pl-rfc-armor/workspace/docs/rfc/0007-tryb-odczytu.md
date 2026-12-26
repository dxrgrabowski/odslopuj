# RFC 0007: Tryb tylko do odczytu na czas migracji bazy

Status: Do dyskusji
Data: 2026-10-05
Autor: zespół platformy

## Problem

Migracje schematu blokują zapis do bazy, a aplikacja o tym nie wie, więc użytkownik widzi błąd 500, a nie informację, że trwają prace. W ostatnim kwartale dotyczyło to 4 migracji, z których najdłuższa trwała 11 minut, i 37 zgłoszeń, przy czym żadne z nich nie dotyczyło utraty danych, lecz wyłącznie braku komunikatu.

## Propozycja

- **Tryb jest włączany jawnie.** Tryb włącza wyłącznie skrypt migracji, nigdy człowiek i nigdy sama aplikacja, więc nie da się go zostawić włączonego przez pomyłkę, a skrypt wyłącza go zawsze, także po błędzie, a nie tylko po udanej migracji. Jeżeli skrypt zostanie zabity, tryb wygasa sam po 20 minutach, a nie trwa bez końca, co jest świadomie wartością większą niż najdłuższa dotychczasowa migracja.
- **Odczyt działa bez zmian.** W trakcie trybu wszystkie strony pozostają dostępne, a nie są zastępowane planszą, natomiast każda próba zapisu kończy się odpowiedzią 503 z nagłówkiem `Retry-After: 120`, nigdy błędem 500, więc klient API może bezpiecznie ponowić zapytanie, o ile używa klucza idempotencji, bez którego ponowienie może utworzyć duplikat.
- **Płatności są wyjątkiem.** Potwierdzenia płatności od operatora przyjmujemy zawsze, także w trybie tylko do odczytu, i odkładamy je do pliku, a nie do bazy, ponieważ operator ponawia je tylko przez 15 minut, więc odrzucenie mogłoby oznaczać utratę informacji o wpłacie, której nie da się odtworzyć bez kontaktu z operatorem.

## Odrzucone

- Migracje bez blokad: nie każda zmiana schematu na to pozwala, a narzędzie, które to umożliwia, kosztuje 300 EUR miesięcznie.
- Praca w nocy: mamy klientów w 3 strefach czasowych, więc wspólnej nocy nie ma.

## Otwarte

- Czy aplikacja mobilna pokaże komunikat, czy trzeba ją zaktualizować?
