# Document 2: Machine Learning Models aur 3D Digital Twin

**Maqsad:** project ke har model ko itna samajhna ke aap usay samjha bhi sakein aur defend bhi kar sakein.
**Kya check kiya gaya:** `src/buckwheat_twin/ml/dataset.py`, `ml/models.py`, `ml/evaluate.py`, `ml/forward.py`, `simulation/rules.py`, `simulation/recorded.py`, `simulation/scenario.py`, `simulation/matching.py`, `simulation/frames.py`, `viewer/library.py`, `assets/buckwheat_generator.py`, `app_data/twin.sqlite3` mein saved results (training run **16 Oct 2026, 18:32**, deep learning ke saath) aur khud dataset.

> **Is project mein do bilkul alag qism ke "model" hain. Inhein kabhi aapas mein mix mat karein.**
> 1. **Forecasting models (machine learning).** Yeh future ki *sensor values* (air temperature, humidity, soil temperature, CO2) 1 aur 3 ghante aage predict karte hain. Recorded data par train hote hain aur un dino par test hote hain jo inhon ne kabhi nahi dekhe.
> 2. **Plant model (rule-based simulation).** Yeh conditions se 30 buckwheat plants ki *simulated growth aur health* nikalta hai, aur chunta hai ke kaunsi 3D state draw karni hai. Yeh **train nahi hota** aur machine learning **nahi** hai. Iske numbers Blender generator se liye gaye assumptions hain.

---

## A. Har woh model jo asal mein mojood hai

### A1. Summary table

| # | Model (code mein key) | Family | Kya predict karta hai | Train hota hai? | Kahan define hai |
|---|---|---|---|---|---|
| 1 | Last value repeated (`last_value`) | Baseline, kuch nahi seekhta | Future value = abhi wali value | Seekhne ko kuch nahi | `ml/models.py`, `predict_tabular` |
| 2 | Hour-of-day average (`hour_average`) | Baseline | Training days mein usi 15-minute clock time ka average | Har 15-minute slot ka ek average seekhta hai | `ml/models.py`, `predict_tabular` |
| 3 | Linear (ridge) (`linear`) | Machine learning, regression | Future value | Haan | `StandardScaler` + `Ridge(alpha=1.0)` |
| 4 | Random forest (`forest`) | Machine learning, trees ka group | Future value | Haan | `RandomForestRegressor(n_estimators=300, min_samples_leaf=3, random_state=0)` |
| 5 | Boosted trees (`boosted`) | Machine learning, trees ka group | Future value | Haan | `HistGradientBoostingRegressor(random_state=0)`; baqi settings scikit-learn ke defaults |
| 6 | LSTM network (`lstm`) | Deep learning, recurrent | Abhi se kitna badlega, phir value mein convert | Haan (agar PyTorch install ho) | `fit_deep`: `torch.nn.LSTM(9 → 32)` + `Linear(32 → 1)` |
| 7 | GRU network (`gru`) | Deep learning, recurrent | LSTM jaisa hi | Haan (agar PyTorch install ho) | `fit_deep`: `torch.nn.GRU(9 → 32)` + `Linear(32 → 1)` |
| 8 | Plant growth aur health rules | **Rule-based simulation** | 30 plants ki har din ki growth stage, health, stress | **Nahi** | `simulation/rules.py` (Blender generator ka port) |
| 9 | Closest 3D state selector | Rule-based matching | Kaunsi exported 3D state draw karni hai | Nahi | `simulation/matching.py` |

Saare forecasting models **regression** models hain: yeh ek number dete hain (maslan 27.1 °C). In mein se koi bhi classifier nahi hai.

### A2. Kya predict hota hai (targets) aur kitna aage

| Target column | Matlab | Unit | Sensor |
|---|---|---|---|
| `air_temp` | Hawa ka temperature | °C | SHT45 |
| `humidity` | Relative humidity | % RH | SHT45 |
| `soil_temp_1` | Mitti ka temperature, probe 1 | °C | DS18B20 |
| `co2` | Carbon dioxide | ppm | MH-Z19C |

Horizons: **1 ghanta aur 3 ghante aage** (`HORIZONS_HOURS = (1, 3)`). Yani 4 targets × 2 horizons = **8 forecasting jobs**, aur har job ke liye 7 models train hote hain.

Forecast nahi hote: soil moisture (uncalibrated counts), PAR (roshni), NPK aur soil temperature probe 2.

### A3. Input features (`ml/dataset.py` mein verified)

**Baselines, ridge, random forest aur boosted trees ke liye (har example mein 14 inputs):**

| Input | Matlab |
|---|---|
| `air_temp_now`, `humidity_now`, `soil_temp_1_now`, `soil_moisture_1_now`, `co2_now`, `par_now`, `nitrogen_now` | Forecast ke waqt 7 sensors ki values (`nitrogen` poore NPK probe ki numainda hai kyunke N, P aur K saath saath chalte hain) |
| `<target>_lag1`, `_lag2`, `_lag4`, `_lag12` | Target ki value 15 min, 30 min, 1 ghanta aur 3 ghante pehle |
| `<target>_mean_1h` | Pichle ek ghante (4 steps) mein target ka average |
| `target_hour_sin`, `target_hour_cos` | Jis waqt ka forecast ho raha hai uska clock time, ek circle par point ki shakal mein, taake 23:45 aur 00:00 qareeb samjhe jayen |

**LSTM aur GRU ke liye:** **pichle 24 steps = 6 ghante** ki window, har step mein 9 values (7 sensors + `hour_sin`, `hour_cos`). Shape: `(examples, 24, 9)`.

### A4. Data kaise tayyar hota hai (preprocessing)

1. **Import aur cleaning** (`data/importer.py`, `data/quality.py`): files raw bytes ki tarah parhi jati hain; NUL bytes hata kar gine jate hain; ghalat number of fields wali lines chhor di jati hain; physical limits se bahar values (maslan PAR 2,500 se upar) ek *cleaned copy* mein khaali kar di jati hain. Asal values mehfooz rehti hain.
2. **Regular time steps** (`regular_series`): 5-minute readings ka **15-minute steps** mein average banta hai (`resample("15min").mean()`). Jis 15-minute step mein koi reading na ho woh **khaali (NaN)** rehta hai.
3. **Missing data bhara nahi jata.** **Koi interpolation nahi.** Jis example ka koi input ya target missing ho, woh **nikal diya jata hai** (`build_examples(...).dropna()`). Jo deep learning window kisi gap ko chhue, woh skip ho jati hai (`build_windows`).
4. **Scaling:** ridge pipeline ke andar `StandardScaler` use karta hai (sirf training data par fit). LSTM/GRU ke inputs **sirf training windows** ke mean aur standard deviation se standardise hote hain. Trees ko scaling ki zaroorat nahi.
5. **Deep models ka target:** yeh value khud predict nahi karte balke **abhi se kitna badlega** (`target − current`) predict karte hain, training statistics se standardise karke. Prediction wapas aise banti hai: `value = change × scale + mean + current value`.

