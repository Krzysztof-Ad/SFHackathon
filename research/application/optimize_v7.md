# Analiza V7 (`origin/tomek`, `a05f4ff`) i konkretne kierunki optymalizacji (tylko sugestie)

**Opracowano 29 listopada 2026 (~06:12 CET)** na podstawie przeglądu kodu `V7 Aggressive Recency-Physical + V3 Meta-Turbo Switcher` (`git show a05f4ff:src/strategy.py`, branch `origin/tomek`) w zestawieniu z wynikami audytu danych [[application/update_v6]], [[application/forecast-accuracy-audit-and-regularization]] oraz live 180 MW [[application/v3-tight-ladder-and-tilt]]. Ten plik zawiera wyłącznie analizę i sugestie — bez modyfikacji kodu strategii.

---

## 1. Dlaczego V7 zaczął działać wyraźnie lepiej

V7 rozwiązuje **6 konkretnych problemów**, które wcześniej zabijały pinned V3 i profil `194d353` (`s_hat_coef.csv`) na fazie `180 MW`:

1. **Ważenie wykładnicze recency (`RECENCY_HALF_LIFE_DAYS = 120.0`)** w `_fit_v7_core`:
   - Zamiast zamrożonych współczynników z ery 60 MW (`s_hat_coef.csv` z lipca 2026) lub nieważonego V3 rozmytego przez 2023–2024 (zero-team), V7 dopasowuje zarówno 4 podmodele fizyczne, jak i bezpośredni ensemble spreadu oraz `balancing_law` z wagą na nowsze rundy.
2. **Dwuścieżkowy hybrydowy silnik spreadu (50% Path A + 50% Path B):**
   - **Path A (4 podmodele fizyczne: `load_err` i `wind_err` `80R/20H`, `solar_err` i `th_gap` `50R/50H` + regularyzowany HGB `lr=0.03, leaves=12, min_leaf=100, l2=30`)** jest **odporny na manipulację cenową rywali** (rywale nie zmieniają wiatru/słońca/loadu) i usuwa overfitting HGB na `wind_err` (`R² −0.0436 → +0.0205`).
   - **Path B (`40% Ridge + 30% Huber + 30% RegHGB`)** na ważonym recency spreadzie zawiera **pełną sezonowość (`doy_sin/cos`, `doy_sin2/cos2`)**, kontekst dzienny (`day_mean_*`), progi curtailmentu/scarcity (`u_low_20`, `u_mid_20_30`, `u_high_40`, `u_high_48`), interakcje `wind_x_util` / `solar_x_util` oraz skoki termiczne `th_jump_1d/3d`. Dzięki temu V7 łapie sezonową falę `load_err` (`R² = +0.118`), której live `s_hat_coef.csv` w ogóle nie widział.
3. **Czysto fizyczne lagi PIT (`_pit_physical_lags`) bez lagów cenowych w predyktorze spreadu:**
   - Lagi `r3/r7/r14/r30` i `dm1_morn_*_err` dotyczą błędów fizycznych, a nie zniekształconych przez tłum cen. Z kolei `pregate_sp24` nie przesuwa ślepo centrum przeciwko fizyce — działa wyłącznie jako **potwierdzenie tego samego znaku (`same-sign`)** w egzekucji.
4. **Selektywna egzekucja „No-Handbrake” świadoma fazy `180 MW` (`_build_v7_arrays`):**
   - Na płaskich/zaszumionych godzinach przy `180 MW` (`cap_mw > 90`): używa wag **back-loaded (`0.6 → 1.5`)**, wzmocnionego nachylenia krzywej **`1.30× _regime_lambda(util)`** i zdyscyplinowanego `MARGIN = 4.5 / (1 − β)`, ograniczając kwadratowy self-impact (`~€4.87/MWh` przy 180 MW).
   - Na godzinach z **potwierdzonym trendem (`|pregate_sp24| ≥ 8`, `|S_hat| ≥ 4`, ten sam znak)** lub **wysokim przekonaniem (`|S_hat| ≥ 14`)**: tnie marżę po właściwej stronie do `1.4–1.8`, podbija `β` (`0.52 → 0.58`), zawęża schodki (`k_scale = 0.60–0.70`, `REACH_CAP = 60`), a **przeciwną stronę odsuwa (`margin 7.5–8.5`) i ścina wolumen do `70%` (`OPP_CAP_FRAC = 0.70`)** — kończąc z samo-hedgowaniem na dużych ruchach.
5. **Brak błędnego midday buy biasu i ślepego `net_lean_c = +5`:**
   - V7 nie wyłącza sprzedaży w `10–15 UTC` (co w `194d353` łapało spadające noże wiosennego solaru) i nie podwaja ślepo wczorajszych stratnych pozycji.
6. **Ciągły Meta-Turbo Switcher (`w_agg ∈ [0.50, 1.00]`):**
   - Uczony OOF na dziennych kontrfaktycznych P&L (zgodność modeli `agree_frac`, `util`, `pregate_std24/7d`, `trend_agree_frac`), ogranicza wariancję w dniach rozjazdu modeli.

---

