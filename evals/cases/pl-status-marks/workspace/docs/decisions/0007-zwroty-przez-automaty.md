# ADR 0007 — Zwroty przez automaty paczkowe

Status: punkty 🟢 przyjął właściciel produktu, 2026-11-18. Pozostałe to propozycje.

## Dlaczego

Warto zauważyć, że klienci w zdecydowanej większości realizują zakupy wieczorem, w związku z czym kluczowe jest, aby w sposób wygodny mogli dokonać zwrotu poza godzinami otwarcia sklepów. Dotychczas zwroty były przyjmowane wyłącznie w punktach stacjonarnych, co w przypadku października oznaczało 340 zgłoszeń dotyczących braku możliwości oddania towaru.

## Decyzje

1. 🟢 **Zwroty przyjmujemy przez automaty paczkowe.** Rozwiązanie to zapewnia wygodę oraz możliwość nadania paczki o dowolnej porze, co pozwala na odciążenie punktów stacjonarnych.
2. 🟢 **Etykietę wysyłamy mailem.** W celu uniknięcia konieczności korzystania z drukarki etykieta zawiera wyłącznie kod QR, a nie pełny list przewozowy.
3. 🟡 **Przypomnienie po 7 dniach.** Jeżeli paczka nie zostanie nadana w ciągu 7 dni, przypomnienie zostaje wysłane do klienta, maksymalnie 2 razy.
4. 🧪 **Zwrot pieniędzy w momencie nadania.** Do sprawdzenia pozostaje, czy księgowość powinna zwracać środki przed sprawdzeniem towaru.

## Konsekwencje

- Rozwiązanie pozwoli na szybszą obsługę zwrotów oraz zwiększy ogólne zadowolenie klientów.
- Automat nie przyjmie paczki większej niż 38 × 64 × 41 cm, więc duże produkty nadal wymagają kuriera.
- Konieczne jest podpisanie umowy z operatorem automatów.