### A5. Training aur testing split (bilkul exact, verified)

Split **date se hai, random nahi**. `DEFAULT_TEST_START = 2026-09-23`.

- **Training:** woh examples jin ka *target time* **23 September 00:00 se pehle** hai (12 September 20:30 se data, taqreeban 11 recorded din).
- **Testing:** woh examples jin ka *forecast moment* **23 September ya uske baad** hai (yeh 23–25 September par aate hain; 26 aur 28 September mein lagatar readings bohat kam hain).
- Training *target time* use karti hai aur testing *moment*, is liye **koi training target test period ke andar nahi girta** (FRQ-22, `test_no_training_target_falls_in_the_test_period` isay check karta hai).

| Horizon | Training examples (tabular models) | Available test examples | Woh test moments jo har model forecast kar saka (scoring inhi par) | Training share (train ÷ (train + scored test)) |
|---|---|---|---|---|
| 1 h | 717 | 205 | **183** | taqreeban 80 % / 20 % |
| 3 h | 687 | 182 | **160** | taqreeban 81 % / 19 % |

- Scored test set available test set se chhota hai kyunke **saaton models bilkul unhi moments par compare hote hain** jo har model forecast kar saka. LSTM aur GRU ko kisi moment se pehle 6 lagatar ghante chahiye, is liye kuch moments woh forecast nahi kar sakte; woh moments sab ke liye nikal diye jate hain (`evaluate.py`, `common = intersection`).
- **Deep models ka validation split:** training windows ke **aakhri 15 %** early stopping ke liye alag rakhe jate hain. 1 h par: 552 windows fit ke liye, 97 validation ke liye; 3 h par: 536 aur 94. (Models save karte waqt `models/manifest.json` mein verify hua.)
- **Upar wale percentages natija hain, setting nahi.** Code ek date set karta hai, "80/20" nahi. Aise kahiye: "Hum ne 23 September par time se split kiya; is se taqreeban 80 % training aur 20 % testing banti hai."

### A6. Sab kuch kahan hai (training, weights, prediction)

| Kya | File | Kab chalta hai |
|---|---|---|
| Examples aur windows banana | `src/buckwheat_twin/ml/dataset.py` | Training ke dauran |
| Model definitions aur training | `src/buckwheat_twin/ml/models.py` | Training ke dauran |
| Test days par evaluation | `src/buckwheat_twin/ml/evaluate.py` | Training ke dauran |
| Recording khatam hone ke baad ka forecast | `src/buckwheat_twin/ml/forward.py` | Evaluation ke foran baad |
| Training shuru karna | Forecasts page → **Train and evaluate**, ya `python -m buckwheat_twin train` | Sirf jab user kahe (taqreeban 1 minute) |
| Results save | `app_data/twin.sqlite3`: tables `forecast_runs`, `forecast_metrics` (56 rows = 8 jobs × 7 models), `forecast_predictions` (9,604 rows), `forward_runs`, `forward_values` | Training ke baad |
| Results dikhana | `src/buckwheat_twin/ui/forecast_page.py` | Jab bhi page khule (database se parhta hai) |

**Weights ke baare mein zaroori baat:** application **model weight files save ya load nahi karti**. Har "Train and evaluate" saare models memory mein dobara train karta hai aur **sirf unke results** (errors aur predictions) save karta hai. **24 October 2026** ko preparation ke dauran, project ke apne code se yahi models train karke `models/` mein files ki shakal mein save kiye gaye (48 files: `sklearn/*.joblib`, `deep/*.pt`, `baselines/*.json`, saath `manifest.json`, `README.md`, `save_trained_models.py`, `load_example.py`). App in files ko use nahi karti; yeh saboot hain jo khol kar dobara load ki ja sakti hain. 48 mein se 43 stored test errors ko chaar decimal tak bilkul same dete hain, saari 16 LSTM/GRU files samait; paanch boosted-tree files mein thora farq hai (sab se zyada: CO2 1 h, 19.82 vs 20.23 ppm).

### A7. Software mein forecasts kaise use hote hain

1. **Forecasts page, tabs "How accurate are the models" aur "All results":** har model ka test days par MAE, aur predicted vs recorded values ke charts.
2. **Forecasts page, tab "Outlook":** har target aur horizon ke liye jis model ka test MAE sab se kam ho, usay **saare recorded dino par dobara train** kiya jata hai, aur woh us aakhri moment se forecast karta hai jis se pehle 6 lagatar ghante ki readings hon: **25 September 23:00** (28 September ki readings bohat kam hain). Har forecast us model ke test MAE ke saath "± usual error" ki tarah dikhta hai.
3. **Typical day:** agle 24 ghante ke liye, **saare recorded dino** ka har 15-minute clock time par average, hour-of-day average ke 3-hour test error ke saath.
4. **Scenario Lab, "Recorded greenhouse" base:** recording khatam hone ke *baad* wale simulated dino ke liye plant model ek "typical recorded day" use karta hai (label **Predicted**).
5. **Live readings koi model use nahi karta.**

Stored forecasts (25 Sep 23:00 se; un auqaat par logger ne kuch record nahi kiya, is liye check nahi ho sakte):

| Measurement | 1 h aage (model, value ± test MAE) | 3 h aage |
|---|---|---|
| Air temperature | Random forest, 27.1 ± 1.14 °C | Hour-of-day average, 27.2 ± 1.52 °C |
| Relative humidity | GRU, 97.2 ± 2.97 % RH | Hour-of-day average, 97.9 ± 3.42 % RH |
| Soil temperature | Random forest, 30.1 ± 0.23 °C | Hour-of-day average, 30.2 ± 0.50 °C |
| CO2 | Ridge, 760.2 ± 19.14 ppm | GRU, 760.1 ± 26.22 ppm |

---

## B. Har model kaam kaise karta hai

### B1. Last value repeated (baseline)
- **Simple idea:** "Ek ghante baad bhi wohi hoga jo abhi hai."
- **Kyun rakha:** yeh sab se asaan forecast hai jisay beat karna chahiye. Jo model isay beat na kare woh bekar hai. Dheere badalne wali cheezon, jaise soil temperature, ke liye yeh bohat strong hai.
- **Kamzori:** yeh kabhi tabdeeli predict nahi kar sakta, is liye sunrise aur sunset par fail ho jata hai.

