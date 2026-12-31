# odslopuj

Skill dla agentów, który redaguje dokumenty techniczne po polsku i po angielsku. Usuwa slop, który dodają modele, a skrypt sprawdza, czy fakty zostały na miejscu.

Slop to tekst, który zabiera czytelnikowi czas i w niczym mu nie pomaga. [English version](README.md)

## Przed i po

Akapit ze zmyślonego ADR-a. Zredagował go skill w Codeksie, na modelu GPT-6.2-Sol:

> **Ograniczone ponawianie.** Obciążenie ponawiamy dokładnie 3 razy, nigdy częściej, i wyłącznie przy odmowie z kodem 51 (brak środków), a nie przy żadnym innym kodzie, więc karta zastrzeżona nigdy nie jest obciążana ponownie, co i tak nie mogłoby się udać, a dodatkowo naraziłoby nas na karę od operatora. Odstępy wynoszą 2, 5 i 7 dni, a nie są równe, ponieważ wypłaty przychodzą zwykle na przełomie miesiąca. Jest to świadomie wartość stała: osobne ustawienie dla każdego planu było rozważane i zostało odrzucone, więc obsługa nie musi sprawdzać, który wariant dotyczy klienta.

Po redakcji:

> - Obciążenie ponawiamy tylko przy odmowie z kodem 51 (brak środków). Zastrzeżonej karty nie obciążamy ponownie. Taka próba nie powiodłaby się i naraziłaby nas na karę od operatora.
> - Harmonogram obejmuje dokładnie 3 ponowienia, w odstępach kolejno 2, 5 i 7 dni. Odstępy są różne, bo wypłaty przychodzą zwykle na przełomie miesiąca.
> - Harmonogram jest stały dla wszystkich planów. Odrzuciliśmy osobne ustawienia dla poszczególnych planów, żeby obsługa nie musiała sprawdzać, który wariant dotyczy klienta.

## Co robi

Skill redaguje ADR-y, RFC, pliki README, runbooki, postmortemy, opisy pull requestów, informacje o wydaniach i instrukcje dla agentów. Rozróżnia trzy rodzaje slopu, bo każdy trzeba naprawiać inaczej:

| Rodzaj | Przykład | Naprawa |
|---|---|---|
| Wata | „Kafka zapewnia wysoką przepustowość i skalowalność” | Powiązać z projektem albo wyciąć |
| Pancerz | Akapit powyżej | Najpierw reguła, potem każde ograniczenie z powodem |
| Zapis skrótowy | „Eksport → kolejka (T4); brak limitu = pełny dysk” | Rozpisać, nawet jeśli tekst urośnie |

Dobrego dokumentu skill nie rusza. Zostają też powody, ostrzeżenia i odrzucone opcje. Gdy model wypełnił dokument decyzjami, których nikt nie podjął, skill o nie pyta.

Przy zwykłej redakcji skill zachowuje fakty. Jeśli chcesz usunąć informacje, które nie mają znaczenia dla decyzji, poproś o odchudzenie ADR-a według istotności. Skill sprawdzi, co ubyło, i wyjaśni, dlaczego te szczegóły można było pominąć.

## Czy to działa?

Trzem agentom daliśmy pięć dokumentów, ze skillem i bez niego. Dokumenty napisały modele. Skrypt policzył liczby, linki, fragmenty kodu i statusy, które się zmieniły. Claude Opus 5.5 i GPT-6.3-Astra porównywały też parami wersje od dwóch pierwszych agentów, nie wiedząc, która powstała ze skillem.

| | Zmienione fakty na dokument, bez skilla | ze skillem | Sędziowie woleli wersję ze skillem |
|---|---|---|---|
| Claude Code, Sonnet 5.5 | 2,7 | 0,6 | 30 razy na 40 |
| Codex, GPT-6.2-Sol | 12,2 | 0,1 | 37 razy na 40 |
| Antigravity, Gemini 4 Neon | 12,6 | 0,4 | nie porównywali |

Przy Sonnecie sędziowie nie byli zgodni: Opus wybrał skill w 10 porównaniach na 20, a Astra we wszystkich 20.

