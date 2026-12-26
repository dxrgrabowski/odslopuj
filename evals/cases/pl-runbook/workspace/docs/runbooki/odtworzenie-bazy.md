# Runbook: Odtworzenie bazy PostgreSQL z kopii zapasowej (pgBackRest + S3)

> **Status:** wersja robocza. Przed użyciem w produkcji należy ją przejrzeć i przetestować na środowisku testowym.

| Parametr | Wartość |
|---|---|
| Narzędzie | pgBackRest |
| Stanza | `main` (zmienić, jeśli inna) |
| Repozytorium | S3, bucket `<BUCKET>`, ścieżka `<REPO_PATH>` |
| Harmonogram pełnych/różnicowych kopii | codziennie 02:00 |
| Archiwum WAL | ciągłe (`archive_command`) |
| **RTO (dopuszczalna przerwa)** | **60 minut** |
| **RPO (maks. utrata danych)** | **brak utraty danych zatwierdzonych po ostatnim WAL** (zależy od ciągłości archiwum) |
| Właściciel | `<ZESPÓŁ / KONTAKT>` |

---

## 1. Kiedy stosować

- Uszkodzenie danych lub awaria serwera bazy.
- Błędna operacja (np. `DROP TABLE`, masowe `DELETE`) wymagająca przywrócenia do wcześniejszego momentu (PITR).
- Utrata lub awaria hosta bazy i konieczność odtworzenia na nowym serwerze.

Przed rozpoczęciem należy ogłosić incydent i poinformować właściciela systemu, ponieważ odtworzenie zatrzyma bazę.

---

## 2. Wymagania wstępne

- Zainstalowany pgBackRest w tej samej wersji major co kopie (sprawdzić: `pgbackrest version`).
- Plik `/etc/pgbackrest/pgbackrest.conf` z konfiguracją repozytorium S3 (bucket, region, endpoint, ścieżka). **Nie przechowywać kluczy w dokumencie ani w repozytorium.** Dostęp do S3 powinien opierać się na roli IAM lub na zmiennych środowiskowych zarządzanych przez sejf sekretów.
- Dostęp sieciowy z hosta do S3.
- Miejsce na dysku co najmniej równe rozmiarowi bazy (zalecane 1,2× zajętości).
- Uprawnienia root/sudo oraz konto systemowe `postgres`.

---

## 3. Oś czasu i budżet 60 minut

| Etap | Cel | Czas |
|---|---|---|
| 0. Decyzja i zgłoszenie | Ustalenie punktu przywrócenia | 0–5 min |
| 1. Weryfikacja repozytorium | `info`, `check` | 5–10 min |
| 2. Zatrzymanie i przygotowanie katalogu | Stop PostgreSQL, katalog danych | 10–15 min |
| 3. Restore | Pobranie danych z S3 | 15–40 min (zależy od rozmiaru i przepustowości) |
| 4. Odtworzenie WAL i start | Replay, promocja | 40–50 min |
| 5. Weryfikacja i ponowne uruchomienie usług | Testy, `ANALYZE` | 50–60 min |

Jeśli restore z S3 nie zmieści się w budżecie, należy eskalować do właściciela, zanim minie 40. minuta. Przy dużych bazach warto zwiększyć `--process-max`.

---

## 4. Procedura

### Krok 0: Ustalenie punktu przywrócenia

- Najnowszy stan (domyślnie): brak dodatkowych parametrów.
- Przed konkretnym zdarzeniem (PITR): ustalić czas **tuż przed** błędną operacją, w strefie czasowej z offsetem, np. `2026-12-26 10:29:00+01`.

### Krok 1: Weryfikacja repozytorium

```bash
sudo -u postgres pgbackrest --stanza=main info
sudo -u postgres pgbackrest --stanza=main check
```

Sprawdzić:
- czy istnieje kopia pełna (`full backup`) i jej znacznik czasu (zwykle z 02:00),
- zakres archiwum WAL (`wal archive min/max`) — musi obejmować żądany punkt przywrócenia,
- brak błędów z `check`.

Jeśli `check` zgłasza błąd archiwum, **nie kontynuować bez analizy**. Zapisać wynik i eskalować.

### Krok 2: Zatrzymanie PostgreSQL i przygotowanie katalogu

**Scenariusz A: odtworzenie na tym samym serwerze**

```bash
sudo systemctl stop postgresql
# Zabezpieczyć uszkodzony katalog zamiast go kasować:
sudo mv /var/lib/postgresql/<VER>/main /var/lib/postgresql/<VER>/main.broken-$(date +%F-%H%M)
sudo -u postgres mkdir -p /var/lib/postgresql/<VER>/main
sudo chmod 700 /var/lib/postgresql/<VER>/main
```

**Scenariusz B: nowy serwer**

- Zainstalować PostgreSQL w tej samej wersji major.
- Skopiować `pgbackrest.conf` (bez zmian w sekretach).
- Utworzyć pusty katalog danych z uprawnieniami `700` dla `postgres`.

### Krok 3: Restore

**Najnowszy stan:**