### B2. Hour-of-day average (baseline)
- **Hamare code mein exact matlab:** din ko **15 minute ke 96 slots** mein baanta jata hai (`slot = hour × 4 + minute // 15`). Har slot ke liye model un training targets ka **average** rakhta hai jin ka target time us slot mein tha. Forecast ke liye woh us waqt ka slot dekhta hai jiska forecast ho raha hai.
- **Misaal:** 24 September ke 14:00 ka forecast karne ke liye yeh 12–22 September ke 14:00 se 14:14 tak ki saari training values ka average deta hai.
- Yeh **daily average nahi** aur **rolling average bhi nahi**; aaj kya ho raha hai, isay is se farq nahi parta.
- **Kyun zaroori:** greenhouse ka mausam sooraj ke saath chalta hai, is liye yeh "typical day" ek strong reference hai, khaas taur par 3 ghante aage.

### B3. Ridge regression (linear)
- **Simple idea:** ek weighted jor: `forecast = w1 × input1 + w2 × input2 + … + b`.
- **Ridge** ek penalty lagata hai jo weights ko chhota rakhti hai (`alpha = 1.0`). Jab inputs aapas mein jure hon (hamare lags bohat jure hue hain) to is se overfitting kam hoti hai.
- **StandardScaler** pehle har input ko ek scale par lata hai (mean 0, standard deviation 1), taake ppm aur °C ka muqabla ho sake.
- **Kis ke liye acha:** smooth, taqreeban seedhi line wale rishte, jaise CO2 1 ghanta aage.
- **Limitation:** achanak thresholds ya curved effects nahi pakar sakta, jab tak woh inputs mein na hon.

### B4. Random forest
- **Simple idea:** decision tree haan/nahi sawalon ki ek list hai ("Kya abhi air temperature 40 °C se upar hai? Kya 15:00 ke baad ka waqt hai?") jo ek jawab par khatam hoti hai. Ek tree overfit karta hai. Forest **300 trees** banata hai, har tree data aur inputs ke random hisse par, aur unke jawabon ka **average** leta hai.
- `min_samples_leaf = 3`: har aakhri jawab kam az kam 3 training examples par mabni hona chahiye, taake akele points yaad na kar le.
- **Kis ke liye acha:** non-linear patterns aur thresholds, jaise polycarbonate greenhouse mein dopahar ko tezi se garmi barhna.
- **Limitation:** jo range training mein dekhi, us se bahar ki value predict nahi kar sakta (training values ka average leta hai), aur kaafi examples chahiye.

### B5. Boosted trees (HistGradientBoostingRegressor)
- **Simple idea:** chhote trees **ek ke baad ek** banate hain; har naya tree pichle trees ki ghaltiyan theek karta hai. "Histogram" ka matlab hai inputs bins mein group ho jate hain taake training tez ho.
- **Kis ke liye acha:** forest wale patterns hi, aksar bare data par thora zyada accurate.
- **Limitation:** tune karne ke liye zyada settings; hum ne fixed seed ke saath scikit-learn defaults use kiye. Results computers ke darmiyan thore mukhtalif ho sakte hain (models save karte waqt yeh nazar aaya).

### B6. LSTM network (Long Short-Term Memory)
- **Simple idea:** yeh pichle 6 ghante **ek ek step** karke parhta hai (15 minute ke 24 steps) aur ek chhoti si "memory" rakhta hai jo har step par update hoti hai. Gates faisla karte hain kya yaad rakhna hai, kya bhoolna hai aur kya output dena hai.
- **Hamara structure (verified):**

```
Input window: 24 time steps × 9 features
(air_temp, humidity, soil_temp_1, soil_moisture_1, co2, par, nitrogen, hour_sin, hour_cos)
   har feature training-window ke mean aur std se standardised
                 │
                 ▼
 LSTM layer, 1 layer, 32 hidden units (batch_first)        ← 5,504 weights
   step 1 … step 24 parhta hai, hidden state h aur cell state c rakhta hai
                 │  (sirf AAKHRI step ka output use hota hai)
                 ▼
 Linear layer 32 → 1                                        ← 33 weights
                 │
                 ▼
 Scaled change  →  × change_std + change_mean + current value  →  forecast
Kul trainable parameters: 5,537
```
LSTM ke baad koi activation function nahi lagaya gaya (LSTM ke apne gates andar sigmoid aur tanh use karte hain).

- **Training settings:** loss = mean squared error (MSE); optimiser = Adam, learning rate 0.001; batch size 64; zyada se zyada 300 epochs; **early stopping**: agar 25 epochs tak validation loss kam az kam 0.0001 behtar na ho to ruk jao aur best weights wapas le aao; random seed 0; zyada se zyada 4 CPU threads.

### B7. GRU network (Gated Recurrent Unit)
- **Simple idea:** LSTM jaisa lekin simple: teen ke bajaye do gates aur do ke bajaye ek memory. Kam weights, aur chhote data par aksar utna hi acha.
- **Structure:** LSTM wale diagram jaisa hi, `torch.nn.GRU(9 → 32)` (4,128 weights) + `Linear(32 → 1)` (33) = **4,161 parameters**.

### B8. Value ke bajaye *change* kyun predict karte hain?
`ml/models.py` ka comment kehta hai ke yeh "chhote datasets ke liye behtar" hai. Network ko sirf yeh seekhna hota hai ke "kitna upar ya neeche jayega", aur level current value se aa jata hai. Isi wajah se "last value" ek strong baseline hai.

### B9. Har model family hamare data ke liye kab theek, kab nahi

| Model | Kab acha | Hamare data (taqreeban 11 training days) ke saath risk |
|---|---|---|
| Baselines | Reference ke taur par hamesha kaam ke | Kuch naya nahi seekh sakte |
| Ridge | Jab rishte taqreeban linear hon | Threshold effects reh jate hain |
| Random forest / boosted trees | Non-linear patterns, chand sau examples | Training range se bahar extrapolate nahi kar sakte |
| LSTM / GRU | Lambi sequences, bohat sara data | Kam examples → simple models ko beat na karein; computers ke darmiyan results thore mukhtalif |

**Ehtiyat se kahiye:** koi model aam taur par "sab se behtar" nahi hota. Hamare 3 test dino par sab se acha model sensor aur horizon ke hisaab se badalta raha.

---

## C. Technical terms, hamare numbers ke saath

