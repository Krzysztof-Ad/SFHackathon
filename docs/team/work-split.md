# Podział pracy — Research czynników cenotwórczych i modeli (3 osoby)

Cel: rozbić czynniki wpływające na cenę Day-Ahead (DA) oraz cenę zrealizowaną (Settlement) na **3 rozłączne obszary badawcze**, z których każdy dostarczy:
1. Zrozumienie mechanizmu rynkowego (na danych z 2-letniej historii).
2. Zestaw sprawdzonych cech (*features*) zgodnych z zasadą **point-in-time** (stan na gate `12:00 UTC` w D−1).
3. Rekomendację modelu / komponentu do wpięcia w [src/strategy.py](../../src/strategy.py) i [notatki operacyjne](operations-log.md).

---

## Osoba 1: Prognozy OZE, popyt i jakość dostawców prognoz
**Hasło przewodnie:** *Skąd biorą się błędy prognoz i które sygnały „nie są jeszcze w cenie DA”?*

### Czynniki do zbadania
- **Prognozy i moce zainstalowane:** `solar_<provider>`, `wind_<provider>`, `load_<provider>`, `solar_installed_mw`, `wind_installed_mw`.
- **Popyt rezydualny (Residual Load):** `load − solar − wind` oraz jego zmienność godzina do godziny (rampy poranne/wieczorne, wschód i zachód słońca).
- **Jakość i bias dostawców prognoz:** dokumentacja wprost wskazuje, że dostawcy nie są równie dobrzy wszędzie. Sprawdź błędy per dostawca, technologia, pora dnia i sezon.
- **Rewizje prognoz przed gate'em:** dostawcy wydają runy **17h, 9h i 1h** przed gate'em (`create_date_utc`). Sprawdź, czy zmiana między runami (np. `-1h vs -9h`) ma momentum i przewiduje kierunek błędu realizacji.
- **Rozrzut (disagreement) między dostawcami:** odchylenie standardowe i rozstęp między prognozami jako miara niepewności pogody.
- **Struktura 15-minutowa (`outlook_15m` vs `outlook_hourly`):** czy duże nachylenie prognozy w obrębie jednej godziny (np. gwałtowny wzrost/spadek słońca) tworzy systematyczny spread.

### Kluczowe pytania badawcze
1. Która ważona kombinacja dostawców najlepiej przewiduje **rzeczywistą realizację** (`base_truth_15m`), a która najlepiej tłumaczy **cenę aukcji DA**? Różnica między nimi to czysty sygnał na spread (`Realised − DA`).
2. Czy błędy prognoz mają autokorelację między kolejnymi dniami (np. wczorajszy błąd dostawcy mówi coś o dzisiejszym)?
3. Kiedy pojawiają się ceny ujemne lub bliskie zeru (wysokie OZE / niski load) i jak zachowuje się wtedy spread?

### Materiały na start
- **Next Kraftwerke — Knowledge Base** (`next-kraftwerke.com/knowledge`): artykuły o *Merit Order Effect*, cenach ujemnych i błędach prognoz OZE.
- **Lago, Marcjasz, De Schutter, Weron (2021)** — *Forecasting day-ahead electricity prices: A review of state-of-the-art algorithms, best practices and an open-access benchmark* (`arxiv.org/abs/2008.08004`) — rozdziały o doborze cech egzogenicznych i sezonowości.
- **Lokalne pliki:** [05_data-reference.md](../../task/sf-hackathon-competition-0.4.9/05_data-reference.md) (sekcja *Forecast rows*), [price-drivers-and-spreads.md](../../research/energy/price-drivers-and-spreads.md).

### Modele warte rozważenia
- **Ridge / ElasticNet (per technologia i godzina):** idealne do wyznaczenia optymalnych wag dostawców prognoz (osobno na `base_truth` i na `day_ahead_price`) bez przeuczenia.
- **LightGBM / CatBoost / HistGradientBoosting:** do uchwycenia nieliniowych błędów (np. wiatr przy konkretnych poziomach obciążenia sieci, godziny przejściowe).
- **Quantile Regression (LightGBM `quantile`):** przewidywanie nie tylko średniego błędu prognozy OZE/load, ale i ryzyka ogonów (10./90. percentyl).

---

## Osoba 2: Podaż termalna, surowce, awarie i krzywa merit order
**Hasło przewodnie:** *Gdzie na krzywej podaży jesteśmy i ile EUR/MWh kosztuje każde 100 MW błędu?*

### Czynniki do zbadania
- **Surowce energetyczne (`commodity_quotes`, `commodity_curves`):** ceny `gas`, `coal` (EUR/MWh thermal) oraz `co2` (EUR/tonne).
  - Obliczenie przybliżonych kosztów krańcowych elektrowni gazowych i węglowych (*Clean Spark Spread* / *Clean Dark Spread*) oraz punktu *fuel switching* (kiedy gaz staje się tańszy od węgla).
