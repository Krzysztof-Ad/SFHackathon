# Analiza live V10 (`main`, `d1c24be`) + Porównanie V8 / V8.5 / V9 / V9.5 / V10 + Forensics Rywali (`tomek.md`)

**Aktualizacja:** `2026-11-29 ~07:14 CET` (`~45 min` do końca gry, końcówka fazy **Lato–Jesień 2028**, scoreboard zamrożony na **Round 1230 / `2028-05-14`**).  
**Aktualny model na `main`:** **V10 (`d1c24be`)** — *V9.5 + Variance-Balanced Engine 4 (`REV_SCALE = 0.42`, `REV_OUT_CLIP = ±11 EUR`)*.  
**Zakres pliku:** Czysta analiza i poprawki pod kolejną iterację (`V10.5`) — bez edycji kodu produkcyjnego.

---

## 1. Werdykt: z którego modelu najlepiej teraz korzystać?

**Jednoznacznie: `V10` (`d1c24be`) — i NIE wracać do V9, V9.5 ani V8.**

Dlaczego `V10` miażdży wszystkie poprzednie wersje (zwłaszcza w aktualnym okresie **Maj–Listopad 2028**):
1. **W `V8` (`87d080d`)** brakowało letniej fizyki dobowej (sierpień 2027 stracił `−€560k`), `da_res_curv` odwróciło się latem, a `rev_model` wyrzucał letnie rewizje z 2027 i nie miał pełnego self-debiasingu w `HR7`/`DAY3`/`rev_model`.
2. **`V8.5` (`research/v8.5.md`, `bbbbd5f`)** nie był osobnym wdrożonym modelem — to dokument z 4 poprawkami, które zostały w 100% wdrożone bezpośrednio na bazie V9 jako **`V9.5` (`9b75c45`)**.
3. **`V9` (`c210b1b`)** naprawił lato (`Aug: −€560k → +€114k`, 11/11 dodatnich miesięcy), ale wciąż miał bug self-debiasingu w 3 Ridge'ach i przesterowany Engine 4 (`1.0×`).
4. **`V9.5` (`9b75c45`)** domknął wszystkie 4 poprawki z `v8.5.md` (`spread_pure` w `HR7`/`DAY4`/`rev_model`, `own_results` na hot-path, zanik `exp(-dt_h/24h)` + `1.25× NUC` w Engine 5, płynny deadzone + `1.20×` boost na podłodze solarnej `util < 0.25`), **ale zostawił Engine 4 w skali `1.0×` (`clip ±22 EUR`, `std ~10–12 EUR`)**, który zagłuszał bazę V9.5 i dał **`−€48k` na Wiośnie 2028 (`−€264k` w maju!)**.
5. **`V10` (`d1c24be`)** zachowuje **100% V9.5** i dokłada idealne wyważenie wariancji Engine 4 (`REV_SCALE = 0.42`, `REV_OUT_CLIP = ±11 EUR`), co dało:
   - **`+€811k` więcej** na 528 dniach (`+€6,314k → +€7,125k`),
   - **`+€1,210k` więcej (+36%!)** pod podwójnym feedbackiem `FB45` (`+€3,355k → +€4,565k`),
   - **`+€953k` zwrotu** na świeżej OOS Wiośnie 2028 (`−€48k → +€905k`),
   - **`+€2,960k` (`t = +2.88`)** w analogu końcówki `May–Nov 2027` — **bijąc #1 Els Quantre Fantàstics (`+€2,686k`, `t = +2.80`) przy niemal zerowej korelacji (`r = +0.057`) z podium!**

### Tabela porównawcza: V8 vs V8.5 vs V9 vs V9.5 vs V10