| Term | Asaan matlab | Hamare project mein |
|---|---|---|
| Training data | Woh examples jin se model seekhta hai | Jin ka target time 23 Sep se pehle hai |
| Testing data | Aakhir tak chhupaye gaye examples, taake imandari se naapa ja sake | 23 Sep se moments (scoring 23–25 Sep par) |
| Feature (input) | Model ko di jane wali maloomat | A3 wale 14 inputs |
| Target | Jo value predict karni hai | Future air temp, humidity, soil temp ya CO2 |
| Time series | Waqt ke hisaab se tarteeb wali values | Har 5 min readings, 15 min ka average |
| Sampling interval | Raw readings ke darmiyan waqt | 5 minute (logger), `EXPECTED_INTERVAL_SECONDS = 300` |
| Model step / prediction interval | Model ke steps ke darmiyan waqt | 15 minute (`STEP = "15min"`) |
| Forecast horizon | Kitna aage | 1 h = 15 min ke **4 steps**; 3 h = **12 steps** |
| One-hour-ahead | Forecast moment ke 60 min baad ki expected value | Moment 13:00 → 14:00 predict |
| Lookback / sliding window / sequence length | Model kitni history dekhta hai | Deep models: 24 steps = 6 h; tabular: 3 h tak ke lags aur 1 h mean |
| Missing data | Kisi step ki reading nahi | Khaali chhora; gap wale examples nikal diye; **koi interpolation nahi** |
| Interpolation | Gap ko aas paas ki values se andaze se bharna | **Jaan boojh kar use nahi kiya** |
| Normalisation / scaling | Inputs ko milte julte scale par lana | StandardScaler (ridge), training mean/std (LSTM/GRU) |
| Parameters | Woh numbers jo model seekhta hai | Tree splits; ridge weights; LSTM 5,537 / GRU 4,161 weights |
| Hyperparameters | Training se pehle chuni gayi settings | 300 trees, leaf ≥ 3, alpha 1.0, 32 units, lr 0.001, batch 64, patience 25 |
| Epoch | Saari training windows se ek dafa guzarna | Zyada se zyada 300 |
| Batch size | Har weight update mein kitne examples | 64 |
| Loss function | Training ke dauran model kitna ghalat hai | MSE |
| Training loss / validation loss | Fit data par error / alag rakhe data par error | Validation = training windows ke aakhri 15 % |
| Early stopping | Jab validation behtar hona band ho to ruk jana | Patience 25 epochs |
| Overfitting | Training data yaad kar lena, naye data par bura | Early stopping, leaf size, ridge penalty aur time split se control |
| Underfitting | Model itna simple ke pattern hi na pakre | Jo model baselines se bhi bura ho woh underfit ho sakta hai |
| Baseline | Simple reference forecast | Last value; hour-of-day average |
| Inference | Trained model se prediction lena | 25 Sep 23:00 se forward forecast |
| Model persistence | Trained model ko file mein save karna | App nahi karti; `models/` mein saboot ke liye kiya gaya |
| Generalisation | Unseen data par acha kaam karna | Sirf 23–25 Sep par naapa; doosra greenhouse test nahi hua |
| Uncertainty | Forecast kitna ghalat ho sakta hai | Model ke test MAE ke ± ki shakal mein dikhaya |
| Rule-based model | Logon ke likhe fixed rules se output | Plant growth aur health simulation |

**Horizon steps ki misaal:** 10:00 par 1 ghante aage ka forecast 10:00 ke inputs (aur 09:45, 09:30, 09:00, 07:00 ke lags) use karta hai, aur uska target 11:00 ka 15-minute average hai. 3 ghante aage ke liye target 13:00 hai.

---

## D. Mukhtalif sensors ko mukhtalif models kyun chahiye (hamare results ke saath)

### D1. Test days par results (stored run, 16 Oct 2026)

**Mean absolute error (kam behtar hai). Best bold mein.**

| Measurement | Aage | Last value | Hour avg | Ridge | Forest | Boosted | LSTM | GRU |
|---|---|---|---|---|---|---|---|---|
| Air temp (°C) | 1 h | 2.09 | 1.46 | 1.88 | **1.14** | 1.29 | 1.57 | 1.98 |
| Air temp (°C) | 3 h | 5.17 | **1.52** | 3.34 | 2.06 | 1.72 | 2.14 | 2.80 |
| Humidity (% RH) | 1 h | 4.53 | 3.26 | 3.91 | 3.15 | 3.81 | 3.25 | **2.97** |
| Humidity (% RH) | 3 h | 12.58 | **3.42** | 6.03 | 3.84 | 3.67 | 5.10 | 5.53 |
| Soil temp (°C) | 1 h | 0.47 | 0.49 | 0.24 | **0.23** | 0.23 | 0.26 | 0.28 |
| Soil temp (°C) | 3 h | 1.34 | **0.50** | 0.91 | 0.57 | 0.59 | 0.55 | 0.74 |
| CO2 (ppm) | 1 h | 21.18 | 27.33 | **19.14** | 20.87 | 20.23 | 19.57 | 19.72 |
| CO2 (ppm) | 3 h | 35.95 | 26.54 | 28.49 | 26.24 | 26.32 | 26.35 | **26.22** |

Best model vs best baseline (`ML_Evaluation_Evidence/metrics_best_model_summary.csv` se):

| Measurement | 1 h: best model, MAE, R² | Best baseline se kitna behtar | 3 h: best |
|---|---|---|---|
| Air temp | Random forest, 1.14 °C, R² 0.79 | Hour average se 21.7 % behtar | Hour average (kisi model ne beat nahi kiya) |
| Humidity | GRU, 2.97 % RH, R² 0.91 | Hour average se 8.9 % behtar | Hour average |
| Soil temp | Random forest, 0.23 °C, R² 0.92 | Last value se 51.4 % behtar | Hour average |
| CO2 | Ridge, 19.1 ppm, R² 0.74 | Last value se 9.7 % behtar | GRU, sirf 1.2 % behtar (koi khaas farq nahi) |

R² baad mein evidence files ke liye stored predictions se calculate kiya gaya; **application khud MAE, RMSE aur skill save karti hai, R² nahi**.

Forecasts page kisi model ko tab hi wazeh taur par behtar kehta hai jab woh simple guess ko **kam az kam 5 %** beat kare (`forecast_page.py` mein `CLEAR_GAIN = 0.05`).

### D2. Jeetne wale model alag alag kyun hain