- **Dostępność termalna i awarie (`thermal_announced_mw`, `thermal_notices`):**
  - Margines rezerwy: `thermal_announced_mw − residual_load` (lub stosunek `residual_load / thermal_announced_mw`).
  - Struktura i historia rewizji awarii (uwaga na regułę z dokumentacji: **najpierw** wybierz najwyższą `version` per `event_id` w ramach `published_utc <= gate_utc`, **dopiero potem** filtruj okno czasowe i sumuj `unavailable_mw`).
  - Czy istnieją powtarzalne wzorce nieplanowanych awarii (różnica między `thermal_announced_mw` a zrealizowanym `thermal_available_mw`)?
- **Historyczne krzywe DA (`day_ahead_curves`):**
  - Rekonstrukcja nachylenia krzywej podaży i popytu ($\Delta P / \Delta Q$) wokół punktu równowagi.
  - Identyfikacja reżimów cenowych: płaska część krzywej (niska wrażliwość) vs stromy koniec (*scarcity* / *peakers*, gdzie mały błąd prognozy daje ogromny skok ceny).
  - **Ważne:** krzywa DA dla bieżącej rundy jest dostępna dopiero *po rozliczeniu*, więc na live estymujemy nachylenie wyłącznie z krzywych historycznych i bieżących fundamentów.

### Kluczowe pytania badawcze
1. Jak mocno zmienia się cena DA i spread, gdy residual load zbliża się do `thermal_announced_mw`?
2. Jak dokładnie ceny gazu, węgla i CO₂ mapują się na „schodki” w historycznych krzywych `day_ahead_curves`?
3. Ile MW rynek jest w stanie wchłonąć w danej godzinie bez istotnego przesunięcia ceny clearingowej (mapa **price impactu** pod fazy 60 MW i 180 MW)?

### Materiały na start
- **Clean Energy Wire** (`cleanenergywire.org`): poradniki o *Merit Order*, wpływie gazu/węgla/CO₂ na ceny hurtowe.
- **FlexPower / Montel Energy** (`flex-power.energy`, `montel.energy`): artykuły o *Clean Spark Spread*, *Clean Dark Spread* i *Coal-to-Gas Fuel Switching*.
- **EPEX SPOT** (`epexspot.com`): podstawy aukcji jednolitej (*uniform clearing price*) i agregowanych krzywych popytu/podaży.
- **Lokalne pliki:** [auction-bidding-and-evaluation.md](../../research/application/auction-bidding-and-evaluation.md), [call-auctions.md](../../research/finance/call-auctions.md).

### Modele warte rozważenia
- **Model krzywych / GAM (Generalized Additive Models, np. `pygam` lub splajny):** bardzo dobrze odwzorowują gładką, rosnącą, wypukłą krzywą merit order w funkcji `residual_load` i `thermal_margin`.
- **GBDT z ograniczeniami monotonicznymi (`monotone_constraints` w LightGBM/HistGBDT):** wymuszenie fizyki rynku (wyższy residual load / droższy gaz / mniej mocy termalnej ⇒ wyższa cena) zapobiega przeuczeniu i daje stabilną ekstrapolację przy skokach cen.
- **k-NN / lokalna regresja na historycznych krzywych DA:** do estymacji lokalnego nachylenia krzywej ($\Delta P / \Delta Q$) i kosztu price impactu w bieżącej godzinie.

---

## Osoba 3: Mechanizm rozliczenia (15-min Balancing), polityka zleceń i dynamika Live
**Hasło przewodnie:** *Jak rynek wycenia nierównowagę na rozliczeniu i jak najlepiej zamienić prognozę w portfel zleceń?*

### Czynniki do zbadania
- **Ukryta mechanika rozliczenia (`prices_15m` vs `day_ahead_price_eur_mwh`):** dokumentacja mówi wprost, że zasady kosztu bilansowania nie są jawne i ich rozszyfrowanie jest częścią zadania.
  - Zależność `realised_price − day_ahead_price` od błędu netto systemu (błąd OZE + błąd load + nieplanowane awarie termalne).
  - **Asymetria kar:** czy system *short* (niedobór) podbija cenę mocniej niż system *long* (nadwyżka) ją obniża?
  - Rola zmienności wewnątrzgodzinowej (4 kwadranse w `prices_15m` i `base_truth_15m`).
- **Polityka składania zleceń (Order Policy & Laddering):**
  - Porównanie obecnego podejścia z [notatki operacyjne](operations-log.md) (dwustronne kwotowanie ±5 EUR/MWh wokół prognozy ceny zrealizowanej) z podejściem kierunkowym (*directional spread*) oraz **schodkowaniem** (wykorzystanie do 10 zleceń na stronę w fazach 3–4).
  - Optymalny **sizing** (od 1 MW do 60 MW i 180 MW): balans między oczekiwanym zyskiem, wariancją a własnym price impactem.