| Wersja (commit) | Kluczowe zmiany | Base 433d (`FB26` / `FB45`) | Full 528d z rewizjami (`FB26` / `FB45`) | OOS Wiosna 2028 (`Mar–May`) | Analog `May–Nov 2027` | Największe wady / status |
|---|---|---:|---:|---:|---:|---|
| **V8** (`87d080d`) | Self-debias `crowd`, `f1+f2` rev, `all_end_24h`, linear Kelly `15·\|S\|` | `+€4,932k` (`t=+2.97`) / `+€2,912k` | — *(bez seasonal kernel)* | przesterowany E4 | `+€1,900k` (`t=+1.92`, Aug `−€544k`) | Słaby latem, `da_res_curv` ujemne latem, niedomknięty self-debiasing |
| **V8.5** (`bbbbd5f`) | *Tylko dokument `research/v8.5.md`* (4 sugestie) | — | — | — | — | **Brak kodu** — w całości wchłonięte do **V9.5** |
| **V9** (`c210b1b`) | `diurnal phys_dev` (`+0.75`), seasonal cosine kernel, `eve_solar_drop`, `DAY4`, coalesced `rev_model`, `HEALTH_FLOOR=0.50` | **`+€5,417k`** (`t=+3.25`, `11/11` mies.) / `+€3,288k` | — | przesterowany E4 | `+€2,443k` (`t=+2.57`, Aug `+€114k`) | Niedomknięty self-debiasing w Ridge'ach, płaski overhang, E4 `1.0×` |
| **V9.5** (`9b75c45`) | V9 + wszystkie 4 poprawki z `v8.5.md`: pełny `spread_pure`, `own_results` hot-path, `exp`+`NUC` outage, `1.20×` solar Kelly | `+€5,546k` *(+€129k lato, +€172k FB45)* | `+€6,314k` (`t=+3.02`) / `+€3,355k` | **`−€48k`** (`May −€264k`!) | silna baza, ale E4 za głośny | **Engine 4 (`1.0×`, `±22`) zagłusza bazę V9.5!** |
| **V10** (`d1c24be`, **LIVE**) | **V9.5 + `REV_SCALE = 0.42` / `REV_OUT_CLIP = ±11 EUR`** | jak V9.5 (top baza) | **`+€7,125k` (`t=+3.70`) / `+€4,565k`** | **`+€905k` (`+€953k` vs V9.5!)** | **`+€2,960k` (`t=+2.88` > #1 Els!)** | **NAJLEPSZY MODEL** — zostały 3 małe, czyste poprawki na V10.5 (poniżej!) |

---

## 2. Co JESZCZE zostało nienaprawione w V10 (`d1c24be`) — konkretne poprawki na V10.5

Po dokładnym audycie linii kodu V10 ([src/live.py](src/live.py), [src/strategy.py](src/strategy.py)) **4 z 6 wcześniejszych problemów zostały już pięknie naprawione w V9.5/V10**, ale **3 konkretne rzeczy wciąż czekają** — w tym **P0 odpowiedzialne za 40% pustych rund!**

### Poprawka P0 (KRYTYCZNA — `src/live.py`, linie 551–554 i 821): Wyeliminować 40% opuszczonych rund (`0.00 EUR`)!
W kodzie V10 (`d1c24be`) **`sync_cold_path()` nadal nie zostało odchudzone**:
- Na **każdym ticku pętli** (linia 802 → 551–554) bot wciąż wczytuje z SQLite i parsuje `json.loads()` dla:
  - wszystkich wierszy `live_revisions`,
  - wszystkich **~30,000** wierszy `live_market` (`outlook_json`),
  - wszystkich **`1,230+`** wielkich JSON-ów z tabeli `results` (`_load_own_fills_from_db()` dodane w V8 dokładnie w okolicach rundy 1209, kiedy skoczyły puste rundy z `2.3%` na **`40.9%` — 9/22 rund = `0.00 EUR`**!).
- Do tego linia 821 nadal śpi nawet **`8.0s`** po wysłaniu rundy (`delay = max(0.3, min(8.0, rem_now - 0.5))`).

**Chirurgiczny patch (~20 linijek w `src/live.py`, ZERO ryzyka dla modelu V10):**
1. **Cache `_own_fills` w pamięci:** wczytaj `_load_own_fills_from_db()` **tylko raz przy starcie** w `__init__`, a w `collect_result()` (gdy `complete=True`) dopisuj w pamięci wyłącznie wypełnienia tej jednej nowej rundy.
2. **Dirty-flag w `sync_cold_path()`:** wywołuj `_load_commodities_from_db()` / `_load_revisions_from_db()` / `_load_live_from_db()` **tylko jeśli backfill lub commodities faktycznie zapisały nowe wiersze** (nigdy na pustym ticku!).
3. **Budżet czasu i krótszy sleep:** pomijaj `sync_cold_path()` gdy `deadline_mono is None` (przerwa między rundami) albo `(deadline_mono - time.monotonic()) < 5.0`, i obniż max `delay` w linii 821 z `8.0s` do **`2.0s`**.
- **Szacowany zysk na ostatnie ~45 min (~135 rund):** **`+€400k..+€1.2M`** samego odzyskanego uptime'u bez zmiany ani jednego parametru V10!

---

### Poprawka P1 (`src/strategy.py`, linie 541–588 i 795 — wciąż obecna w V10): Wyciągnąć `phys_diurnal` spod `crowd_health`
W V10 letni profil fizyczny `0.75 * EWM_30d(phys_dev)` (`+€12` południe / `−€8` noc) nadal siedzi **wewnątrz `crowd_base` (linia 550)**, więc w linii 795 (`pred_sp = crowd_base * crowd_health`) jest **tłumiony do 50% za każdym razem, gdy tłum obróci się latem!**
- **Patch (~8 linijek):** policzyć `crowd_resid` (tylko tłum) i `phys_diurnal` (`0.75 * p_dev`) osobno, `crowd_health` liczyć wyłącznie na `crowd_resid`, a w `predict_components()` (i w `fit_settlement()` jako `crowd_eff_tr`) składać:
  ```python
  crowd_eff = full["crowd_resid"] * full["crowd_health"] + full["phys_diurnal"]
  ```
- **Zysk:** chroni cały letni `+€12` solarny profil fizyczny (źródło przewagi Els/Meow w Lecie 2027) przed zduszeniem podczas letniego flipu tłumu.

---

### Poprawka P2 (`src/strategy.py`, linie 920 i 144–158): Górny klif `util > 0.45` w Kelly + paliwa w `DA_BASE_COLS` + poniedziałkowy tłumik
1. **Dampener na stromych klifach `util > 0.45` (1 linijka w `build_convex_orders()`, linia 920):**
   - V9.5/V10 dodał świetny **`1.20×` boost na płynnej podłodze solarnej (`util < 0.25`)**, ale zostawił pełne `1.0×` (`16.0`) na stromych klifach `util > 0.45`, gdzie realny `λ_DA` rośnie z `0.002` do `0.014–0.018` (stąd nasze pojedyncze ciosy `−€250k..−€337k` i `std €126k` vs Meow `€74k`!).
   - **Zmiana:** `mult = 1.20 if u < 0.25 else (0.78 if u > 0.45 else 1.0)` — 1 linijka, tnie ogony strat na klifach przy zerowej stracie letniego solaru.
2. **Kotwica `DA_BASE_COLS` (linia 144) + szerszy guard na dużych sygnałach:** dodać `gas`/`coal`/`co2` (pobierane i tak codziennie w `live.py`) oraz przetestować `LIMIT_GUARD = 60 EUR` przy `|S| > 10` (ochrona przed ominięciem uciekających dni ogonowych).
3. **Poniedziałkowy bezpiecznik `m_erl_pm` (linia 607):** przetestować `0.5×` na `m_erl_pm` w poniedziałki (`dayofweek == 0`), bo 4 z naszych Top 15 najgorszych dywergencji względem Top 3 to poniedziałki po niedzielnym poranku solarnym (`03-13 −242k`, `04-17 −92k`, `05-01 −143k`, `05-08 −71k`).

---

## 3. Referencyjne dane z live scoreboardu (`/screen/data`, zamrożone na Round 1230 / `2028-05-14`)

- **Tabela:** `#1 Els` **+€7.37M** | `#2 bahnaci.cz` **+€6.80M** | `#3 Meow` **+€6.53M** | **`#4 2Good2BeTrue` +€4.77M** (`−€1.77M` do podium, `+€538k` nad `#5 Gaians +€4.23M`).
- **Kiedy rywale zarabiali:**
  - **Els (`corr = 0.017` z nami):** `+€2.67M` w Lecie 2027 (`Jun–Aug`) + znów `+€419k` w 14 dni maja 2028.
  - **Meow (`corr = 0.45` z nami, `0.64` z bahnaci):** `+€1.92M` w Lecie 2027, najniższa zmienność (`std €74k/d`).
  - **bahnaci.cz:** `+€3.43M` jesienią–zimą `2027-09..2028-01`, `−€758k` w kwietniu 2028.
  - **2Good2BeTrue:** **`+€2.95M` w `2027-12..2028-05-14` (najwięcej w całej stawce!)**, aktywne tempo ostatnich 51 rund **`+€22.5k/d`** (`p95 +€195k`) — jedyną kotwicą były **9/22 opuszczonych rund (`0.00 EUR`)** od rundy 1209.

---

## 4. Log iteracji `tomek.md`
- **Iteracja 1 (`07:03 CET`, baza: V9 `c210b1b`):** Forensics rywali z `/screen/data`, wykrycie 40.9% opuszczonych rund od V8, 4 poprawki pod V9.5.
- **Iteracja 2 (`07:14 CET`, baza: V10 `d1c24be`):** Pełne porównanie `V8 / V8.5 / V9 / V9.5 / V10`. **Werdykt: zostać na `V10` (`d1c24be`)** (`+€7,125k`, `t=+3.70`, `May–Nov +€2,960k` > `#1 Els`), wdrożyć natychmiast **P0 (`src/live.py` — usunąć skan 1,230 JSON-ów w `sync_cold_path()` i `8s` sleep, żeby zatrzymać 40% pustych rund!)**, a w drugiej kolejności **P1 (`phys_diurnal` poza `crowd_health`)** i **P2 (`0.78×` klif `util > 0.45`)**.