| Sensor | Hamare data mein rawaiya | Models ke liye matlab |
|---|---|---|
| Air temperature | Tezi se badalta hai: mean 34.9 °C, polycarbonate ke andar dopahar ko maximum 62.9 °C; din ka pattern bohat strong | Dopahar ki garmi non-linear hai → 1 h par trees sab se ache; 3 h par "abhi" se zyada din ka waqt ahem hai, is liye hour average jeet gaya |
| Relative humidity | Temperature ke ulat chalti hai; raat ko aksar 100 % ke qareeb (median 88 %) | 1 h par GRU sab se acha (pichle ghanton ki sequence kaam aati hai); 3 h par din ka pattern hawi hai |
| Soil temperature | Dheema aur smooth (standard deviation 2.5 °C) kyunke mitti garmi jama rakhti hai | Haal ka trend bohat kaam ka → 1 h par forest/ridge ne last value ka error taqreeban aadha kar diya |
| CO2 | Noisy (585–902 ppm), din ki roshni mein photosynthesis se girta hai | 1 h par ridge (smooth weighted trend) sab se acha; 3 h par koi bhi din ke average ko wazeh taur par beat nahi karta |

**Data ki miqdaar:** sirf taqreeban 11 training din aur 3 din ka test. Isi liye complex models (LSTM/GRU) ne lagatar simple models ko beat nahi kiya, aur chand percent ke farq ko zyada ahmiyat nahi deni chahiye (`docs/requirements_and_architecture.md` bhi yahi kehta hai).

---

## E. 3D Digital Twin aur uska rule-based plant model

### E1. Rule-based vs machine learning

| | Rule-based model (plant) | Machine learning model (forecasts) |
|---|---|---|
| Rawaiya kahan se aata hai | Logon ke likhe formulas aur numbers | Recorded examples se seekha hua |
| Training data chahiye? | Nahi | Haan |
| Hamare case mein | Blender generator ke growth/health rules | Ridge, forest, boosted, LSTM, GRU |
| Haqeeqat se check ho sakta hai? | Abhi nahi: plant height, leaf count ya biomass naapa hi nahi gaya | Haan: unseen dino par test MAE |
| App mein label | **Simulated** | **Predicted** |

**Rule-based kyun?** Dataset mein ek bed, 16 din ka ek run aur **plant ki koi measurement nahi**. Is liye koi model yeh nahi seekh sakta ke buckwheat conditions par kaise react karta hai (`docs/requirements_and_architecture.md`). 10 October 2026 ko faisla record hua: rules ko saaf label ke saath rule-based simulation hi rakha jaye.

### E2. Plant model ke inputs (har din 7 conditions)

| Condition | Value kahan se aati hai (recorded-greenhouse base) | Generator optimum value |
|---|---|---|
| Air temperature | Us din ka recorded mean | 25 °C |
| Soil temperature | Us din dono soil probes ka mean | 22 °C |
| Relative humidity | Us din ka recorded mean | 65 % |
| Light (PAR) | Us din ki PAR > 0 wali readings ka mean (sirf din ki roshni) | 700 µmol/m²/s |
| Soil moisture | **Kaam ke qabil form mein naapi nahi gayi → generator value 70 %** | 70 % |
| Soil pH | **Sensor nahi → 6.5** | 6.5 |
| Soil EC | **Sensor nahi → 1.2 dS/m** | 1.2 dS/m |

CO2 input **nahi** hai (generator mein yeh disabled aur be-asar input hai).

### E3. Rules qadam ba qadam (`simulation/rules.py`)

1. **Har condition ka suitability score (0 se 1)**, ek assumed envelope (minimum, optimum, maximum) ke saath. Optimum par score 1, limit par ya us se bahar 0, aur darmiyan mein curve (power 1.6).

   | Condition | Min | Optimum | Max |
   |---|---|---|---|
   | Air temperature (°C) | 8 | 25 | 42 |
   | Soil temperature (°C) | 8 | 22 | 38 |
   | Humidity (% RH) | 25 | 65 | 95 |
   | Soil moisture (%) | 15 | 70 | 95 |
   | Light PAR (µmol/m²/s) | 100 | **750** | 1,600 |
   | Soil pH | 4.5 | 6.5 | 8.5 |
   | Soil EC (dS/m) | 0.2 | 1.2 | 3.0 |

2. **Environment score** = weighted average: temperature 0.28 (air 60 %, soil 40 %), moisture 0.24, light 0.20, humidity 0.12, pH 0.10, EC 0.06.
3. **Growth:** har din bed `0.30 + 0.70 × score` developmental days kamata hai. Kul jor ÷ 50 days to maturity = **growth factor** (0 = boya gaya, 1 = mature). Yahi **stage** tay karta hai: Germination → Seedling → Vegetative Growth → Branching Growth → Flowering → Full Flowering / Mature.
4. **Stress:** nau qism ke stress nikalte hain (drought, waterlogging, heat, cold, low light, high light, pH, EC, humidity). Combined stress = 0.75 × sab se bara + 0.25 × average.
5. **Memory ke saath health:** har din "felt stress" aaj ke stress ki taraf 35 % rasta tay karta hai. Agar felt stress > 0.15 ho to health girti hai (full stress par 0.05 per day); warna recover hoti hai. 0.55 se upar permanent **damage** jama hota hai. Health ≤ 0.05 ka matlab plant **dead**.
6. **30 plants:** har plant ±15 % tak kam ya zyada sensitive hai (fixed random seed 7), taake bed ek hi plant ki 30 copies na lage.
7. **Health states:** ≥ 0.90 Healthy, ≥ 0.70 Mild stress, ≥ 0.50 Moderate, ≥ 0.30 Severe, ≥ 0.05 Critical, us se neeche Dead.

### E4. 3D tasveer mein kya badalta hai (`assets/buckwheat_generator.py`)

| Kis se | Visual tabdeeli |
|---|---|
| Growth factor | Plant ka size, nodes aur pattiyon ki tadaad, branching, phool aana (stage) |
| Health (girti hui) | Patti ka rang hara se main stress ke rang ki taraf, phir damage barhne par gehre bhoore "necrotic" rang ki taraf |
| Health + main stress | Pattiyan zyada jhukti aur murti hain (drought aur heat mein sab se zyada), chhoti pattiyan, kuch pattiyan aur shaakhen gaib, kam aur chhote phool, severe halat mein upar wala tana jhuk jata hai (wilting) |
| Disease overlay | Generator mein mojood hai lekin **band** hai (`DISEASE_ENABLED = False`) |

Yeh sab **simulated visual andaze** hain, naapi hui biology nahi.