- **Dynamika Live (Virtual Bidding / efekt innych drużyn):**
  - Historia to *zero-team baseline*, natomiast na live zlecenia zespołów przesuwają cenę DA i — jako pozycje bez fizycznej dostawy — wpływają na bilansowanie.
  - Jak wykrywać i korygować dryf między modelem historycznym a wynikami live (online calibration).

### Kluczowe pytania badawcze
1. Jak wygląda empiryczna funkcja ceny bilansującej w danych 15-minutowych (czy jest to funkcja skokowa, kawałkami liniowa, wypukła)?
2. Dla danej prognozy rozkładu ceny zrealizowanej (średnia + niepewność) i nachylenia krzywej DA, jak rozłożyć do 10 zleceń z limitem ceny, aby zmaksymalizować oczekiwany P&L netto po price impakcie?
3. Jaką prostą metrykę monitorować na live (z `/api/game/data` i rozliczonych `day_ahead_curves`), by bezpiecznie podnosić wolumen z 1 MW w górę?

### Materiały na start
- **Montel Energy / Modo Energy** (`montel.energy`, `modoenergy.com`): przewodniki po *Day-Ahead vs Intraday vs Imbalance prices* i wpływie błędów prognoz na bilansowanie.
- **Literatura o *Virtual Bidding / Convergence Bidding* (rynki PJM, CAISO):** dokładny odpowiednik mechaniki naszych zawodów (zlecenia finansowe w DA rozliczane po cenie RT bez fizycznej dostawy) — świetne źródło o optymalnym doborze cen limitu i sizingu.
- **Weron (2014)** — *Electricity price forecasting: A review of the state-of-the-art* (HSC/14/07) oraz nowsze przeglądy wielorynkowe (*Energies* 2025 / `arxiv.org/abs/2602.10071`).
- **Lokalne pliki:** [notatki operacyjne](operations-log.md), [simulator-strategy.md](../../research/application/simulator-strategy.md), [live-simulation.md](../../research/hackathon/live-simulation.md).

### Modele warte rozważenia
- **Modele probabilistyczne / rozkładu warunkowego:** Quantile GBDT, **NGBoost** lub **Conformal Prediction** — dają nie tylko punktową prognozę ceny zrealizowanej, ale cały rozkład (niezbędny do wyliczenia optymalnego buforu i schodkowania 10 zleceń).
- **Model kierunkowy spreadu (challenger):** LightGBM / Ridge przewidujący bezpośrednio $\mathbb{E}[\text{Realised} - \text{DA}]$ oraz prawdopodobieństwo znaku spreadu $P(\text{spread} > 0)$.
- **Optymalizator portfela zleceń (analityczny / numeryczny):** prosta warstwa decyzyjna biorąca na wejściu prognozę rozkładu ceny (Osoba 1 + 2) oraz krzywą elastyczności / price impact (Osoba 2) i zwracająca optymalną drabinę zleceń (cena, wolumen).
- **Lekka kalibracja online (EWMA / rolling bias):** korekta systematycznego przesunięcia spreadu na live wywołanego przez inne zespoły.

---

## Wspólne zasady dla całej trójki (żeby łatwo złożyć to w jeden model)

1. **Zero data leakage (Point-in-Time):** każda cecha w backteście musi być policzona wyłącznie z danych dostępnych na `gate_utc` (`12:00 UTC` w D−1).
2. **Zachowuj `null`:** `0` to poprawna cena, wolumen i P&L — nigdy nie zamieniaj braków danych na zera bez osobnej flagi.
3. **Czas wykonania na live:** w ostatnich 4 godzinach rundy trwają **20 sekund** (przy limicie 180 MW!). Wszystkie cechy i modele muszą liczyć inferencję w **ułamku sekundy** (ciężkie przeliczenia historii robimy offline, na live tylko lekki inference).
4. **Wspólny interfejs wyjściowy:** każda osoba powinna dostarczyć:
   - krótką notatkę z wynikami i wykresami w `research/`,
   - czystą funkcję budującą cechy indeksowane po `delivery_utc` (gotową do wpięcia w `plan_orders(model, brief)` w [src/strategy.py](../../src/strategy.py)).

### Docelowy schemat połączenia 3 obszarów
```text
[Osoba 1: Prognozy OZE/Load + rewizje + wagi dostawców]
                         +
[Osoba 2: Paliwa/CO2 + awarie + margines termalny + nachylenie krzywej DA]
                         ↓
[Model ceny zrealizowanej / spreadu + niepewność (rozkład)]
                         ↓
[Osoba 3: Optymalizator drabiny zleceń (1–10 poziomów, sizing z price impactem, kalibracja live)]
                         ↓
              plan_orders(model, brief)
```
