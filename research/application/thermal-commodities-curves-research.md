# Research Osoby 2: Surowce, awarie termalne i krzywe aukcyjne (proste podsumowanie)

**Data i zakres:** 28.11.2026, analiza na oficjalnym 2-letnim archiwum organizatora (`2023-01-01` – `2024-12-31`, 17 544 godziny, cutoff `2024-12-31T12:00:00Z`, rynek bez innych drużyn — *zero-team baseline*). Powiązane notatki: [[simulator-strategy]], [[auction-bidding-and-evaluation]], [[price-drivers-and-spreads]].

---

## Najważniejsze wnioski w 30 sekund

1. **Surowce (gaz, węgiel, CO₂) dobrze tłumaczą cenę aukcji, ale rynek działa trochę inaczej niż na „typowej” Europie:** w tej symulacji gaz jest wyraźnie tańszy od węgla, a CO₂ jest bardzo drogie (~142 EUR/t). Kiedy elektrownie są mocniej obciążone (powyżej ~40%), cena zaczyna dużo bardziej zależeć od CO₂ i węgla.
2. **Awarie z `thermal_notices` nie dają dodatkowego zysku ponad `thermal_announced_mw`:** kolumna `thermal_announced_mw` już w 100% zawiera sumę aktywnych ogłoszeń (razem dają stałe `33 925 MW`). Średnio ~727 MW znika dopiero *po* zamknięciu aukcji (nieplanowane awarie), czego rewizje w `thermal_notices` nie potrafią przewidzieć — dodanie ich do modelu pogarszało wynik.
3. **Nasz własny wpływ na cenę (price impact) na krzywych DA jest mały do 60 MW, a odczuwalny przy 180 MW:** przy 20 MW zjada tylko `2%` zysku, przy 60 MW `4.4%`, a przy 180 MW już `12.7%` (ponad 1.1 mln EUR w skali roku na V3 ze sztywną drabiną `span=30`). Potrafimy z wyprzedzeniem wskazać strome godziny (6.5× różnica między najpłastszych a najstromszych kwintylem).
4. **Dwie proste poprawki przetestowane na najnowszym bocie (`C + 2S`, `β = 0.50`, `trailing_24h_spread`) dały wynik mieszany:** na całym 2024 bez refitu poprawiły wszystkie metryki (szczególnie ciężki stres `-15 EUR/MWh`), ale po reficie w lipcu 2024 lekko przegrały na drabinie 60 MW (`-1.9%`). Dlatego na razie **zostawiamy aktualny baseline w `src/strategy.py` bez zmian**.

---

## 1. Surowce (`commodity_quotes`) — jak naprawdę ustawiają cenę

- **Brak braków i brak leakage:** każdy z 731 dni dostawy (2023–2024) ma kompletne notowania `gas`, `coal` i `co2` przed gate'em (`12:00 UTC` w D−1). Funkcja `attach_commodities()` w `src/strategy.py` nie zaciąga danych z przyszłości.
- **Poziomy cen w archiwum:**
  - `gas`: mediana **17.99** EUR/MWh_th (`7.42 – 43.56`),
  - `coal`: mediana **57.06** EUR/MWh_th (`35.77 – 80.09`),
  - `co2`: mediana **141.89** EUR/t (`74.29 – 186.29`).
- **Kto ustawia cenę w zależności od obciążenia (`thermal_util = residual_load / thermal_announced_mw`):**
  - Przy umiarkowanym obciążeniu (`0.28 – 0.35`) cenę aukcji z **$R^2 = 0.943$** wyznacza **gaz**: `DA ≈ 1.69 × gas + 0.33 × co2` (sprawność ok. 59%).
  - Powyżej `thermal_util > 0.41` włączają się droższe, bardziej emisyjne elektrownie — wpływ `co2` skacze z `0.33` do `0.58–0.80`, a mediana ceny rośnie z `92` do `135–156 EUR/MWh`.
- **Silna asymetria spreadu (`Realised − DA`):**
  - Luźny rynek (`util < 0.28`): średni spread **`-9.61 EUR/MWh`** (realizacja zwykle tańsza od aukcji).
  - Napięty rynek (`util > 0.48`): średni spread **`+7.49 EUR/MWh`** (realizacja zwykle droższa od aukcji).

---

## 2. Awarie termalne (`thermal_notices`) — dlaczego ich NIE dodajemy