Ceną jest długość. Bez skilla agenci skrócili te dokumenty do 70% długości, a ze skillem do 88%. Z tekstów pełnych waty ubywa więcej: README złożone z pochwał skurczyło się z 204 słów do 72. Metodę i ograniczenia tego testu opisuje [research/README.md](research/README.md).

## Instalacja

W Claude Code:

```text
/plugin marketplace add dxrgrabowski/odslopuj
/plugin install odslopuj@odslopuj
```

W Codeksie:

```bash
codex plugin marketplace add dxrgrabowski/odslopuj
codex plugin add odslopuj@odslopuj
```

W innych agentach albo w obu naraz:

```bash
npx skills add dxrgrabowski/odslopuj
```

Możesz też skopiować katalog `skills/odslopuj` do `~/.claude/skills/` albo `~/.agents/skills/`. Skrypt potrzebuje tylko Pythona 3.9 lub nowszego i czyta Markdown.

## Użycie

Poproś własnymi słowami:

```text
Ten ADR brzmi jak z ChatGPT. Popraw docs/adr/0012-kolejka.md.
Sprawdź docs/runbook.md pod kątem slopu, ale nic nie zmieniaj.
Odchudź README.md, bo leje wodę.
Odchudź docs/adr/0012-kolejka.md według istotności. Usuń fakty, które nie pomagają zrozumieć decyzji ani ocenić jej ponownie.
```

Żeby agent sprzątał także własne dokumenty, dopisz do `AGENTS.md` albo `CLAUDE.md` w projekcie:

```text
Gdy napiszesz albo zmienisz dokument, przed oddaniem użyj na nim skilla odslopuj.
```

