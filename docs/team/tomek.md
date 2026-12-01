# Audyt V11 (`1dd341d`) pod finałowe 25 minut — tryb „WIN OR BUST” (`tomek.md`)

**Aktualizacja:** `2026-11-29 ~07:34 CET` (**zostało ~25 minut / ~75 rund**, końcówka **Sierpień–Listopad 2028**).  
**Aktualny model na `main`:** **V11 (`1dd341d`)** — *Final-30m Anti-Crowd High-Conviction Sniper* (`1.25·E1 + 0.47·HR7 + 0.42·DAY4 + 0·E4 + E5`, `dz = 3.0 EUR`, `c = 24.0 / 28.8 solar`, zero-scan `live.py` z V10.5).  
**Cel gry:** Jesteśmy #4 (`~€1.5M–€2.0M` za podium, `~€2.2M–€2.6M` za #1). **Bezpieczne #4 nie ma znaczenia — liczy się maksymalizacja szansy na +€2M+ w ostatnich ~75 rundach przy zachowaniu dodatniego EV.**

---

## 1. Uczciwa ocena V11 (`1dd341d`): czy jest dobrze ryzykowny pod „wszystko albo nic”?

**Krótki werdykt:** **V11 idzie w świetnym kierunku, jest najmocniejszym modelem z całej serii (`+€7,050k` na 604d, `t = +3.53`, `FB45 +€4,502k`, `Jun–Aug28 +€300k` lepiej od V10.5)**, ale pod czysty sprint **„wygrać albo nic” w 75 rund** ma **2 realne niedoróbki w kodzie** i **3 konkretne hamulce prawego ogona**, które można zdjąć jednym małym patchem (`V11.5 Turbo Sniper`).

### Co V11 już zrobił GENIALNIE (NIE PSUJ TEGO!):
1. **Zero-scan `live.py` z V10.5 (`6230c76`):** usunęło nasze **40% pustych rund (`0.00 EUR`)** — bez tego nie ma żadnego sprintu.
2. **Wyłączenie odwróconego Engine 4 (`REV_SCALE = 0.0`):** na świeżym live `May–Aug 2028` rewizje miały 4 kolejne miesiące inwersji (`Jun −0.161`, `Aug −0.163`, `w17 +0.34`, `d9 −0.36`). Wyłączenie tego krwawienia to czyste `+€300k` w `Jun–Aug 2028`.
3. **Wysoki deadzone (`DEADZONE_EUR = 3.0`):** w trybie „wszystko albo nic” **nie wolno** kupować wariancji na ujemnym EV! Godziny `< 150 MW` / słabe sygnały straciły `−€409k` na live w 2028, podczas gdy pełne `180 MW` A+ dało **`+€2,308k`**. Zostawienie `dz = 3.0` (0 MW na szumie) + ładowanie pełnego 180 MW na mocnych godzinach to **dokładnie podręcznikowa wypukłość turniejowa**.
4. **Wzmocnienie anty-tłumu (`CROWD_SCALE = 1.25`):** potwierdzone przez OLS (`beta_crowd = +1.30 ± 0.10`, `> 1.11` w każdej erze) — nasz najmocniejszy nieskorelowany z Top 3 silnik (`r = +0.057` z podium!).

### Gdzie V11 nadal hamuje nasz prawy ogon w ostatnich 75 rundach (i traci darmowe EV):
1. **Zbyt ciasny `LIMIT_GUARD_EUR = 45.0` (linia 165):**
   - [Audyt V9–V10.5](../../research/application/Krzysztof_v9.md) udowodnił, że **100% (`46/46`!) godzin zablokowanych przez guard `±€45` to były ekstremalne szpilki scarcity BUY (`da = €200–290/MWh`, `spread = +€53..+€66/MWh`, np. `Oct 6–7` 4/4 wygrane!)**.
   - **Teraz wjeżdżamy dokładnie w jesienne `Sep–Nov 2028`!** Blokowanie `180 MW` BUY na szpilce wartej `+€60/MWh` (`+€10.8k/godz.`) to dosłowne wyrzucanie losów na #1 do kosza!
2. **Sizing `c = 24.0` przy `dz = 3.0` wciąż zostawia ~80 MW na stole w dobrych godzinach `|S| = 6.5–9 EUR`:**
   - W V11: `|S| = 5 EUR → 48 MW`, `|S| = 7 EUR → 96 MW`, pełne `180 MW` dopiero przy `|S| = 10.5 EUR` (`9.25 EUR` na solarze).
   - Przy `λ_tot = 0.0251`, pełne `180 MW` ma dodatni krańcowy zysk już od **`|S| ≈ 7.0–7.5 EUR`**. Podniesienie `SIZE_C_AT_180` z `24.0 → 32.0–36.0` (przy zachowaniu `dz = 3.0`!) dobija do **pełnych `±180 MW` już przy `|S| = 8.0–8.6 EUR`**, mocno podbijając **p95 dzienny (`+€200k..+€280k`)** i szansę na dogonienie podium w 75 rund!