## 2. Konkretne kierunki optymalizacji V7 (priorytetyzowane sugestie)

### Kierunek 1 (Najwyższy priorytet na `180 MW`): Rozdzielenie horyzontu recency — wolna fizyka (`HL = 180–365d`) + szybki moduł crowd-residual (`HL = 8–12d`)

- **Co dziś ogranicza V7:** W `_fit_v7_core()` jedno `RECENCY_HALF_LIFE_DAYS = 120.0` obsługuje wszystko naraz.
  - `120 dni` jest **za wolne** na adaptację do skoku `60 → 180 MW` i szybkich refitów rywali (nowa faza ma małą wagę przez pierwsze ~50–60 dni symulowanych).
  - Jednocześnie samo skrócenie globalnego HL do `10–15 dni` zniszczyłoby podmodele fizyczne (zwłaszcza roczną falę `load_err`).
- **Sugestia:**
  1. Zostawić długie `HL_phys = 180–365d` dla 4 podmodeli fizycznych (`load_err, wind_err, solar_err, th_gap`), które nie zależą od tłumu.
  2. Dodać lekki, szybki moduł **Crowd-Residual (`HL_crowd = 8–12d`)** uczony na oczyszczonym z fizyki rezyduum:
     $$R^{\text{rivals}}_t = (P_{\text{settle},t} - P_{\text{DA},t}) - 0.01963 \cdot (\varepsilon_{\text{load},t} - \varepsilon_{\text{wind},t} - \varepsilon_{\text{solar},t} - 0.5\varepsilon_{\text{th},t}) + 0.01843 \cdot Q_{\text{us},t}$$
     z niskowymiarową bazą (`h_0..23`, poziom dzienny, `S_pub_proxy`, `solar_cf`, `wind_cf`, `util`), i dodawać $\hat{R}^{\text{rivals}}_t$ do `pred_sp_v7` (z automatycznym resetem/przycięciem wag przy zmianie limitu `60 → 180 MW`).
  3. To łączy siłę fizyki V7 z szybkością adaptacji `resid_block.py` / `v3_anticrowd_blaster.py` (zamiast wybierać jedno albo drugie).

---

### Kierunek 2: Domknięcie 4 luk feature'owych w `build_feature_matrices()` (bez nowych kosztów lub z już pobieranych feedów)

1. **Nieliniowe krzywe biasu dostawców w `%` mocy zainstalowanej (z [[application/update_v6]] §1):**
   - V7 podaje liniowe `wind_cf`, `solar_cf` i `*_diff_da` do Ridge oraz płytkiego HGB (`max_leaf_nodes=12`).
   - **Sugestia:** Dodać jawne cechy nieliniowe skalowane mocą zainstalowaną (kluczowe w 2026–2027 po wzroście solaru `+40%+`):
     - `w_cf_parabola = (wind_cf - 0.27)**2` oraz `w_cf_high40 = max(0, wind_cf - 0.40)` (łapie odwróconą parabolę `W_err`: `+47 → +1,034 → +196 MW`),
     - `wind_f1_m_f4_cf_x_wcf = ((wind_f1 - wind_f4) / wind_installed_mw) * wind_cf` (łapie odwrócenie znaku `f1 vs f4` o `1,900 MW` przy silnym wietrze),
     - `s_cf_high50 = max(0, solar_cf - 0.50)` oraz `solar_f1_m_f4_cf_x_scf` (łapie odwrócenie `S_err` z `−372 MW` na `+166 MW` i rozjazd `1,270 MW` między `f1` a `f4` przy wysokim słońcu),
     - 12 dummy miesięcznych (lub harmoniczne + `load_f2 - load_f1`) oraz przesunięcie/krzywiznę `load_f4` dla `load_err`.
2. **Usunięcie `.fillna(0.0)` na granicach doby (`h=0, 23`) + dodanie 4 krzywizn (`curv = fwd - bwd`):**
   - W `a05f4ff` linie 421–426 nadal zerują brzegowe rampy (`.diff().fillna(0.0)`). Audyt [[application/forecast-providers-and-renewables]] pokazał, że samo zachowanie `NaN` na granicach + 4 krzywizny (`da_{res,load,solar,wind}_curv`) poprawia OOS stressed P&L w obu połówkach.
3. **Rewizje ważone `DA_WEIGHTS` + dzienna średnia rewizji (`day_rev_res_1_9`) + wyrzucenie szumu `1_17`:**
   - W `compute_revisions_from_rows` V7 uśrednia dostawców równo (`mean`) i dokłada słabe `rev_*_1_17`.
   - **Sugestia:** Liczyć `rev_{load,wind,solar,res}_da_1_9` wagami `DA_WEIGHTS`, dodać `day_rev_res_1_9` (`r = +0.12..+0.18` ze spreadem) i przetestować usunięcie `rev_*_1_17` (redukcja szumu w Ridge).