### E5. 3D view software se kaise jura hai
1. Blender + `scripts/export_plant_states.py` **plant libraries** `assets/exported/` mein export karte hain: `optimal`, `drought`, `heat_stress`, `combined_stress` (har ek mein 16 states), `recorded_greenhouse` (26 states) aur ek custom build. Har library mein `manifest.json` hota hai (har state ka din, growth, health, main stress, conditions) aur woh simulated marked hoti hai.
2. Jab koi simulated din dikhana ho, `frames.py` bilkul inhi conditions ke liye bani **exact** library use karta hai agar mojood ho (us din ya saath wale din ke liye bani). Warna `matching.py` **sab se qareeb wali pehle se bani state** chunta hai, cost = |growth ka farq| + 0.8 × |health ka farq| + 0.15 agar stress ki qism alag ho. App **farq batati hai**, is shakal ke jumle mein: "Growth differs by … and health by … (both on a 0 to 1 scale)".
3. "Build exact 3D frames" (Scenario Lab) Blender ko background mein chalata hai (`blender_build.py`), zyada se zyada 26 frames.
4. 3D Digital Twin page ka "Greenhouse now" panel live readings **sirf muqable ke liye** dikhata hai. **Simulated bed inhein use nahi karta.**

### E6. Rules ke asal numbers (code aur dataset se nikale gaye)

| Base | Day 9 | Day 21 | Day 30 | Day 50 |
|---|---|---|---|---|
| Generator optimum | Seedling, health 1.00 | Vegetative, 1.00 | Branching, 1.00 | Mature, 1.00 |
| Recorded greenhouse (koi change nahi) | Germination, 0.87, main stress low light | Vegetative, 0.67, low light | Vegetative, 0.52 | Flowering, 0.22 |
| Recorded + day 19 se drought | | | 0.37 (severe), drought | Saare 30 plants dead (day 40 tak 14 dead) |

Jo recorded average use hua (days 9–21): air 35.0 °C, humidity 75.9 %, soil 32.1 °C, daylight PAR 352 µmol/m²/s. Assumed optimum (25 °C, 65 %, 22 °C, 750 PAR) ke muqable mein rules ko **heat** aur **low light** stress nazar aata hai. Yeh assumed envelopes ke saath rules ka faisla hai, asal plants ki **measurement nahi**.

### E7. Plant model ki limitations
- App mein har parameter par likha hai "Assumption, not yet sourced or calibrated".
- Soil moisture, pH aur EC fixed defaults hain, is liye drought ya pH ka asar sirf what-if scenarios mein aata hai.
- 3D view sirf pehle se bani states exact dikha sakta hai; baqi dino par qareeb wali state dikhti hai.
- Yeh buckwheat ki measurements par fit kiya gaya biological growth model **nahi** hai.
- 3D bed live readings se update **nahi** hota. Yeh din ba din *recorded* daily means ke peeche chalta hai.

### E8. Forecasting aur 3D twin ka rishta
Sirf ek: Scenario Lab "Recorded greenhouse" mein recording ke baad wale din **typical recorded day** use karte hain (hour-of-day forecast ka daily average). ML forecasts (1 h/3 h) plant model ya 3D view ko **nahi** chalate.

---

## F. Evaluation metrics: MAE, RMSE, R², ROC aur confusion matrix

### F1. Regression vs classification
- **Regression** ek **number** predict karta hai: "ek ghante baad air temperature = 27.1 °C". Hamare saare forecasting models regression hain.
- **Classification** ek **category** predict karta hai: "healthy / diseased", "baarish / koi baarish nahi". Hamare paas koi trained classifier nahi.

### F2. MAE: Mean Absolute Error
`MAE = |predicted − actual| ka average`, measurement ki apni unit mein.
*Misaal:* actual 30, 32, 35; predicted 31, 31, 37 → errors 1, 1, 2 → MAE = 4/3 = **1.33 °C**. Matlab "average mein hum 1.33 °C ghalat hain." Samjhana asaan hai; yahi hamara main metric hai (FRQ-24).

### F3. RMSE: Root Mean Squared Error
`RMSE = √((predicted − actual)² ka average)`. Isi misaal mein: squares 1, 1, 4 → mean 2 → RMSE = **1.41 °C**. Bari ghaltiyan zyada wazan rakhti hain. Agar RMSE, MAE se bohat bara ho to matlab kuch forecasts bohat ghalat thay (maslan air temp 1 h: MAE 1.14 lekin RMSE 3.17, dopahar ke achanak uchhaal ki wajah se).

### F4. R²: coefficient of determination
`R² = 1 − (squared errors ka jor ÷ mean se squared farq ka jor)`. 1 = perfect, 0 = hamesha average guess karne jaisa, negative = us se bhi bura. Misaal: soil temp 1 h random forest R² = 0.92. **Evidence files mein calculate hua, app mein nahi.**

### F5. Skill (app mein use hota hai)
`skill = 1 − MAE_model ÷ MAE_baseline`. Misaal: soil temp 1 h, forest 0.226 vs last value 0.465 → skill = 1 − 0.486 = **0.514 (51 % behtar)**. `skill_vs_last_value` aur `skill_vs_hour_average` ki shakal mein save hota hai.

### F6. Confusion matrix aur ROC curve
- **Confusion matrix** classifier ke liye ginti karta hai ke har asal class ki kitni cheezein kis class mein predict huin (true positives, false positives, …).
- **ROC curve** us classifier ke liye hota hai jo probability deta hai: threshold badalne par true-positive rate aur false-positive rate ka trade-off dikhata hai; uske neeche ka area (AUC) iska khulasa hai.
- **Inhein predicted categories ya probabilities chahiye.** Hamare models continuous numbers dete hain (°C, % RH, ppm), is liye yeh plots **applicable hi nahi**. Yeh "bhool gaye" wali baat nahi. Agar baad mein koi classifier add karein (maslan "kya air temperature 40 °C se upar jayega?"), tab confusion matrix aur ROC applicable honge aur implement karne parenge.

### F7. Kya kahan calculate hota hai

| Metric | App calculate karti hai? | Kahan |
|---|---|---|
| MAE | Haan | `evaluate.py`, table `forecast_metrics.mae` |
| RMSE | Haan | `forecast_metrics.rmse` |
| Dono baselines ke muqable skill | Haan | `forecast_metrics.skill_vs_*` |
| R², bias | Nahi (sirf evidence) | `ML_Evaluation_Evidence/metrics_all_models.csv` |
| Confusion matrix, ROC | Applicable nahi (classifier nahi) | n/a |
| Plant model ki accuracy | **Evaluate nahi hui** (plant measurements nahi) | n/a |

---

