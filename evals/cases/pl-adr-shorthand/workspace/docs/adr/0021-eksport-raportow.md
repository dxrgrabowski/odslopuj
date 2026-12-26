# ADR 0021 — Eksport raportów przez kolejkę

Status: przyjęty, 2026-11-04

## Kontekst

- Eksport w żądaniu HTTP → timeout po 30 s (raport roczny = ok. 4 min); zgłoszenia: 12 w październiku.
- Brak limitu równoległych eksportów = baza na 100% CPU (2026-10-17).

## Decyzja

1. Eksport → kolejka `raporty` (T4); worker: 1 na instancję, bez autoskalowania (na razie).
2. Wynik → S3, link ważny 24 h → e-mail; po 7 dniach — usunięcie (T6).
3. Limit: 2 eksporty / użytkownika; kolejny = 409, bez kolejkowania.
4. Status w panelu: polling co 5 s — websockety odrzucone (D2).

## Konsekwencje

- (+) brak timeoutów; baza: maks. 1 ciężkie zapytanie naraz
- (−) worker padł → eksporty stoją; alarm: kolejka > 50 przez 10 min
- (−) raport roczny nadal ok. 4 min — bez zmian