3. **`LAM_DAY = 0.90` i zdławione `DAY4` (`0.42×` + zaszumione `dm2_eth`):**
   - Aby odrobić `+€2M` w ~75 rund, potrzebujemy **mocnych całodniowych dni kierunkowych** (`+€150k..+€280k`), a nie tylko pojedynczych godzin.
   - `LAM_DAY = 1.00` (1 liczba!) dało w audycie Krzysztofa **`+€177k..+€223k`** (`t_diff = +1.51..+2.03`, `12/17` mies. na plus) i naturalnie podnosi dzienną dźwignię.
   - W `DAY4` wciąż siedzi czysty szum `dm2_eth` (`r = −0.014` w `May–Nov`, samo usunięcie to **`+€118k` ALL / `+€122k` May–Nov** za darmo!).
4. **Dwa realne bugi techniczne w V11 (`src/strategy.py` + `src/live.py`):**
   - **Bug A (`src/strategy.py`, linia 694 vs 810):** w `predict_components()` jest `CROWD_SCALE * crowd_base * crowd_health` (`1.25×`), ale w `fit_settlement()` nadal odejmuje `1.00 * crowd_base * crowd_health` (`crowd_eff_tr`) — `HR7` i `DAY4` douczają się na brakującym `0.25 * crowd_eff` i dublują sygnał!
   - **Bug B (`src/live.py`, linia 653):** mimo że V11 wyłączył Engine 4 (`REV_SCALE = 0.0`), `play()` **nadal wysyła `get_forecasts()` na hot-path, czeka na niego do `1.5s` i zapisuje do SQLite przed `submit_orders()`**, marnując 1 z 4 slotów HTTP i opóźnienie na dane, których V11 w ogóle nie używa!

---

## 2. Konkretny patch „V11.5 Win-or-Bust Turbo Sniper” (5 chirurgicznych zmian, <15 linijek!)

> **Zasada na ostatnie 25 minut:** Zrobić **JEDEN** szybki test walk-forward (15s na `604d` + `May–Nov 2027` + `Jun–Aug 2028`, porównując `FB26`, `FB45`, **`p95 Day`** i `Worst Day`) i **JEDEN** czysty deploy — **nie restartować bota kilka razy** (każdy restart to strata 1–2 rund!).

### Zmiana 1 (P0 — darmowy prawy ogon, 1 liczba w `src/strategy.py` linia 165)
```python
LIMIT_GUARD_EUR = 120.0  # było 45.0 — odblokowuje 46/46 jesiennych szpilek BUY (+53..+66 EUR/MWh!)
```
- **Ryzyko:** praktycznie zerowe (`0/46` złych wypełnień, nadal chroni przed fat-fingerem).
- **Upside:** pełne `180 MW` na jesiennych scarcity spike'ach `Sep–Nov 2028`.

### Zmiana 2 (P0 — czysta wypukłość „win or bust”, 2 liczby w `src/strategy.py` linie 87 i 160)
```python
LAM_DAY = 1.00           # było 0.90 (+177k..+223k WF, mocniejsze pełnodniowe strzały kierunkowe)
SIZE_C_AT_180 = 32.0     # było 24.0 (przetestować 28.0 / 32.0 / 36.0 przy dz=3.0; pełne 180 MW od |S|=8.6 EUR!)
```
- **Uczciwy tradeoff:** podbija dzienną wariancję i Worst Day (`−€317k → ~−€360k`), może lekko obniżyć `FB45` o `~5–8%`, ale **znacząco podnosi `p95 Day` i `P(+€2M w 75 rundach)`** bez dotykania ujemnego szumu `< 3 EUR`!

### Zmiana 3 (P0 — naprawa spójności `CROWD_SCALE` w `fit_settlement`, 1 linijka `src/strategy.py` linia 694)
```python
crowd_eff_tr = CROWD_SCALE * tr["crowd_base"] * tr["crowd_health"]
```
- Spójne z linią 810; `HR7` i `DAY4` uczą się na prawdziwym rezyduum po `1.25 * E1`.

### Zmiana 4 (P0 — darmowe przyspieszenie hot-path w `src/live.py` linia 653, ~3 linijki)
- Skoro `REV_SCALE == 0.0`, **nie odpalać `fut_rev = executor.submit(_soft_fetch_revisions, ...)` przed `submit_orders()`** (zwalnia 1 z 4 połączeń i usuwa do `1.5s` czekania + zapis SQLite z hot-path, gwarantując ~100% trafionych rund w finałowym sprincie!).