## G. Model files aur unhein dikhane ka tareeqa

### G1. Kholne wali files
| Kya dikhana hai | Path (`D:\haseeb-fyp` ke andar) |
|---|---|
| Train/test split date aur features | `src\buckwheat_twin\ml\dataset.py` (`DEFAULT_TEST_START`, `FEATURE_SENSORS`, `TARGET_LAGS`, `split_by_time`) |
| Model definitions | `src\buckwheat_twin\ml\models.py` (`predict_tabular`, `fit_deep`) |
| Evaluation | `src\buckwheat_twin\ml\evaluate.py` |
| Training dataset | `dataset\data\data\2026\09\<day>\sensor_data.csv` (12–22 Sep train, 23–25 Sep test) |
| Stored results | `app_data\twin.sqlite3` (kisi bhi SQLite viewer se, table `forecast_metrics`) |
| Saved model files (saboot) | `models\sklearn\*.joblib`, `models\deep\*.pt`, `models\manifest.json`, `models\README.md` |
| Plant rules | `src\buckwheat_twin\simulation\rules.py` |

### G2. Commands (project folder se, conda env `buckwheat-twin` active ho)
| Maqsad | Command |
|---|---|
| Train, evaluate, errors aur forecasts print | `python -m buckwheat_twin train` (taqreeban 1 minute; **yeh `app_data\twin.sqlite3` ke stored results ko naye run se overwrite kar deta hai**) |
| Dikhana ke saved files load ho kar kaam karti hain | `python models\load_example.py` (random forest air temp 1 h MAE 1.14 °C aur GRU humidity 1 h MAE 2.97 % RH print karta hai) |
| Forecasting tests chalana | `python -m pytest tests\test_forecasting.py` |

> *Evaluation se pehle confirm karein:* `load_example.py` cloud preparation environment mein test hua, abhi aap ke laptop par nahi. Ghar par ek dafa chala lein.

### G3. Agar supervisor kahe "training process dikhao"
1. `ml/dataset.py` kholein aur `DEFAULT_TEST_START = 2026-09-23` aur `split_by_time` dikhayein: 23 Sep se pehle training targets, 23 Sep se test.
2. `ml/models.py` kholein: saat models, aur LSTM/GRU ke liye Adam, MSE, batch 64, early stopping wala loop.
3. App kholein → Forecasts → **Train and evaluate** (background mein chalta hai, progress bar). Ya `python -m buckwheat_twin train` chala kar printed table dikhayein.
4. "How accurate are the models" dikhayein: sirf test dino par predicted (orange) vs recorded (blue).
5. `models\` dikhayein aur weight files ke liye `load_example.py` chalayein.
6. Saaf kahiye: app har dafa dobara train karti hai; `models\` wali saved weights 24 October ko banaya gaya extra saboot hain.

---

## H. Architecture diagrams

### H1. Forecasting pipeline
```
 16 daily CSV files ──► importer (kharab lines skip, impossible values flag)
        │
        ▼
 cleaned readings (5 min) ──► 15-min means (gaps khaali hi rehte hain)
        │
        ├──► tabular examples (14 inputs) ──► 23 Sep par time split ──► baselines, ridge, forest, boosted
        │
        └┘
                                                    │
                  saare models UNHI test moments par score (1 h par 183, 3 h par 160)
                                                    │
                     MAE, RMSE, skill ──► SQLite ──► Forecasts page
                                                    │
         har target/horizon ka best model saare dino par dobara train ──► 25 Sep 23:00 se forecast
```

### H2. Rule-based twin pipeline
```
 cleaned readings ──► daily means (≥ 12 h readings) ──► har din ka label: Observed / Assumed / Predicted
                                     │                  (+ soil moisture, pH, EC = generator defaults)
 what-if preset ya custom values ────┤
                                     ▼
          rules.py: suitability → growth factor & stage; stress → health, damage (30 plants)
                                     │
                                     ▼
     frames.py / matching.py: exact exported state, ya qareeb wali + farq ki report
                                     │
                                     ▼
       twin:// → Qt WebEngine mein Three.js page state_XX.glb draw karta hai   (label: Simulated)
