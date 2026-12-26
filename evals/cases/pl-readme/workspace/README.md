# 🚀 Fakturnik

Fakturnik to nowoczesne, kompleksowe i niezawodne narzędzie wiersza poleceń, które rewolucjonizuje sposób, w jaki małe firmy zarządzają fakturami. Dzięki intuicyjnemu interfejsowi i zaawansowanej technologii umożliwia płynne generowanie faktur PDF z pliku YAML.

## ✨ Kluczowe funkcjonalności

- **🧾 Generowanie faktur:** Fakturnik umożliwia generowanie faktur w formacie PDF na podstawie danych z pliku YAML.
- **🔢 Automatyczna numeracja:** Numeracja faktur odbywa się w sposób w pełni automatyczny, zapewniając ciągłość i zgodność z przyjętym schematem `FV/{rok}/{nr}`.
- **💶 Obsługa wielu walut:** Wspieramy PLN, EUR oraz USD, co pozwala na bezproblemową współpracę z klientami zagranicznymi. Kurs pobierany jest z API NBP z dnia poprzedzającego wystawienie faktury.
- **🔒 Bezpieczeństwo:** Twoje dane pozostają wyłącznie na Twoim komputerze. Fakturnik łączy się z siecią tylko po to, aby pobrać kurs waluty.

## 📦 Instalacja

Instalacja jest niezwykle prosta! Wystarczy wykonać jedno polecenie (wymagany jest Python 3.11 lub nowszy):

```bash
pipx install fakturnik
```

## 🛠️ Użycie

Korzystanie z Fakturnika jest równie proste. Poniżej znajduje się przykład podstawowego użycia:

```bash
fakturnik wystaw klient.yaml --waluta EUR
```

Powyższe polecenie spowoduje wygenerowanie faktury w katalogu `faktury/`.

## ⚠️ Ograniczenia

Warto podkreślić, że na ten moment Fakturnik nie obsługuje wysyłki do KSeF. Nie jest również możliwe wystawianie korekt — funkcjonalność ta jest planowana w wersji 2.0.

## 🤝 Podsumowanie

Podsumowując, Fakturnik to solidne rozwiązanie, które pozwala zaoszczędzić czas i skupić się na tym, co naprawdę ważne — na rozwoju Twojego biznesu!

## Licencja

MIT