W Codeksie ta linijka jest ważniejsza, bo domyślnie Codex pokazuje modelowi [same nazwy skilli](https://developers.openai.com/codex/skills), bez opisów.

Przed commitem przejrzyj zmiany. Skill zmniejsza ryzyko, że zginie jakiś fakt, ale nie daje gwarancji.

## Skrypt

Skrypt działa też bez agenta:

```bash
python3 skills/odslopuj/scripts/odslopuj.py check docs/adr/0009-thumbnail-retries.md
git show HEAD:docs/adr/0009-thumbnail-retries.md | python3 skills/odslopuj/scripts/odslopuj.py compare - docs/adr/0009-thumbnail-retries.md
```

`check` wskazuje miejsca, w których dokument odstaje od 95% zmierzonych przez nas tekstów pisanych przez ludzi:

```text
docs/adr/0009-thumbnail-retries.md: en, 499 words, 5 signals
  bold        layout    bold phrases: 8 per 1000 words, people up to 7 (lines 15, 21, 26, 31)
  contrast    armor     denied alternatives such as ", not…": 16 per 1000 words, people up to 4.5 (lines 16, 17, 21, 24, 26, 28, 32)
  chain       armor     consequence tails such as ", so…": 20 per 1000 words, people up to 5 (lines 10, 16, 19, 22, 23, 27, 28, 29, 31)
  emphasis    armor     emphatic words such as "never": 38.1 per 1000 words, people up to 7 (lines 10, 11, 15, 16, 18, 19, 22, 23, 27, 28, …)
  long        armor     sentences over 35 words: 35%, people up to 12 (lines 9, 15, 21, 24, 26, 29, 31)
A signal is a place to look, not a verdict. The project's own conventions come first.
```

`check` zgłasza też znaczniki cytowań, takie jak `oaicite`, pozostawione tagi `<thinking>`, parametr `utm_source=chatgpt.com` w linkach i niewidoczne znaki, takie jak `U+200B`. Skrypt tylko odczytuje plik. Podaje numer wiersza i powód zgłoszenia. Pomija nagłówek YAML, przykłady w kodzie i komentarze HTML. Dopuszcza tagi poprzedzone znakiem ucieczki, znacznik BOM na początku pliku i znaki łączące emoji lub litery w pismach takich jak arabskie.

`compare` pokazuje, co edycja zgubiła albo dodała:

```text
499 → 492 words (-1%)
  LOST  figure           503 (original, line 15)
  LOOK  heading          Evidence is gone (line 43)
1 fact differs. Restore each one, or say in your report why the reader can do without it.
Read both texts at each LOOK line. The meaning may have changed.
```

Skrypt porównuje liczby z jednostkami, linki, kod i statusy, a brakujące nazwy, warunki, nagłówki i komentarze wypisuje do sprawdzenia. Nie zauważy zdania, w którym słowa zostały, a zmienił się sens.

## Opcjonalny hook w Claude Code

Po instalacji hook jest wyłączony. Włącz go, żeby Claude dostał wyniki sprawdzenia pliku `.md` lub `.markdown` po udanym zapisie przez `Write`, `Edit` albo `MultiEdit`. Hook zostawia zapisaną treść i pozwala Claude'owi pracować dalej.

Jeśli używasz wtyczki, skopiuj `skills/odslopuj/scripts/` poza pamięć podręczną wtyczek Claude Code, na przykład do `~/.claude/hooks/odslopuj/scripts/`. Trzymaj `post_write_hook.py` i `odslopuj.py` w jednym katalogu. Po aktualizacji wtyczki Claude Code może usunąć stare wersje z pamięci podręcznej. Gdy zechcesz użyć nowszej wersji skryptu sprawdzającego, podmień oba pliki.

Dodaj ten wpis do `.claude/settings.json` dla jednego projektu albo do `~/.claude/settings.json` dla wszystkich swoich projektów. Podstaw ścieżkę bezwzględną do pliku `post_write_hook.py` poza pamięcią podręczną wtyczek. Jeśli masz już hooki, dodaj ten wpis do istniejącej tablicy `PostToolUse`.

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit|MultiEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"/absolute/path/to/odslopuj/scripts/post_write_hook.py\""
          }
        ]
      }
    ]
  }
}
```

Żeby wyłączyć hook, usuń jego wpis z `PostToolUse` w tym samym pliku ustawień. Usuń wpis przed odinstalowaniem wtyczki lub skasowaniem katalogu ze skryptami.

## Do czego się nie nadaje

- Do omijania detektorów AI. Sygnał mówi, że tekst męczy, a nie kto go napisał.
- Do tłumaczeń, tekstów marketingowych i literatury.
- Do ścigania zakazanych słów. „Kompleksowy”, „holistyczny” i „krajobraz” nie padły ani razu w 136 polskich dokumentach, które napisały modele albo które pochodzą z repozytoriów z instrukcjami dla agentów. „Posiada” i „funkcjonalność” ludzie piszą częściej.

## Współpraca

[CONTRIBUTING.md](CONTRIBUTING.md) mówi, co przyjmujemy i jak to sprawdzamy. Najbardziej pomoże zgłoszenie z tekstem, który skill zepsuł.

## Podziękowania

Wskazówki dotyczące czytelności ADR-ów zaczerpnęliśmy ze skilla [ste-plain-writing](https://github.com/Ryuketsukami/ste-plain-writing).

Uczyliśmy się na skillach [humanizer](https://github.com/blader/humanizer), [stop-slop](https://github.com/hardikpandya/stop-slop), [skill-deslop](https://github.com/stephenturner/skill-deslop), [deslop-text](https://github.com/adamdunkels/deslop-text) i [humanizer-pl](https://github.com/pielas-activy/humanizer-pl), ale cały tekst napisaliśmy sami. Licencja [de-slopify](https://github.com/Dicklesworthstone/agent_flywheel_clawdbot_skills_and_integrations) wyklucza firmy Anthropic i OpenAI, więc przeczytał go model Google i opisał pomysły własnymi słowami. Zmierzyliśmy sześć, zostały dwa.

Pomysł na sprawdzanie tych pozostałości pochodzi z [blue-pencil](https://github.com/danjdewhurst/blue-pencil).

Pomysł na opcjonalny hook pochodzi z [humanize](https://github.com/kimhons/humanize).

## Licencja

[MIT](LICENSE)