4. **Dwa niezatłoczone feedy nieobecne w V7:**
   - **PIT `thermal_notices` overhang (`tn_ending_12h_mw`, `tn_ending_24h_mw`, planowane postoje `lead > 48h` i jednostki `NUC`):** `r = −0.29..−0.36` z `th_gap` i `+0.16..+0.18` ze spreadem w 24H2 (obecnie V7 ma tylko `th_jump_1d/3d`).
   - **Turbulencja 15-minutowa (`m15_wind_f3_std`, `m15_wind_std`):** `r = −0.05..−0.11` ze spreadem, dostępna za darmo z tego samego `get_forecasts()`.

---

### Kierunek 3: Optymalizacja egzekucji V7 pod `180 MW` (ochrona przed adverse selection + większa asymetria)

1. **Zastąpienie kotwicy Safe V3 w Meta-Turbo bezpieczniejszym wariantem V7 (`META_MIN_WEIGHT = 0.50`):**
   - Obecnie w trybie `meta_turbo`, gdy switcher zmniejsza `w_agg` do `0.50`, miesza zlecenia V7 z **pasywną symetryczną drabinką Safe V3 (`±€4.5..€35`)**. Na `180 MW` właśnie ta pasywna przeciwna strona V3 dostawała ciężki adverse selection (`clearing < fair − €25` → średni spread `−€62/MWh` przy pełnym `180 MW` long).
   - **Sugestia:** Jako „bezpieczny” wariant dla Meta-Switchera użyć **V7 ze zmniejszonym `cap_fraction` (np. `0.45–0.65×`) lub z twardym limitem zasięgu pasywnej strony**, zamiast wracać do pasywnej drabinki V3.
2. **Mocniejsze cięcie strony przeciwnej (`OPP_CAP_FRAC`) i sufit na łapanie spadających noży:**
   - W `_build_v7_arrays()` na godzinach ataku (`trig_trend` lub `trig_conv`) strona przeciwna wciąż wystawia aż **`70%` capu (`126 MW`!)**.
   - **Sugestia:**
     - Zmniejszyć `OPP_CAP_FRAC` z `0.70` do **`0.20–0.35`** (lub `0.0` przy `|S_hat| ≥ 14` oraz przy silnym `trig_trend`).
     - Na pasywnych szczeblach wprowadzić **twardy cap dystansu od `pred_da`** (np. nie zostawiać dużych pasywnych kupn > `€20–22` poniżej `pred_da`, gdzie w `180 MW` dominuje adverse selection).
3. **Korekta dryfu kotwicy DA (`D−1..D−7` DA residual):**
   - Dodać PIT korektę błędu `pred_da` (`v3_da_err_lag1d_day`, `v3_da_err_roll7_sh`), która w [[application/forecast-accuracy-audit-and-regularization]] obniżyła MAE `DA` z `€6.16` do `€5.75/MWh` i dołożyła `+€427k` na `180 MW`. Lepsze wycentrowanie `pred_da` bezpośrednio zmniejsza fałszywe wypełnienia na krawędzi drabinki.
4. **Drobne poprawki „higieniczne” i bezpieczeństwa PIT / 20s clock:**
   - **Granica `morn_mask` (linia 308):** `_pit_physical_lags` używa `h_hours <= 11`, podczas gdy `compute_pit_pregate_signals` bezpiecznie używa `D−1 10:00 UTC` (`<= 10`). Ujednolicić do **`h_hours <= 10`** (1h bufor bezpieczeństwa przed gate `12:00 UTC`), żeby na live nie było rozjazdu z treningiem.
   - **Budżet CPU w rundach 20-sekundowych:** `fit_settlement()` trenuje ~28 modeli (w tym pełny wewnętrzny OOF split w `_fit_oof_meta_switcher()`). Przy reficie asynchronicznym warto trenować `meta_switcher` rzadziej (np. co `168–336h` zamiast co `24h`) oraz uwzględnić `recency` i przybliżony DA curve impact w jego wewnętrznym OOF (obecnie używa nieważonego splitu 50/50 i stałego `da_obs`).
   - **Ścieżka `CACHE` (linia 47):** Zmienić hardcoded `Path("/home/tpodl/hackathon/history")` na przenośne `Path.home() / ".cache/sfhackathon/history"`.

---

## 3. Sugerowana kolejność testów walidacyjnych na `ledger.sqlite3` (przed jakąkolwiek zmianą live)

1. **Test A (najszybszy, największy zwrot na `180 MW`):** Dołożyć szybki `Crowd-Residual (HL = 8–12d)` do `pred_sp_v7` + obniżyć `OPP_CAP_FRAC` z `0.70 → 0.25` i porównać walk-forward na settled `180 MW` dniach (`>= 2026-11-23`) przy `FB1x` i `FB2x`.
2. **Test B (feature lift):** Dołożyć nieliniowe krzywe `w_cf`/`s_cf` (w `%` capu), usunąć `.fillna(0.0)` na rampach, przełączyć rewizje na `DA_WEIGHTS` + `day_rev_res_1_9`, oraz przetestować PIT `thermal_notices` + `m15_wind_f3_std`.
3. **Test C (Meta-Switcher):** Porównać `mode="aggressive"` (z `OPP_CAP_FRAC=0.25` i limitem pasywnego noża) przeciwko `mode="meta_turbo"` z kotwicą V7-de-risked zamiast Safe V3.