### Zmiana 5 (P1 — tylko jeśli przejdzie 15s test WF na `604d` + `Jun–Aug28`):
1. **W `DAY` (`src/strategy.py` linia 109):** usunąć szum `dm2_eth` (`DAY_ORTH_COLS = ("day_mean_res_gap", "day_mean_dW4", "day_min_util")`), ustawić `SEASON_WEIGHT_FLOOR = 0.15` (z `0.25`) i przetestować `DAY_ORTH_SCALE: 0.42 → 0.60` (czystszy całodniowy sygnał na jesień!).
2. **Podłoga `HEALTH_FLOOR: 0.50 → 0.65`:** tylko jeśli na `Jun–Aug 2028` nie pogarsza wyniku — w ostatnich 75 rundach nie chcemy, żeby po chwilowej zadyszce `E1` zszedł na pół gwizdka, gdy potrzebujemy pełnych 180 MW.
3. **Refit cadence (`src/live.py` linia 475):** przetestować `+24h → +168h` (w audycie Krzysztofa rzadszy refit zmniejszył szum wag Ridge'a i dał `+€547k`).

---

## 3. Czego BEZWZGLĘDNIE NIE ROBIĆ w ostatnich 25 minutach

- **NIE włączać z powrotem Engine 4 (`REV_SCALE > 0`)** bez sprawdzenia, czy pojedyncze `rev_load_1_17` nie odwróciło się tak samo w `Jun–Aug 2028` (4 kolejne miesiące inwersji `r = −0.16` to twardy sygnał, że rywale tam weszli).
- **NIE obniżać `DEADZONE_EUR` z `3.0` w dół** (np. do `1.0` czy `0.0`) w pogoni za „większą agresją” — handel poniżej `€3` ma **ujemne EV (`−€409k` live)**; w trybie win-or-bust podnosimy dźwignię (`SIZE_C = 32`, `LAM_DAY = 1.0`, `LIMIT_GUARD = 120`) **wyłącznie na dodatnim EV!**
- **NIE wracać do pasywnych drabinek** (V3/V4) ani do V8/V9/V9.5 — V11 już je wszystkie bije na 604 dniach i w lecie 2028.
- **NIE robić wielu deployów pod rząd** — 1 szybki test 15s (`V11` vs `V11.5`: `GUARD=120 + LAM_DAY=1.0 + C=32 + fit_scale + no_hot_rev`), 1 deploy i nie dotykać do 08:00 CET!

---

## 4. Zestawienie ewolucji modeli (`V8 → V11`)

| Wersja | Kluczowa zmiana | Wynik WF (`FB26` / `FB45`) | Ocena pod ostatnie 25 min („win or bust”) |
|---|---|---|---|
| **V8** (`87d080d`) | Self-debias `crowd`, `f1+f2` rev, `15·\|S\|` | 433d: `+4,932k` / `+2,912k` | Przestarzały (słaby latem, bug self-debiasingu) |
| **V9** (`c210b1b`) | Letni `phys_dev`, seasonal kernel, `DAY4` | 433d: `+5,417k` / `+3,288k` | Dobra baza letnia, ale przesterowany E4 |
| **V9.5** (`9b75c45`) | Pełny `spread_pure`, `exp` outage, `1.20×` solar Kelly | 528d: `+6,314k` / `+3,355k` (`Spr28 −48k`) | E4 `1.0×` psuje 2028 |
| **V10** (`d1c24be`) | E4 `REV_SCALE=0.42 / ±11` | 528d: `+7,125k` (`t=+3.70`) / `+4,565k` | Zbyt defensywny w `Jun–Aug 28` po inwersji E4 |
| **V10.5** (`6230c76`) | **Zero-scan `live.py`**, pon. `0.5×`, E4 `0.25` | 604d: `+6,695k` (`t=+3.35`) / `+3,973k` | Krytyczna naprawa uptime'u, E4 nadal lekko szkodził |
| **V11** (`1dd341d`, **LIVE**) | **`1.25·E1`, `REV=0`, `dz=3.0`, `c=24.0`** | **604d: `+7,050k` (`t=+3.53`) / `+4,502k`** (`Jun–Aug28 +300k`) | **Najlepsza baza live** — ale wciąż blokuje szpilki (`GUARD=45`) i zostawia MW na `\|S\|=6..9` |
| **→ V11.5 (propozycja)** | V11 + `GUARD=120` + `LAM_DAY=1.0` + `C=32` + bugfix `CROWD_SCALE` w fit + wycięcie `fut_rev` z hot-path | *Do 15s testu na `604d`* | **Maksymalna pozytywna wypukłość na finałowe 75 rund!** |

---

## 5. Log iteracji `tomek.md`
- **Iteracja 1 (`07:03 CET`, V9):** Forensics rywali (`/screen/data`), wykrycie 40.9% pustych rund w `live.py` *(naprawione w V10.5!)*, tłumik poniedziałkowy *(wdrożony w V10.5!)*.
- **Iteracja 2 (`07:14 CET`, V10):** Porównanie V8/V8.5/V9/V9.5/V10, werdykt za V10.
- **Iteracja 3 (`07:34 CET`, V11):** Audyt **V11 (`1dd341d`)** pod czystą strategię turniejową **„win or bust”** w ostatnich 25 minutach (~75 rund): wykryto 2 bugi w V11 (`CROWD_SCALE` pominięte w `fit_settlement` linia 694; nieużywane `fut_rev` wciąż blokuje hot-path `live.py`) oraz 3 najmocniejsze dźwignie prawego ogona o dodatnim EV (`LIMIT_GUARD_EUR = 120`, `LAM_DAY = 1.00`, `SIZE_C_AT_180 = 32` przy `dz = 3.0`, opcjonalnie usunięcie `dm2_eth` z `DAY4`).