- W historii jest 1 886 wierszy (693 zdarzenia na 56 blokach, wersje rewizji od 1 do 7).
- Po poprawnym przeliczeniu *point-in-time* (najpierw najwyższa `version` dla każdego `event_id` przed gate'em, dopiero potem sprawdzenie godzin) suma `thermal_announced_mw + pit_unavail_mw` daje dokładnie stałe **`33 925 MW`**. Czyli `thermal_announced_mw` już w pełni uwzględnia ogłoszenia z `thermal_notices`.
- Pomiędzy ogłoszeniem a realizacją znika średnio **727 MW** (`thermal_announced_mw − thermal_available_mw`, dodatnie w 78% godzin), co koreluje ze spreadem (`+0.172`). Są to jednak głównie **nieplanowane awarie po gate'cie** — cechy z rewizji `thermal_notices` miały z tym rozjazdem korelację ≤ 0.07 i w teście replayu **pogorszyły** MAE i P&L.
- **Decyzja:** nie dodajemy `thermal_notices` do bota i nie marnujemy zapytań API na `get_outage_notices()`.

---

## 3. Krzywe aukcyjne (`day_ahead_curves`) — ile naprawdę kosztuje nasz wolumen

Przeliczyliśmy pełny rok **2024 (8 784 godziny)**, wstawiając nasze zlecenia bezpośrednio w prawdziwe krzywe podaży i popytu z aukcji (na wcześniejszej wersji drabiny V3):

- **20 MW (1 szczebel):** strata na własnym price impakcie to tylko **`-2.0%`** (średnie przesunięcie ceny `0.15 EUR/MWh`).
- **60 MW (10 szczebli, `span=30`):** strata **`-4.4%`** (przesunięcie `0.28 EUR/MWh`).
- **180 MW (10 szczebli, `span=30`):** strata **`-12.7%`** (przesunięcie `0.81 EUR/MWh`, p95 `3.26 EUR/MWh`).
- **Przewidywalność stromizny krzywej przed gate'em:** prosty model GBDT trenowany na krzywych z 2023 potrafił w 2024 rozdzielić godziny najpłastsze (realny impact przy 180 MW = **`0.52 EUR/MWh`**) od najbardziej stromych (**`3.39 EUR/MWh`**, p90 aż **`10.57 EUR/MWh`**) — czyli **6.5× separacji**.
- **Wniosek pod obecnego bota:** w najnowszej wersji z `current.md` (`β = 0.50`) drabina 10-szczeblowa rozciąga się już szeroko od **±8 do ±70 EUR/MWh** (zamiast dawnych `30.5 EUR/MWh`), co naturalnie chroni nas przed price impactem w stromych godzinach bez dokładania kolejnego modelu do `live.py`.

---

## 4. Test 2 prostych poprawek na aktualnym bocie (`C + 2S`, `β = 0.50`, `trailing_24h_spread`)

Przetestowaliśmy dwie lekkie poprawki (bez zmian w `live.py` i bez dodatkowych zapytań API):
- **Poprawka 1:** 7-dniowe zmiany surowców (`gas_d7`, `coal_d7`, `co2_d7`) dodane do modelu ceny aukcji i spreadu.
- **Poprawka 2:** skalibrowany koszt gazu (`1.69 × gas + 0.33 × co2`), `fuel_switch` i progi napięcia `max(0, util − 0.40) × co2/coal` w modelu ceny aukcji.

| Test | Wariant | `DA_MAE` | 1 MW (cash / stress -5 / stress -15) | 60 MW ladder (cash / stress -5 / stress -15) |
| :--- | :--- | ---: | :--- | :--- |
| **Cały 2024** (model z 2023) | Obecny baseline | 8.53 | `95.7k` / `57.8k` / `7.0k` | `3.57M` / `2.30M` / `576k` |
| **Cały 2024** (model z 2023) | + Poprawka 1 + 2 | 8.57 | **`99.2k`** / **`62.8k`** / **`10.4k`** | **`3.65M`** / **`2.36M`** / **`625k`** |
| **H2 2024** (refit w lipcu) | Obecny baseline | 7.69 | **`56.0k`** / `37.6k` / `12.7k` | **`2.02M`** / **`1.37M`** / **`552k`** |
| **H2 2024** (refit w lipcu) | + Poprawka 1 + 2 | **7.43** | `55.7k` / **`38.5k`** / **`13.3k`** | `1.98M` / `1.34M` / `512k` |

**Podsumowanie decyzji:**
- Poprawka 2 stabilnie poprawia dokładność ceny aukcji (`DA_MAE`), a zestaw `1 + 2` wyraźnie pomaga, gdy model długo nie jest dotrenowywany (szczególnie pod ciężkim stresem `-15 EUR/MWh`).
- **Weryfikacja na 66 rozegranych dniach live (1 572 godziny, `2025-01-01` – `2025-03-07`, `DA mean = 89.92`, `Realised mean = 99.81`, `Spread = +9.89 EUR/MWh`):**
  - Obecny baseline: `DA_MAE = 8.91`, `corr(sp) = +0.225`, `1 MW = 20 347` (`s5 = 14 368`, `s15 = 4 122`), `60 MW = 730 997` (`s5 = 486 583`).
  - **Razem (`Merit DA + d7(DA+Sp)`):** **`DA_MAE = 7.75` (−13%)**, **`corr(sp) = +0.234`**, `1 MW = 20 190` (**`s5 = 14 976`**, **`s15 = 4 891` / +18.7%**), **`60 MW = 733 661`** (**`s5 = 490 354`**).
  - *Zastrzeżenie:* w tym uruchomieniu skryptu odczyt świeżych krzywych surowców 2025 z API rzucił błąd strefy czasowej, więc test użył krzywej terminowej 2025 z archiwum (stan na 31.12.2024). Warto powtórzyć test po poprawieniu parsowania daty dla świeżych notowań 2025 przed ewentualnym wdrożeniem.

## Otwarte pytania / założenia
- Wszystkie testy krzywych dotyczą historii *zero-team*. Na live inne drużyny dodają własny price impact na aukcji DA oraz nierównowagę na rozliczeniu — realną stromiznę krzywych na live warto zweryfikować po rozliczeniu pierwszych rund z limitami 60 MW i 180 MW (`GET /api/game/day-ahead-curves`).
