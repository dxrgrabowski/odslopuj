# RFC: Limitowanie zapytań w publicznym API

- **Status:** Szkic
- **Data:** 2026-12-26
- **Autor:** _do uzupełnienia_

## 1. Streszczenie

Proponujemy wprowadzenie limitowania zapytań (rate limiting) w publicznym API w oparciu o algorytm **token bucket** przechowywany w **Redisie**. Limit: **100 zapytań na minutę na klucz API**. Po przekroczeniu limitu API zwraca **HTTP 429** z nagłówkiem `Retry-After`.

## 2. Motywacja

- Ochrona backendu przed przeciążeniem i nadużyciami.
- Sprawiedliwy podział zasobów między klientów.
- Przewidywalne zachowanie API i jasny kontrakt dla integratorów.

## 3. Zakres

**W zakresie:** limitowanie per klucz API na wszystkich publicznych endpointach.

**Poza zakresem:** limity per IP, per endpoint, plany taryfowe z różnymi limitami, WAF/ochrona DDoS na poziomie sieci.

## 4. Propozycja

### 4.1 Algorytm

Token bucket per klucz API:

- Pojemność koszyka: **100 tokenów**.
- Uzupełnianie: **100 tokenów / 60 s** (~1,67 tokenu/s), w sposób ciągły (leniwe przeliczanie przy każdym zapytaniu).
- Każde zapytanie zużywa **1 token**.
- Brak tokenu → odrzucenie zapytania.

Dopuszcza to krótkie serie (burst) do 100 zapytań, przy zachowaniu średniej 100/min.

### 4.2 Przechowywanie w Redisie

- Klucz: `rl:{api_key_id}` (hash z polami `tokens`, `ts`).
- TTL klucza: ok. 120 s (po bezczynności stan wygasa i koszyk jest pełny).
- Atomowość zapewnia **skrypt Lua** wykonywany przez `EVALSHA`: odczyt stanu, przeliczenie uzupełnienia, odjęcie tokenu i zapis w jednej operacji.
- Czas pobierany z Redisa (`TIME`), aby uniknąć rozjazdu zegarów między instancjami API.

Pseudokod skryptu:

```lua
-- KEYS[1] = rl:{api_key_id}
-- ARGV[1] = capacity (100), ARGV[2] = refill_per_sec (100/60), ARGV[3] = cost (1)
local now = redis.call('TIME')
local now_s = tonumber(now[1]) + tonumber(now[2]) / 1e6
local d = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(d[1]) or tonumber(ARGV[1])
local ts = tonumber(d[2]) or now_s
tokens = math.min(tonumber(ARGV[1]), tokens + (now_s - ts) * tonumber(ARGV[2]))
local allowed = 0
local retry_after = 0
if tokens >= tonumber(ARGV[3]) then
  tokens = tokens - tonumber(ARGV[3]); allowed = 1
else
  retry_after = math.ceil((tonumber(ARGV[3]) - tokens) / tonumber(ARGV[2]))
end
redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', now_s)
redis.call('EXPIRE', KEYS[1], 120)
return {allowed, math.floor(tokens), retry_after}
```

### 4.3 Kontrakt HTTP

Odpowiedź po przekroczeniu limitu:

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 3
Content-Type: application/json

{"error": "rate_limit_exceeded", "message": "Too many requests. Retry after 3 seconds."}
```

- `Retry-After` – liczba sekund (całkowita, ≥ 1) do momentu, gdy dostępny będzie kolejny token.
- Opcjonalnie w każdej odpowiedzi: `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset` (zgodnie z szkicem IETF *RateLimit header fields*).

### 4.4 Miejsce implementacji

Middleware / filtr w API gateway lub warstwie aplikacji, wykonywany po uwierzytelnieniu (znamy klucz API), a przed logiką biznesową. Zapytania z nieprawidłowym kluczem są odrzucane wcześniej (401) i nie zużywają tokenów.

## 5. Obsługa awarii Redisa

Decyzja do podjęcia: **fail-open** (przepuszczaj ruch, loguj i alarmuj) vs **fail-closed** (503).

Rekomendacja: **fail-open** z krótkim timeoutem (np. 20–50 ms), metrykami i alertem – dostępność API jest ważniejsza niż ścisłe egzekwowanie limitu.

## 6. Obserwowalność

- Metryki: liczba zapytań dozwolonych/odrzuconych, odsetek 429 per klucz, opóźnienie wywołań Redisa, błędy Redisa.
- Logi odrzuceń (identyfikator klucza, nie sam klucz).
- Alert przy nietypowym wzroście 429 lub niedostępności Redisa.

## 7. Alternatywy

| Opcja | Wady |
|---|---|
| Fixed window counter | Skoki na granicy okien (do 2× limitu) |
| Sliding window log | Większe zużycie pamięci |
| Lokalny limiter w pamięci instancji | Niespójny limit przy wielu instancjach |

## 8. Ryzyka i kompromisy

- Redis staje się zależnością na ścieżce krytycznej (mitygacja: fail-open, replikacja/Sentinel/Cluster).
- Dodatkowe opóźnienie ~1 RTT do Redisa na zapytanie.
- Gorący klucz dla bardzo aktywnego klienta (akceptowalne przy 100 zapytań/min).
- Burst do 100 zapytań naraz może być niepożądany dla niektórych endpointów.

## 9. Plan wdrożenia

1. Implementacja skryptu Lua i middleware oraz testy (jednostkowe, współbieżność, obciążeniowe).
2. Tryb „shadow” – liczenie i logowanie bez blokowania.
3. Włączenie egzekwowania dla niewielkiego odsetka kluczy, następnie dla wszystkich.
4. Aktualizacja dokumentacji publicznego API (limity, nagłówki, zalecany backoff).

## 10. Otwarte pytania

- Czy limity mają się różnić między planami/klientami?
- Czy część endpointów (np. kosztownych) powinna zużywać więcej niż 1 token?
- Fail-open czy fail-closed – ostateczna decyzja.
- Czy limitować również ruch nieuwierzytelniony (per IP)?

---

*Uwaga: dokument jest szkicem wygenerowanym przez AI – przed użyciem wymaga przeglądu.*
