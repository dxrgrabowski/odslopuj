# ADR-XXX: RabbitMQ zamiast Kafki do przekazywania zamówień z serwisu sklepu do serwisu magazynu

- **Status:** Zaproponowany
- **Data:** 2026-12-26
- **Autorzy:** Zespół (3 osoby)
- **Decydenci:** Zespół

## Kontekst

Serwis sklepu musi przekazywać zamówienia do serwisu magazynu w sposób asynchroniczny i niezawodny. Zamówienia nie mogą zostać zgubione, a chwilowa niedostępność magazynu nie powinna blokować składania zamówień w sklepie.

Warunki i ograniczenia:

- **Obciążenie:** ok. 40 zamówień na minutę w szczycie (ok. 0,7 wiadomości na sekundę).
- **Zespół:** trzy osoby, nikt nie ma doświadczenia w prowadzeniu Kafki.
- **Infrastruktura:** RabbitMQ jest już eksploatowany w organizacji (obsługa wysyłki maili), więc istnieją wiedza operacyjna, monitoring i procedury.
- **Wzorzec komunikacji:** jeden producent (sklep), jeden konsument (magazyn), przetwarzanie kolejkowe zamówień.

## Rozważane opcje

### Opcja 1: RabbitMQ

**Zalety:**
- Już działa w organizacji, brak kosztu uruchomienia nowej platformy.
- Model kolejek dobrze pasuje do przekazywania zleceń do przetworzenia (potwierdzenia ack/nack, ponowienia, dead-letter queue).
- Prostsza konfiguracja i niższy próg wejścia dla zespołu.
- Wydajność wielokrotnie przekraczająca potrzeby (40 zam./min).
- Trwałe kolejki i wiadomości (durable, publisher confirms) zapewniają niezawodność dostarczania.

**Wady:**
- Brak wbudowanego, długoterminowego logu zdarzeń z możliwością ponownego odtwarzania historii.
- Słabsze wsparcie dla scenariuszy strumieniowych i analitycznych na dużą skalę.
- Przy dużym wzroście skali lub liczby konsumentów może wymagać ponownej oceny architektury.

### Opcja 2: Apache Kafka

**Zalety:**
- Bardzo wysoka przepustowość i skalowalność.
- Trwały log zdarzeń, możliwość ponownego odczytu (replay).
- Dobre wsparcie dla event streamingu i wielu niezależnych konsumentów.

**Wady:**
- Brak doświadczenia w zespole, wysoka krzywa uczenia się.
- Wyższy koszt operacyjny (klaster, replikacja, partycjonowanie, monitoring, aktualizacje).
- Skala rozwiązania znacznie przekracza obecne potrzeby (przerost formy nad treścią).
- Dodatkowy koszt infrastruktury i ryzyko błędów konfiguracyjnych przy braku doświadczenia.

## Decyzja

Wybieramy **RabbitMQ** do przekazywania zamówień z serwisu sklepu do serwisu magazynu.

Uzasadnienie:

1. Obciążenie (ok. 40 zamówień/min w szczycie) jest dalece poniżej możliwości RabbitMQ, a zalety Kafki w zakresie przepustowości nie są potrzebne.
2. RabbitMQ jest już w użyciu, więc ograniczamy koszt operacyjny i ryzyko.
3. Zespół trzech osób nie ma doświadczenia z Kafką, a jej utrzymanie byłoby nieproporcjonalnym obciążeniem.
4. Model kolejki z potwierdzeniami odpowiada naturze przepływu zamówień.

## Założenia wdrożeniowe

- Kolejki i wiadomości trwałe (durable), publikowanie z potwierdzeniami (publisher confirms).
- Ręczne potwierdzanie po stronie konsumenta (manual ack) po poprawnym przetworzeniu zamówienia.
- Dead-letter queue dla wiadomości, których nie udało się przetworzyć, wraz z alertami.
- Idempotentne przetwarzanie po stronie magazynu (dostarczanie co najmniej raz może powodować duplikaty).
- Rozdzielenie zasobów zamówień od obsługi maili (osobny vhost lub osobne kolejki, ewentualnie limity), aby awaria jednego przepływu nie wpływała na drugi.
- Monitoring długości kolejek, liczby ponowień i opóźnienia przetwarzania.

## Konsekwencje

**Pozytywne:**
- Szybkie wdrożenie i niskie ryzyko dzięki istniejącej platformie i wiedzy.
- Niski koszt utrzymania i prosty model operacyjny.
- Zespół może skupić się na logice biznesowej, a nie na infrastrukturze.

**Negatywne / ryzyka:**
- Brak wbudowanego replayu historycznych zdarzeń. Jeśli będzie potrzebny, trzeba go zapewnić osobno (np. tabela zamówień jako źródło prawdy, outbox).
- Współdzielenie instancji z obsługą maili wymaga izolacji zasobów i monitoringu.
- Przy znaczącym wzroście wolumenu lub pojawieniu się wielu konsumentów wymagających strumieni zdarzeń decyzję trzeba będzie przeanalizować ponownie.

## Kryteria ponownej oceny

Decyzję warto zweryfikować, jeśli:

- obciążenie wzrośnie o rząd wielkości (np. do tysięcy wiadomości na minutę),
- pojawi się potrzeba replayu zdarzeń lub wielu niezależnych konsumentów strumienia zamówień,
- zespół zdobędzie doświadczenie z Kafką lub organizacja uruchomi ją jako usługę zarządzaną.

## Uwagi

Dokument jest szkicem wygenerowanym z pomocą AI. Przed zatwierdzeniem należy go przejrzeć i zweryfikować.
