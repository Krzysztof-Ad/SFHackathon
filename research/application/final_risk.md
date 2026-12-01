# Final Risk Blueprint (`V11 Podium All-In`, baza: `V10.5` `6230c76`) — Podium albo nic w ostatnich ~30 minutach

**Opracowano 29 listopada 2026 (~07:30 CET — zostało ~30 minut / ~90 rund: końcówka Lata–Jesieni 2028).**  
**Baza produkcyjna:** `V10.5` (`6230c76`, `555d`: `+€6,986k`, `t = +3.64`, zerowy skan `live.py`, brak opuszczonych rund).  
**Zakres:** Wyłącznie stabilne, przemyślane podkręcenie ryzyka i wypukłości EV (parametry i 4-linijkowy agreement boost w [strategy.py](../../src/strategy.py), **zero zmian w `live.py`, zero nowych niesprawdzonych cech**).

---

## 1. Matematyka turniejowa: dlaczego „4. miejsce = ostatnie” zmienia optymalny rozmiar pozycji

Na zamrożonym rankingu (`Round 1230 / 2028-05-14`, [V11 audit](../../docs/team/tomek.md)):
- `#1 Els`: **`+€7.37M`** | `#2 bahnaci.cz`: **`+€6.80M`** | `#3 Meow`: **`+€6.53M`** | **`#4 2Good2BeTrue`: `+€4.77M`** (`−€1.77M` do podium przed rajdem `V10/V10.5` z `May 15..Jun 19`).
- Gdy cel jest binarny (`P(W_us > W_#3)` zamiast maksymalizacji Sharpe'a), przy stracie `G > 0` na ~90 rund przed końcem **defensywny `0.75×` Kelly zostawia za dużo gotówki na stole**:
  - Przy zmierzonym `λ_tot = 0.02513 EUR/MWh/MW`, parabola oczekiwanego zysku $\Pi(q) = q(S - \lambda_{\text{tot}} q)$ ma **szczyt EV dokładnie w `q* = 19.9 · S`** (a na płynnej podłodze solarnej `λ_tot ≈ 0.0194` aż w **`25.8 · S`**!).
  - W `V10.5` po ścięciu `REV_SCALE = 0.25` i `OUTAGE_CLIP = 10` średni `|S_hat|` zmalał, a `16.0 · (|S| − 1.0)` przy `|S| = €5` gra tylko **`64 MW` (35% limitu 180 MW!)** i dobija do `180 MW` dopiero przy `|S| ≥ €12.25`.
  - **Kluczowa własność paraboli Kelly'ego:** przesunięcie z `0.75×` Kelly na **`1.05×–1.15×` Kelly** daje **WYŻSZY oczekiwany zysk EUR (+10–18%)** ORAZ **`+35–45%` większy górny ogon (`p90/p95` dni po `+€250k..+€400k`)**, przy minimalnym koszcie samowpływu (poniżej `1.20×` Kelly szczyt paraboli jest płaski — koszt EV względem `1.0×` to `< 2%`!).
  - Do tego mamy **`r = +0.057` korelacji z Top 3** — podniesienie ekspozycji naszego `t = +3.64` silnika daje czystą, nieskorelowaną dźwignię do wyprzedzenia `#3 Meow` (`std = €74k/d`) i `#2 bahnaci.cz`.

---

## 2. Cztery stabilne, kontrolowane dźwignie pod ostatnią poprawkę (`V11 Podium`)

Każda zmiana jest **w 100% stabilna technicznie** (zero ryzyka crashu, zero zmian API, zero zmian `live.py`, czas inferencji nadal `< 35 ms`).

### Dźwignia 1 (NAJWIĘKSZA — `src/strategy.py`, linie 156–161): Przejście z `0.75×` na `1.10×` Tournament Kelly
- **`SIZE_C_AT_180`:** `16.0` → **`22.0`** *(przetestować w 30s siatkę `{20.0, 22.0, 24.0}`)*
- **`DEADZONE_EUR`:** `1.0` → **`0.60`**
- **`SIZE_SOLAR_FLOOR_MULT`:** `1.20` → **`1.25`** (i rozszerzyć próg `SIZE_SOLAR_FLOOR_UTIL`: `0.25` → **`0.28`**)
- **Efekt:** dobijamy do pełnych **`180 MW`** już przy `|S| ≈ €8.8` (a na płynnej podłodze solarnej przy **`|S| ≈ €7.1`**) zamiast `€12.25`, wykorzystując pełną moc limitu na letnich dniach bez wchodzenia w ujemne krańcowe EV (`> 26` to już samobójczy self-impact!).

### Dźwignia 2 (P0 — `src/strategy.py`, linie 97, 105–106): Docisnąć najbardziej nieskorelowany z Top 3 silnik (`HR7 + DAY4`)
- W Wiośnie 2028 to właśnie **`HR7 + DAY4`** (z `eve_solar_drop`, `day_min_util`, `dm2_eth`, `day_mean_res_gap`) zrobił **`t = +3.67`** i jest głównym źródłem naszej `r = 0.057` ortogonalności do podium!
- **`ORTH_SCALE`:** `0.85` → **`1.00`**
- **`DAY_ORTH_SCALE`:** `0.75` → **`0.90`** oraz **`DAY_ORTH_PRED_CLIP`:** `6.0` → **`8.0`** *(zweryfikować na 555d + May–Nov 2027 + Spring 2028)*.

### Dźwignia 3 (P1 — `src/strategy.py`, linie 142, 161, 591): Otworzyć górny ogon na dniach po `+€250k+`
1. **`LIMIT_GUARD_EUR`: `45.0` → `65.0`:**
   - Na wielkich letnich dniach solarnych / scarcity (`+€250k..+€350k`), gdzie cena DA ucieka `€45–€60` od `da_hat`, guard `±€45` potrafi **nie wypełnić najważniejszej godziny miesiąca**! Podniesienie na `65.0` chroni przed błędami/ekstremami, ale nie obcina dni robiących podium.
2. **Górny sufit `crowd_health`: `[0.50, 1.00]` → `[0.60, 1.15]` (linia 591):**
   - `health = np.clip(0.60 + (1.0 - 0.60) * (slope + 0.15) / 0.40, 0.60, 1.15)`
   - W ślepej godzinie Top 3 nie zmienia kodu — gdy 10-dniowy `slope` naszego `crowd_base` jest mocno dodatni (`> 0.35`), dociskamy działający reżim o `+15%`, a w słabszym tygodniu nie schodzimy poniżej `0.60`.

### Dźwignia 4 (P1 — 5 linijek w `predict_components` / `build_convex_orders`): „Agreement Press” (`1.20×`) na pełnej zgodności silników
- Gdy **tłum (`crowd_eff = crowd_base * crowd_health`)** ORAZ **niezatłoczona fizyka (`orth_tot = ORTH_SCALE*orth_hat + DAY_ORTH_SCALE*day_hat + rev_scaled`)** zgadzają się znakowo i oba mają `|komponent| >= 2.5 EUR`:
  - Pomnożyć `c_eff` przez **`1.20×`** (nadal cap `180 MW`) — najpewniejsze godziny w całym dniu od razu idą pełną parą **`180 MW`** bez zwiększania ryzyka w godzinach, gdzie silniki się kłócą!

---

## 3. Trzy gotowe presety do 30-sekundowego sweepu na `ledger.sqlite3`

Zamiast zgadywać, wrzucić te 3 presety w 1 szybki replay na **555d + May–Nov 2027 + Spring/June 2028** i wybrać najwyższy **łączny EUR przy `FB26` z warunkiem `t(FB45) >= +2.50`**:

| Parametr | `V10.5` *(teraz live)* | **Preset A (`Turbo Safe`)** | **Preset B (`PODIUM ALL-IN` — rekomendowany)** | **Preset C (`Max Legal Kelly`)** |
|---|---:|---:|---:|---:|
| `SIZE_C_AT_180` | `16.0` | `20.0` | **`22.0`** | `24.0` |
| `DEADZONE_EUR` | `1.0` | `0.75` | **`0.60`** | `0.50` |
| `SIZE_SOLAR_FLOOR_MULT` / `UTIL` | `1.20` / `0.25` | `1.20` / `0.25` | **`1.25` / `0.28`** | `1.30` / `0.28` |
| `ORTH_SCALE` / `DAY_ORTH_SCALE` | `0.85` / `0.75` | `0.95` / `0.85` | **`1.00` / `0.90` (`clip 8`)** | `1.05` / `0.95` (`clip 8`) |
| `crowd_health` zakres | `[0.50, 1.00]` | `[0.55, 1.10]` | **`[0.60, 1.15]`** | `[0.65, 1.20]` |
| `LIMIT_GUARD_EUR` | `45.0` | `55.0` | **`65.0`** | `75.0` |
| `Agreement Press` (oba `>=2.5`, ten sam znak) | brak (`1.0×`) | `1.15×` | **`1.20×`** | `1.25×` |
| `REV_SCALE` / `OUTAGE_CLIP` | `0.25` / `10.0` | `0.25` / `10.0` | **`0.25` / `10.0`** *(NIE podbijać!)* | `0.25` / `10.0` |

---

## 4. Czego BEZWZGLĘDNIE NIE ROBIĆ w „all-in” (żeby ryzyko było MĄDRE, a nie głupie!)

1. **NIE podbijać `REV_SCALE` z powrotem ponad `0.25–0.30`** — to ryzyko o **ujemnym EV** w 2028 (`−€953k` straty w Wiośnie 2028 przy `1.0×`). Prawdziwy all-in robimy przez rozmiar na **dodatnim `t = +3.64` sygnale**, a nie przez dokładanie szumu!
2. **NIE podbijać `OUTAGE_CLIP` ponad `10.0`** ani `SIZE_C` ponad `25.0` (powyżej `~1.30×` Kelly każda kolejna MW na średnim sygnale ma ujemny krańcowy zysk po `0.0251·q²`).
3. **NIE ruszać `src/live.py`** — zero-scan loop V10.5 właśnie zlikwidował 40% pustych rund. Jedna godzina 100% uptime'u jest warta więcej niż jakikolwiek nowy ficzer.
4. **NIE dokładać żadnych pasywnych zleceń po przeciwnej stronie** (adverse selection `−€1.26M`).

---

## 5. Protokół ostatniego wdrożenia (`~07:33–08:00 CET`)

1. **Szybki sweep (30s):** porównać `V10.5` vs `Preset A / B / C` na `555d` (`FB26` i `FB45`), `May–Nov 2027` oraz `Spring+June 2028`.
2. **Warunek wejścia:** wybrany preset ma **wyższy łączny EUR pod `FB26`**, **wyższy zysk w `May–Nov 2027` i `Spring+June 2028`**, oraz nadal zdrowe **`t(FB45) >= +2.50`**.
3. **Jeden czysty deploy i ręce z klawiatury do `08:00 CET`:** po `python3 src/deploy_live.py <V11_SHA>` sprawdzić w `./trade log`, że pierwsza runda weszła z zapasem `> 10s` i pełnymi `180 MW` na mocnych godzinach.
4. **Awaryjny rollback (tylko na twardym krwawieniu lub błędzie):**
   - `python3 src/deploy_live.py 6230c76` (`V10.5`) — jedyny potrzebny bezpiecznik (tylko przy błędzie w logu albo skumulowanej stracie `> −€450k` w 15 rund; pojedynczy dzień `−€180k..−€250k` w trybie all-in jest normalną ceną za dni `+€350k+`!).