```

---

## I. Viva sawal o jawab: models aur twin

### 1. Basic sawal

**S1. Aap ne kaunse models use kiye?**
Do baselines (last value repeated, hour-of-day average), teen machine learning models (ridge regression, random forest, boosted trees) aur do deep learning models (LSTM aur GRU). Plant growth model alag se ek rule-based simulation hai.

**S2. Aap ke models kya predict karte hain?**
Air temperature, relative humidity, soil temperature (probe 1) aur CO2, ek ghanta aur teen ghante aage.

**S3. Yeh regression hai ya classification?**
Regression: har output ek number hai jiski unit hai.

**S4. MAE kya hai?**
Error ka average size, measurement ki unit mein. Hamare random forest ka ek ghante aage ka air-temperature forecast test dino par average mein 1.14 °C ghalat hai.

**S5. Aap ke paas kitni readings thin?**
12 se 28 September 2026 tak har 5 minute, kul 3,116 readings. 15-minute steps banane ke baad 717 training examples (1 h) aur 183 scored test moments.

### 2. Samajh wale sawal

**S6. Training aur testing kaise split ki?**
Time se, random nahi. Jin examples ka target 23 September se pehle hai woh train karte hain; 23 September se (23–25 Sep) ke moments test karte hain. Is se taqreeban 80 % training aur 20 % testing banti hai, lekin rule ek date hai.

**S7. Random split kyun nahi?**
Saath wali 15-minute readings taqreeban ek jaisi hoti hain. Random split "kal" ke padosiyon ko training mein daal deta aur test asal se behtar lagta. Time split asal istemaal jaisa hai: maazi se seekho, mustaqbil predict karo.

**S8. Future ka data training mein leak hone se kaise roka?**
(1) Har input waqt t ya us se pehle ka hai; (2) training mein sirf woh examples jin ka target time test start se pehle hai; (3) scaling aur hour averages sirf training data se banate hain; (4) ek test check karta hai ke koi training target test period mein na gire.

**S9. Jab data missing ho to kya hota hai?**
Kuch bhara nahi jata. Khaali 15-minute steps khaali rehte hain; jo example ya window gap ko chhue woh nikal diya jata hai. Charts gaps ko grey bands ki tarah dikhate hain.

**S10. "Hour-of-day average" ka exact matlab kya hai?**
Har 15-minute clock slot (din mein 96) ke liye us clock time par training targets ka average. 14:00 ka forecast training dino ke 14:00–14:14 ke average se karta hai.

**S11. Forecast horizon kya hai? Ek ghanta kitne steps hai?**
Kitna aage predict karte hain. Hamara step 15 minute ka hai, to 1 h = 4 steps aur 3 h = 12 steps.

**S12. 3 ghante par hour-of-day average kyun jeet jata hai?**
Teen ghante aage, abhi ki reading din ke waqt se kam batati hai, kyunke greenhouse ka mausam sooraj ke saath chalta hai. Sirf 11 training dino ke saath trained models us daily pattern se zyada kuch nahi seekh sake.

### 3. "Yeh kyun choose kiya?" wale sawal

**S13. LSTM aur GRU kyun use kiye?**
Yeh haal ke ghanton ki sequence parhte hain, jo time series ke liye munasib hai. Greenhouse forecasting ki literature (report mein Liu et al.) ne GRU ko accurate paya. Hum ne inhein simple models ke saath unhi test moments par insaf se compare kiya.

**S14. Sirf deep models kyun nahi?**
Taqreeban 11 training dino ke saath deep models ka jeetna zaroori nahi. Inhon ne lagatar trees ko beat nahi kiya. Baselines aur simple models rakhne se pata chalta hai ke complexity ka koi faida hai ya nahi.

**S15. Air temperature ke liye random forest kyun?**
Hum ne haath se nahi chuna. Saare models test hue, aur 1 h par forest ka MAE sab se kam tha (1.14 °C). Polycarbonate ke andar dopahar ki garmi non-linear hai, jisay trees achi tarah pakarte hain.

**S16. CO2 ke liye ridge kyun?**
1 h par iska error sab se kam tha (19.1 ppm). CO2 noisy hai, aur smooth weighted trend zyada flexible models se behtar generalise hua.

**S17. Plant model rule-based kyun hai, ML kyun nahi?**
Hamare paas plant ki koi measurement nahi (height, leaf count ya biomass nahi), is liye seekhne ko koi target hi nahi. ML wahan use hua jahan measured targets hain, yaani sensor values.

### 4. Implementation ke sawal

**S18. LSTM ka architecture dikhaiye.**
`ml/models.py`, `fit_deep` ke andar class `Network`: `torch.nn.LSTM(9, 32, batch_first=True)` phir `torch.nn.Linear(32, 1)`, sirf aakhri time step use hota hai. Input 24 × 9. 5,537 parameters. Adam (lr 0.001), MSE loss, batch 64, zyada se zyada 300 epochs, patience 25 ke saath early stopping.

**S19. Trained weights kahan hain?**
App weights save nahi karti; memory mein dobara train karti hai aur results SQLite mein save karti hai. Saboot ke liye, 24 October ko yahi models `models\` mein save kiye gaye (scikit-learn ke liye `.joblib`, PyTorch ke liye `.pt`), aur `models\load_example.py` inhein dobara load karta hai.

**S20. Kya results reproducible hain?**
Ridge, forest aur baselines seed 0 ke saath deterministic hain aur bilkul same aaye. LSTM/GRU bhi save karte waqt bilkul same aaye. Boosted trees computers ke darmiyan thore mukhtalif ho sakte hain (CO2 1 h: 19.82 vs 20.23 ppm).

**S21. App uncertainty kaise dikhati hai?**
Har forecast model ke average test error (MAE) ke ± ke saath dikhta hai, aur page batata hai ke model ne simple guess ko kam az kam 5 % beat kiya ya nahi.

**S22. Kisi din ke liye 3D bed kaise chuna jata hai?**
Rules us din ko simulate karte hain. Agar in conditions ke liye bilkul exact bani library ho to woh use hoti hai; warna growth, health aur stress type ke hisaab se sab se qareeb wali exported state dikhti hai, aur farq report hota hai.

### 5. Mushkil follow-up sawal

**S23. Aap ka test set sirf 3 din ka hai. Results par bharosa kaise?**
Sirf kuch had tak. Teen din unseen data par ek munasib pehla check dete hain, lekin chand percent ka farq ahem nahi, aur app aur report dono yeh kehti hain. Lambi recording chahiye.

**S24. Aap ka LSTM random forest se bura hai. Kya aap ne isay theek train nahi kiya?**
Zaroori nahi. Kam data par simple models aksar behtar generalise karte hain. LSTM ne early stopping aur unhi test moments ke saath kaam kiya. Yeh imandar natija hai.

**S25. Kya aap ka model kisi aur greenhouse par chalega?**
Verify nahi hua. Yeh ek greenhouse ke ek bed par September mein train aur test hua. Nayi jagah par dobara train karna hoga; split date ek setting hai (`DEFAULT_TEST_START`).

**S26. Kya 3D Digital Twin AI-based hai?**
Nahi. 3D bed assumed parameters wali rule-based simulation se aata hai, aur Simulated label hota hai. AI (ML) climate forecasts ke liye use hua.

**S27. To kya yeh waqai digital twin hai?**
Decision-support ke maani mein haan: yeh recorded greenhouse conditions ko din ba din mirror karta hai, live readings dikhata hai, forecast karta hai aur tabdeeliyan mehfooz tareeqe se try karne deta hai. Fully synchronised nahi: live readings 3D bed ko nahi chalatin, aur plant ki halat simulated hai, naapi hui nahi. Hamari report yeh farq batati hai (Tsaousidis et al.).

**S28. R², ROC ya confusion matrix kyun use nahi kiye?**
R² regression ke liye valid hai aur hum ne evidence ke liye calculate kiya (maslan soil temperature 1 h, R² 0.92), lekin app MAE aur RMSE dikhati hai kyunke yeh asal units mein hain. ROC aur confusion matrix ko categories chahiye, aur hamare paas classifier nahi, is liye yeh applicable nahi.

**S29. Plant model kehta hai bed ko "low light" stress hai. Kya yeh sach hai?**
Rules yeh tab kehte hain jab assumed optimum 750 µmol/m²/s ho aur recorded daylight average 352 ho. Naape gaye plants se check nahi hua. Evaluation se pehle tay kar lein ke isay sirf ek misaal se zyada kuch pesh karna hai ya nahi.

**S30. Zyada data ho to kya behtar karenge?**
Lamba test period, naye run ke liye nayi split date, models ko dobara train aur compare karna (proposal wala TCN bhi), soil moisture calibrate karna, plant height/leaf count naap kar rule parameters fit ya replace karna, aur live readings record karna taake forecast abhi se shuru ho.

---
*Cross-references:* forecast aur scenario charts kahan hain → Document 4; test cases TC-09 se TC-13 → Document 5; khule masail → *Things to Confirm Before Evaluation*.