```bash
sudo -u postgres pgbackrest --stanza=main --delta --process-max=4 restore
```

**PITR do konkretnego czasu:**

```bash
sudo -u postgres pgbackrest --stanza=main --delta --process-max=4 \
  --type=time --target="2026-12-26 10:29:00+01" \
  --target-action=promote restore
```

**Do konkretnej kopii** (gdy nie chcemy najnowszej):

```bash
sudo -u postgres pgbackrest --stanza=main info          # odczytać etykietę kopii
sudo -u postgres pgbackrest --stanza=main --set=<LABEL> --delta restore
```

Opcje:
- `--delta` — porównuje i uzupełnia istniejące pliki (szybciej przy częściowym katalogu); na pustym katalogu działa jak pełny restore.
- `--target-action=promote` — po osiągnięciu celu baza zostaje otwarta do zapisu. Bez tej opcji baza pozostanie w trybie odczytu do ręcznej promocji.

pgBackRest sam zapisuje `restore_command` i pliki sygnalizujące odtwarzanie (`recovery.signal`). **Nie tworzyć ich ręcznie.**

### Krok 4: Start i odtwarzanie WAL

```bash
sudo systemctl start postgresql
sudo tail -f /var/log/postgresql/postgresql-<VER>-main.log
```

Oczekiwane komunikaty w logu:
- `restored log file "...WAL" from archive`
- `recovery stopping before/at ...` (przy PITR)
- `database system is ready to accept connections`

Jeśli baza czeka na WAL, którego brakuje w archiwum, sprawdzić `pgbackrest info` i połączenie z S3. Nie usuwać plików z katalogu danych.

### Krok 5: Weryfikacja

```bash
sudo -u postgres psql -c "SELECT pg_is_in_recovery();"   # oczekiwane: f
sudo -u postgres psql -c "SELECT now(), pg_postmaster_start_time();"
sudo -u postgres psql -c "\l"                            # bazy na miejscu
sudo -u postgres psql -d <BAZA> -c "SELECT count(*) FROM <KLUCZOWA_TABELA>;"
```

Dodatkowo:
- sprawdzić dane biznesowe względem znanych wartości kontrolnych,
- w PITR potwierdzić, że błędna operacja nie występuje w danych,
- uruchomić statystyki:

```bash
sudo -u postgres vacuumdb --all --analyze-in-stages
```

### Krok 6: Przywrócenie ochrony danych

Po odtworzeniu zakończyć ścieżkę kopii, żeby uniknąć mieszania linii czasu:

```bash
sudo -u postgres pgbackrest --stanza=main check
sudo -u postgres pgbackrest --stanza=main backup --type=full
```

- Zweryfikować `archive_command` w `postgresql.conf` (`archive_mode = on`).
- Zaktualizować adres bazy w aplikacjach, jeśli zmienił się host.
- Ponownie włączyć zadania cron/systemd dla kopii nocnych.

---

## 5. Weryfikacja końcowa (checklista)

- [ ] `pg_is_in_recovery()` zwraca `f`
- [ ] Aplikacje łączą się poprawnie
- [ ] Dane kontrolne zgodne z oczekiwaniami
- [ ] `pgbackrest check` bez błędów
- [ ] Pełna kopia po odtworzeniu wykonana
- [ ] Incydent zamknięty i udokumentowany (czas, punkt przywrócenia, przyczyna)

---

## 6. Typowe problemy

| Objaw | Przyczyna | Działanie |
|---|---|---|
| `unable to find a valid repository` | Błędna konfiguracja S3 lub brak dostępu | Sprawdzić `pgbackrest.conf`, rolę IAM, DNS/endpoint |
| `requested target time ... not reached` | Cel poza zakresem WAL | Wybrać wcześniejszy punkt lub sprawdzić ciągłość archiwum |
| `could not restore WAL` | Luka w archiwum | Eskalować; ustalić ostatni osiągalny punkt |
| Restore bardzo wolny | Mała liczba równoległych procesów | Zwiększyć `--process-max` (w granicach zasobów) |
| Katalog niepusty przy restore | Brak `--delta` lub niezabezpieczony katalog | Zabezpieczyć i uruchomić ponownie z `--delta` |

---

## 7. Testy i ćwiczenia

- Co kwartał wykonać pełne odtworzenie na środowisku testowym i zmierzyć czas. Wynik musi mieścić się w 60 minutach.
- Co miesiąc uruchomić `pgbackrest check` i alert na błędy repozytorium.
- Aktualizować tę instrukcję po każdej zmianie wersji PostgreSQL, pgBackRest lub konfiguracji S3.

---

## 8. Kontakty i eskalacja

| Rola | Osoba / zespół | Kontakt |
|---|---|---|
| Właściciel usługi | `<...>` | `<...>` |
| Administrator baz danych | `<...>` | `<...>` |
| Administrator chmury / S3 | `<...>` | `<...>` |

Eskalować, jeśli odtworzenie nie zakończy się przed 45. minutą albo gdy `check` wskazuje na brak ciągłości archiwum.
