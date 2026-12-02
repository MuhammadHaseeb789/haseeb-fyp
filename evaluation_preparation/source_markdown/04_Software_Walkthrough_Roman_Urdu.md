# Document 4: Software ka Step-by-Step Walkthrough

**Maqsad:** application ko confidence ke saath demonstrate karna aur har page, chart aur value samjhana.
**Sources:** `src/buckwheat_twin/ui/*.py` (pages), `docs/user_guide.md`, `simulation/*.py`, `ml/*.py`, dataset aur report ke screenshots (Figures 16–21).

> **Pehle page ka naam check karein.** Current source code mein sidebar aur page title par **"Forecasts"** likha hai. README, user guide aur woh packaged build jis se report ka live screenshot liya gaya, wahan **"Climate Outlook"** likha hai. Dono ek hi page hain. Evaluation se pehle apna demo build kholein aur wohi naam lein jo woh dikhata hai.

---

## 0. Window

- **Sidebar**, kaam ke hisaab se groups:
  - **Monitor** → Live Monitoring
  - **Analyse** → Growing Conditions, Data Integrity
  - **Predict & simulate** → Forecasts (Climate Outlook), Scenario Lab, 3D Digital Twin
- Sidebar ka **"Buckwheat bed"** card sowing ke baad ka din dikhata hai aur yeh ke rig jawab de raha hai ya nahi.
- **Top bar:** aap kahan hain (breadcrumb), live connection pill (click karein to Live Monitoring par wapas), date aur time, aur **Light | Dark** switch (har jagah lagta hai, charts aur 3D samait, restart ke baghair, aur yaad rehta hai).
- Har page par ek rangeen **label** hai jo batata hai ke kis qism ki values dikh rahi hain: **Live, Observed, Manual, Predicted, Simulated**.

---

## A. Har page ki wazahat

### A1. Live Monitoring (labels: Live, Manual)

1. **Maqsad:** greenhouse ke sensors **is waqt** kya parh rahe hain.
2. **Kya nazar aata hai:**
   - **Status card**: Live, Connecting, Reconnecting (wajah aur agli koshish ke saath), Sign-in refused, ya Not set up.
   - **Sensor cards** groups mein: air, CO2 aur light, soil, aur soil nutrients. Yani air temperature, relative humidity, CO2, light (PAR), soil temperature probes 1 aur 2, soil moisture probes 1 aur 2, nitrogen, phosphorus, potassium.
   - Har card par: value bilkul waise jaise Pi ne bheji (exact number ke liye hover karein), app khulne ke baad aayi readings ki ek chhoti **trend line**, aur muqable ke liye ek line jo **September dataset mein record hui range** batati hai.
   - **Warnings** list: koi sensor jis ne value nahi bheji, aisi value jo instrument de hi nahi sakta, Pi ke jawab se gaib field (us ka card chhup jata hai), ya optional watch range se bahar reading.
   - **Refresh every** (2–600 s, default 5 s) aur **Retry now**.
   - **Buckwheat crop (Manual)**: Save ke saath sowing date; aaj sowing ke baad ka kaunsa din hai.
   - Recorded dataset ka khulasa card (Observed).
3. **Data kahan se:** Raspberry Pi dashboard par `GET /api/sensors`, `live/client.py` aur `ui/live_feed.py` ke zariye.
4. **Value ki qism:** **Live** (abhi naapi, save nahi hoti), sowing date **Manual**, dataset summary **Observed**.
5. **Interaction:** refresh interval badalna, retry, sowing date set karna.
6. **Pehle kya dekhein:** status (kya Live hai?) aur woh time jab readings aayin.
7. **Misaal:** "Air temperature 31.2 °C, 21:31:48 par aayi. September recording ki range 22.2 se 62.9 °C thi, to yeh dekhi hui range ke andar hai." *(31.2 sirf misaal hai; 22.2–62.9 °C asal cleaned dataset ki range hai.)*
8. **Units ki ehtiyat:** soil moisture **uncalibrated probe ke raw counts hain; kam ka matlab zyada geela**. Yeh percentage nahi. Live feed koi unit nahi bhejti; jo unit dikhti hai woh recorded dataset wali hai.
9. **Watch ranges:** `config.toml` mein `[thresholds]` ke neeche set hoti hain; **default mein koi set nahi**.

**Mumkinah sawal**
- *Kya live readings save hoti hain?* Nahi. Sirf memory mein rehti hain, chhoti trend history samait (NFRQ-11).
- *Agar Pi offline ho?* Aakhri readings unke time ke saath grey reh jati hain; page dobara try karta hai, har dafa thora zyada intezar, zyada se zyada ek minute.

### A2. Growing Conditions (label: Observed)

1. **Maqsad:** recording ke dauran greenhouse ka mahol kaise badla, har lamhe ki photo ke saath.
2. **Kya nazar aata hai:**
   - **Period:** Whole recording, Last 24 hours recorded, Last 3 days recorded, ya ek din; saath **from** aur **to** dates.
   - **Measurements:** kaunse charts dikhane hain. Har ek ka apna chart aur scale, ek **shared time axis** par:
     - Temperature (°C): Air, Soil probe 1, Soil probe 2
     - Relative humidity (% RH)
     - Soil moisture (raw counts, kam = zyada geela): probe 1 aur 2
     - Carbon dioxide (ppm)
     - Light PAR (µmol/m²/s)
     - Nutrient probe (mg/kg, N, P, K: "ek signal teen tarah se")
   - **Grey bands:** woh waqt jab logger ne kuch record nahi kiya.
   - **Laal cursor** jo har chart par chalta hai; exact values wala **tooltip**; daayein taraf us lamhe ki **photo** aur saari readings, sowing ke baad ke din ke saath.
   - **Summary** table: har dikhayi gayi measurement ka minimum, average, maximum, readings ki tadaad aur **availability** (five-minute slots ka hissa jin mein value hai).
   - **Previous / Next / Play**, arrow keys, **Daylight photos only**, **Hide impossible values**.
   - **View this day in the 3D twin**.
3. **Data source:** cleaned CSV readings; photos `dataset/images` se, CSV ke `image` column ke zariye.
4. **Qism:** **Observed** (recorded). Impossible values sirf display mein chhupti hain; tick hata kar dekh sakte hain.
5. **Pehle kya dekhein:** grey bands (data kahan missing hai), phir temperature ka roz ka utaar charhao.
6. **Misaal (report, Figure 17):** 24 September 12:01 par (sowing ke baad day 20) readout **58.7 °C aur 29.9 % RH** dikhata hai; photo `img_20260924_120136.jpg` hai. Polycarbonate ke andar dopahar ki garmi saaf nazar aati hai.

### A3. Data Integrity (labels: Observed, Manual)

1. **Maqsad:** recorded data kitna poora aur qabil-e-bharosa hai, asaan alfaaz mein.
2. **Summary tab:** har check ka ek status:
   - **Consistent**: check hua, kuch ghalat nahi
   - **Missing information**: data gaib hai (yeh kharab sensor ka saboot *nahi*)
   - **Confirmed problem**: koi tay rule toota (impossible value, damaged file, duplicate time)
   - **Not evaluated**: records is sawal ka jawab de hi nahi sakte (maslan sensor accuracy)
   Checks yeh hain: Readings received, Logging gaps, Sampling regularity, Duplicate times, Empty sensor values, Impossible values, Unreadable values, File damage, Photo collection, Photo light and camera positions. Har ek batata hai kya mila, kyun ahem hai, aur **kaunsa rule use hua**. **Koi overall score nahi** diya jata. Ek table har sensor ki usable, empty aur impossible values dikhati hai, aur ek chart har din expected readings ka hissa dikhata hai.
3. **Issue log, Gaps, Files** tabs: har issue (time, measurement, qism, value), har gap (shuru, khatam, lambai) aur har file (rows, skipped lines, NUL bytes).
4. **Camera positions** tab: **Measure photos** (background task, pehli dafa chand minute) brightness, green share aur din/raat naapta hai aur photos ko positions mein group karta hai. Aap kisi position ko label de sakte hain (Manual).
5. **Bolne ke liye verified facts:** expected five-minute slots mein se 3,116 mile = **68.6 %**; **11 gaps, sab se lamba 43.4 h**; **124 NUL bytes** (21 Sep); **6 impossible PAR values** (20 Sep); soil temperature 2 ki **37 khaali values** (26 Sep); kul 44 issues. Photos: 1,290 daylight, 639 dark, 493 lamp-lit (nazar aati lekin PAR = 0), 694 readings bina photo, **16 camera positions**.
6. Report ke mutabiq Summary mein 1 Consistent, 5 Missing information, 2 Confirmed problem aur 1 Not evaluated tha (TC-03).

**Mumkinah sawal:** *Kya aap ne impossible values delete kar din?* Nahi. Woh raw data mein rehti hain; sirf charts aur analysis wali cleaned copy mein khaali hoti hain (NFRQ-09).

### A4. Forecasts / Climate Outlook (label: Predicted)

1. **Maqsad:** air temperature, humidity, soil temperature aur CO2 ke 1 aur 3 ghante aage ke machine learning forecasts, aur un par kitna bharosa karein.
2. **Train and evaluate** button: har model ko 12–22 Sep par train aur 23–25 Sep par test karta hai (taqreeban ek minute, window chalti rehti hai, progress bar). Results save ho jate hain, to agli dafa page unhi ke saath khulta hai.
3. **Tabs:**
   - **Outlook:** har measurement ka ek card. 1 h aur 3 h ke liye: forecast ka time, value, **± usual error** (test MAE), model, aur faisla (**Beats simple guess** / **No better than simple guess** / **Mixed**). Model tab hi "beat" karta hai jab woh kam az kam **5 %** behtar ho. Card click karein to chart banta hai.
   - **How accurate are the models:** Measurement aur Ahead chunein; har model ke error ki table (best bold mein), "Compared with the last value", "Compared with the hour average" aur "Test moments" ke saath; aur **sirf test dino** ka chart.
   - **All results:** har measurement aur horizon ke liye best model vs best simple guess, faisle ke saath.
4. **Data source:** SQLite ki `forecast_*` aur `forward_*` tables, jo `ml/evaluate.py` aur `ml/forward.py` banate hain.
5. **Qism:** **Predicted**. **Forecasts recording ke khatam hone (25 Sep 23:00) se shuru hote hain, aaj se nahi**, aur page yeh batata hai. Live readings use nahi hotin.
6. **Misaal:** "26 Sep 00:00 ka air temperature: random forest se 27.1 °C ± 1.14. Yeh prediction hai jiska average test error 1.14 °C hai, measurement nahi. Us waqt logger ne kuch record nahi kiya, is liye check nahi ho sakta."

### A5. Scenario Lab (label: Simulated)

1. **Maqsad:** "Rules ke mutabiq in conditions mein bed ka kya hoga?"
2. **Controls:**
   - **Base conditions:** **Recorded greenhouse** ya **Generator optimum** (section B dekhein).
   - **What if:** No change, Drought, Waterlogging, Heat stress, Cold stress, Low light, pH stress, EC stress, Combined stress. **From that day** column mein koi bhi value badlein to woh **Custom** ho jata hai.
   - **From day** (default 19) aur optional **and return to … on day** (default 38).
   - Values ki table: **Normal** (recording follow karte waqt **Average**, sirf parhne ke liye) aur **From that day**. Soil moisture, pH aur EC par amber **star** hai kyunke rig inhein is shakal mein naapta hi nahi.
   - **Use recorded averages as normal** (sirf Generator optimum ke saath): air temp, soil temp, humidity aur daylight PAR recording ke averages se bhar deta hai.
3. **Charts** (horizontal axis = simulated **days after sowing**, 0–50):
   - **Growth** (0 boya → 1 mature): yeh scenario (solid, bhara hua) aur muqable ke liye **optimal conditions** (grey dashed).
   - **Bed health** (1 healthy · 0 dead): average plant (hara) aur sab se kamzor plant (laal).
   - **Stress by cause** (0 kuch nahi · 1 severe): teen sab se bari wajahen.
   - **Bands:** hara = rig ke record kiye hue din (days 9–21); neela = recording ke baad, predicted typical day; **orange wash** = woh din jin par what-if change lagta hai.
4. **Day slider:** aisa text, "Day 30: Vegetative Growth, growth 0.65. Bed health moderate stress (0.52). Main stress: too little light. Growing at 70 % of the ideal rate.", saath yeh ke us din ki conditions kahan se aayin.
5. **Buttons:** **Show this day in 3D**, **Play in 3D** (dino ki range animate), **Build exact 3D frames** (Blender background mein; Blender na mile to grey).
6. **Assumptions tab:** rules jo bhi number use karte hain, har ek ka source "Assumption, not yet sourced or calibrated".
7. **Qism:** **Simulated**. Greenhouse ko kuch nahi bheja jata.

### A6. 3D Digital Twin (label: Simulated; "Greenhouse now" Live hai)

1. **Maqsad:** app ke andar 30 plants wala simulated bed.
2. **Controls:** **Scenario** (Optimal, stress scenarios, Recorded greenhouse, latest custom build), **Growth state** slider, **Play growth**, **View**: Reset / Front / Side / Top, **Auto-rotate**. Mouse: ghumane ke liye drag, zoom ke liye scroll, hilane ke liye right-drag.
3. **Daayan panel:** simulated stage, sab se lambe plant ki height, bed ki health, main stress, aur woh conditions jo rules ne us state ke liye use kin.
4. **Greenhouse now:** latest live readings **sirf muqable ke liye; simulated bed inhein use nahi karta**.
5. **Upar note** (jab kisi aur page se bheja jaye): view bilkul unhi conditions ke liye bana hai ya sab se qareeb wala pehle se bana, aur kitna farq hai.
6. **Misaal (report Figure 20):** Optimal scenario, day 50: Full Flowering / Mature, healthy bed.

---

## B. Recorded greenhouse values vs generator optimum values (sab se zaroori)

### B1. Yeh kya hain

| | Recorded greenhouse | Generator optimum |
|---|---|---|
| Matlab | Jo conditions rig ne asal mein record kin, din ke average | Ideal values jin ke saath plant generator likha gaya |
| Code mein source | `simulation/recorded.py`: cleaned readings ke daily means | `simulation/rules.py`: `Parameters.baseline` |
| Air temperature | Har din ka mean (recorded days 9–21 ka average **35.0 °C**) | **25 °C** |
| Soil temperature | Dono probes ka mean (average **32.1 °C**) | **22 °C** |
| Relative humidity | Har din ka mean (average **75.9 %**) | **65 %** |
| Light (PAR) | PAR > 0 wali readings ka mean (average **352 µmol/m²/s**) | **700 µmol/m²/s** |
| Soil moisture | Kaam ke qabil nahi (raw counts) → **70 %** default | **70 %** |
| Soil pH / EC | Sensor nahi → **6.5 / 1.2 dS/m** | **6.5 / 1.2 dS/m** |
| Screen par label | Observed (recorded din), Assumed (recording se pehle), Predicted (baad mein) | Simulated (assumption) |

Kisi din ko ginne ke liye **kam az kam 12 ghante ki readings** (144 five-minute readings) chahiye. 4 September ki sowing ke saath: 12 Sep (day 8) mein sirf 73 readings thin, is liye days 0–8 **pehle teen recorded dino ka average** use karte hain (Assumed); days 9–21 (13–25 Sep) **Observed** hain; day 17 (21 Sep, power cut ke baad 75 readings) **day 16 ko dohrata hai**; days 22–50 **typical recorded day** use karte hain (Predicted).

### B2. Kya optimum scientifically proven hai?
**Nahi. Isay proven ideal mat kahiye.** Yeh Blender plant generator ki default configuration hai, aur app har parameter par "Assumption, not yet sourced or calibrated" likhti hai. Yeh ek **chuna hua reference** hai, buckwheat ki validated requirement nahi. Do baatein madad karti hain:
- Aap ki report ki literature [4] germination ka optimum taqreeban **24–26 °C** aur **32 °C** se upar phoolon ko nuqsan batati hai, to 25 °C munasib hai, lekin baqi numbers (maslan 750 PAR, 70 % moisture) ka source nahi.
- Chhota sa farq: generator ki **baseline light 700** hai, lekin envelope ka **optimum light 750** hai. Is liye "Generator optimum" mein light ka score 1 se zara kam hai, aur environment score 1.00 nahi, 0.98 hai.

### B3. Dono ka muqabla kaise hota hai
Rules har condition ko 0 (limit par ya bahar) se 1 (envelope optimum par) tak score dete hain. Optimum se farq **stress** ban jata hai (maslan air 25 °C se upar → heat stress). Health tab hi girti hai jab stress ek threshold se upar **lagatar** rahe.

### B4. "Recorded optimum se zyada/kam" ka matlab kaise samjhein
- **Recorded air 35 °C vs optimum 25 °C:** rules ko heat stress nazar aata hai (optimum aur maximum 42 ke darmiyan 17 darjon mein se 35 das darje upar hai).
- **Recorded daylight PAR 352 vs optimum 750:** rules ko low light stress nazar aata hai.
- **Iska matlab:** ek **chune hue reference se farq**, jisay assumed rules judge karte hain. Yeh **simulated warning** hai, asal plants mein naapa hua masla nahi. Asal plants kabhi naape nahi gaye.
- **Asal numbers:** bina change recording follow karne par simulated bed ki health day 9 par 0.87, day 21 par 0.67 aur day 30 par 0.52 hai (main stress: low light; kuch dino heat). Generator optimum mein health 1.00 rehti hai aur bed day 50 par mature hota hai.

### B5. Kya kahein
"Optimum woh reference hai jis ke saath plant generator banaya gaya. Hum recorded greenhouse ko is se compare karte hain taake dikhe ke rules kaise react karte hain. Parameters par assumption ka label hai; inhein calibrate karne ke liye naapa hua plant data chahiye."

---

## C. Har zaroori chart

### C1. Growing Conditions ke charts
- **X axis:** date aur time (saare charts ka ek). **Y axis:** measurement ki unit (chart title mein).
- **Lines:** Temperature chart: Air (neela), Soil probe 1 (orange), Soil probe 2 (hara). Baqi: ek ek line (soil moisture aur NPK ki do/teen).
- **Baayein se daayein parhein:** waqt guzar raha hai; roz ki lehrein din/raat ka cycle hain.
- **Zyada/kam:** dopahar ko air temperature zyada (62.9 °C tak), raat ko kam (minimum 22.2 °C). Humidity iske ulat chalti hai.
- **Achanak upar ya neeche:** sunrise/sunset, darwaza ya fan, paani dena, ya sensor ki gharbar ho sakti hai. **Sirf data se pata nahi chal sakta ke kaunsa.** Doosre saboot ke baghair kisi spike ko asal waqia mat kahiye.
- **Gaps (grey bands):** 1.5 × 5 min se lambe woh waqt jab koi reading nahi. Line jaan boojh kar tori jati hai (`with_breaks`). Gap ka matlab **record nahi**, zaroori nahi ke sensor kharab ho: power, network aur logger ka rukna sab ek jaisa dikhta hai.
- **Chhupi values:** "Hide impossible values" ke saath 6 impossible PAR readings draw nahi hotin.
- **Kya nateeja nahi nikal sakta:** plant growth, mitti mein paani ka percentage (moisture uncalibrated hai) ya tabdeeliyon ki wajah.

### C2. Forecasts, Outlook chart
- **X axis:** waqt, forecast start (25 Sep 23:00) se 24 h pehle aur baad. **Y axis:** measurement ki unit.
- **Neeli line/area:** recorded values. **Dashed khari line "Recorded | Forecast"**: jahan recording khatam hoti hai.
- **Error bars wale orange dots:** +1 h aur +3 h par model forecasts, bar = ± test MAE.
- **Grey band wali grey dashed line:** typical day ± usual error.
- **Gaps:** 25 Sep 23:00 ke baad logger ne taqreeban kuch record nahi kiya (26 Sep ka gap), is liye muqable ke liye neeli line nahi.

### C3. Forecasts, "How accurate are the models" chart
- **Sirf test din** (23–25 Sep). **Neela:** recorded. **Orange:** chune hue model ka forecast. **Grey dashed:** reference ke liye hour-of-day average.
- Orange jitna neele ke qareeb, utna behtar. Test dino ke gaps bhi tooti line ki tarah rehte hain.

### C4. Scenario Lab ke charts
- **X axis:** simulated days after sowing (0–50). **Y axes:** growth factor 0–1; health 0–1; stress 0–1.
- Farq pehchanein: grey dashed = optimal reference; hara band = recorded conditions wale din; neela band = predicted din; orange wash = what-if period.
- **Girti hui health line** ka matlab hai rules stress jama kar rahe hain, yeh nahi ke asal plants mar rahe hain.

### C5. Data Integrity ka "Readings per day" chart
Har din expected five-minute readings ka kitna hissa mila (% of expected). Chhote bars = gaps wale din (maslan power cut ke baad 21 Sep, 26 aur 28 Sep).

---

## D. Historical data aur images

1. Pi har reading aur photo ek hi timestamp ke saath save karta hai, aur photo ka path CSV ke `image` column mein likhta hai (maslan `images/2026/09/24/img_20260924_120136.jpg`).
2. Importer us column ke zariye har reading ko uski photo se jorta hai (`data/photos.py`, `link_photos`), statuses **OK, MISSING, EMPTY, UNREADABLE** ke saath.
3. Jo photo dikhti hai **wohi hai jiska naam us reading mein likha hai**, is liye time ki matching design ke hisaab se bilkul exact hai; qareeb ke waqt ka andaza nahi lagaya jata. Agar reading ki photo nahi (694 readings), panel wajah batata hai.
4. **Limitations:** camera hilaya gaya (16 positions), is liye pixels mein plant ka size poore arse mein compare nahi ho sakta; raat ki frames kaali (639) ya lamp wali (493) hain; green share mein ghaas phoos bhi gini jati hai.
5. **Dono ko saath kaise samjhein:** photo se halaat samjhein (dhoop, andhera, lamp on) aur dekhein ke plants kaise lag rahe thay. Is se plant growth ke numbers mat nikaliye; koi naape nahi gaye.

---

## E. Scenarios aur forecasts

| Feature | Inputs | Kya use karta hai | Output | Kya saabit nahi kar sakta |
|---|---|---|---|---|
| Forecasts (1 h / 3 h) | Recorded readings | Trained ML models | Future sensor value ± test MAE | 25 Sep ke baad kuch bhi; ke live halaat match karenge |
| Typical day | Saare recorded din | Har 15-min slot ka average | 24 h profile ± error | Kisi khaas din ka mausam |
| Scenario Lab | Base (recorded/optimum), what-if values, din | **Rules** (assumed parameters) | Har din growth, health, stress | Asal plant ka response |
| 3D Digital Twin | Simulated growth/health/stress | Pehle se exported GLB states | 3D bed ki tasveer | Asal plant ki shakal |

- Scenarios **kabhi hardware nahi badalte**; sirf software mein hain (NFRQ-18).
- **Forecast ko history se compare karna:** "How accurate are the models" mein (sirf test din).
- **Uncertainty:** ± test MAE ki shakal mein; yeh average hai, is liye kisi ek forecast ka error is se bara bhi ho sakta hai (RMSE, MAE se bara hai).

---

## F. Live demonstration script (taqreeban 8–10 minute)

**Shuru se pehle:** laptop charged; Tailscale connected; demo build ek dafa khol liya ho; sowing date saved; Forecasts pehle se trained (demo ke dauran dobara train *na* karein jab tak koi na kahe; ek minute lagta hai aur stored run overwrite ho jata hai); Scenario Lab ka exact build optional hai (Blender chahiye).

1. **Live Monitoring (1 min).** "Yeh is waqt ka greenhouse hai, har 5 second Raspberry Pi se parha ja raha hai." **Connected**, received time, kisi card ki trend line aur recorded range dikhayein. Bataiye ke soil moisture raw counts hai. Crop card (sowing ke baad ka din) dikhayein. Ek dafa **Light/Dark** badlein.
   - *Agar Pi offline ho:* "Pi yahan se nahi mil raha, is liye page aakhri readings grey karke rakhta hai aur khud dobara try karta hai. Baqi application recorded data par chalti hai." 21 Oct ke live connection ke saboot ke taur par report ka Figure 21 dikhayein.
2. **Data Integrity (1 min).** Summary parhein: slots ka 68.6 %, 11 gaps, 124 NUL bytes wali power-cut file, 6 impossible light values, 37 khaali soil values. "Sab report hua, kuch badla nahi."
3. **Growing Conditions (1.5 min).** Ek din chunein, dopahar par hover karein: tooltip, laal cursor, photo aur readings saath chalte hain. Kisi **grey band** ki taraf ishara karein. **24 Sep 12:01** par rukein: 58.7 °C. **View this day in the 3D twin** click karein.
4. **3D Digital Twin (1 min).** Note parhein (exact ya closest). Front/Top, Auto-rotate, Play growth use karein. Kahiye: "Simulated hai, photo se naapa nahi gaya."
5. **Scenario Lab (1.5 min).** Recorded greenhouse + No change: hara band (days 9–21) aur neela band (predicted) dikhayein. Phir **What if: Drought from day 19**: health girti hai (day 30: 0.52 ke bajaye 0.37; day 50 tak saare plants dead). **Assumptions** tab kholein: "har number assumption hai."
6. **Forecasts (1.5 min).** Outlook cards: value, ± error, model, faisla. Phir **How accurate are the models**: air temperature 1 h, random forest 1.14 °C vs hour average 1.46 °C, "un 183 test moments par naapa jo models ne kabhi nahi dekhe." Bataiye ke 3 h par hour average jeet jata hai.
7. **Akhir (30 s).** "Live, observed, predicted aur simulated values par hamesha label hota hai. Ek ghante aage chaaron measurements ke liye trained models ne simple forecasts ko beat kiya. Plant model assumed parameters wala rule-based model hai; agla qadam plants ko naap kar isay calibrate karna hai."

---

## G. Viva sawal o jawab: software walkthrough

### 1. Basic sawal
**S1. App mein kitne pages hain?** Chhe: Live Monitoring, Growing Conditions, Data Integrity, Forecasts (Climate Outlook), Scenario Lab aur 3D Digital Twin.

**S2. Live, Observed, Manual, Predicted aur Simulated labels ka kya matlab hai?** Abhi Pi se parha; rig ne record kiya; insaan ne dala; trained model ka output test error ke saath; rule-based plant model ka output.

**S3. Charts par grey bands kya hain?** Woh waqt jab logger ne kuch record nahi kiya (7.5 minute se zyada). Un ke upar se line kabhi nahi guzarti.

**S4. Soil moisture ki unit kya hai?** Uncalibrated capacitive probe ke raw counts; kam ka matlab zyada geela; yeh percentage nahi.

### 2. Samajh wale sawal
**S5. Kya gap ka matlab sensor fail hua?** Nahi. Gap ka matlab record nahi. Power cut, network ya logger ka rukna sab ek jaisa dikhta hai. 21 September ka gap power cut ke baad ka hai (file mein NUL bytes).

**S6. Air temperature itna zyada (62.9 °C) kyun?** Sensor dhoop mein polycarbonate greenhouse ke andar hai. Values sensor ki range ke andar hain, is liye waise hi rakhi gayin.

**S7. Chart ke saath wali photo kahan se aati hai?** CSV row ke `image` column se: wohi photo jo usi reading ke saath li gayi.

**S8. Forecasts 25 September se kyun shuru hote hain, aaj se kyun nahi?** Models us aakhri lamhe se forecast karte hain jis se pehle chhe lagatar ghante ki recorded readings hon. Live readings save nahi hotin aur models unhein use nahi karte.

**S9. Forecast par "± 1.14" ka kya matlab?** Test dino par model ka average absolute error. Yeh aam error hai, guaranteed had nahi.

### 3. "Yeh kyun choose kiya?" wale sawal
**S10. Recorded aur optimum dono base kyun dikhaye?** Recorded dikhata hai ke rules asal greenhouse ko kaise judge karte hain; optimum ideal reference dikhata hai. Dono ka muqabla batata hai ke halaat reference se kitne door thay.

**S11. Smooth charts ke liye gaps bhar kyun nahi diye?** Bharne se aisi values ban jatin jo kabhi naapi hi nahi gayin, aur forecasts gumrah ho sakte. Hum gaps report karte hain.

**S12. 3D view kabhi kabhi "closest pre-built view" kyun kehta hai?** Sirf exported states bilkul exact draw ho sakti hain. Baqi conditions ke liye hum qareeb tareen state dikhate hain aur batate hain kitna farq hai, taake koi isay exact drawing na samjhe.

### 4. Implementation ke sawal
**S13. "Train and evaluate" dabane par kya hota hai?** Ek background thread 15-minute examples banata hai, 23 Sep par split karta hai, aath jobs mein se har ek ke liye saat models train karta hai, unhein unhi test moments par score karta hai, best models ko saare dino par dobara train karta hai, 25 Sep 23:00 se forecast karta hai aur sab kuch SQLite mein save karta hai.

**S14. "Build exact 3D frames" kya karta hai?** Ek job file likhta hai aur Blender ko background mein chalata hai (zyada se zyada 26 frames) taake bed bilkul inhi conditions ke liye bane; Blender ki window nahi khulti aur original model nahi badalta.

**S15. Sowing date kahan save hoti hai?** `app_data/twin.sqlite3` ki `meta` table mein (project copy mein `sowing_date = 2026-09-04`).

### 5. Mushkil follow-up sawal
**S16. Kya 3D bed aaj ke asal plants dikha raha hai?** Nahi. Yeh chune hue din aur scenario ka simulated bed dikhata hai. Saath wala "Greenhouse now" live hai lekin plants ko nahi badalta.

**S17. Scenario kehta hai recorded conditions mein bed stress mein hai. Kya asal plants stress mein thay?** Maloom nahi. Yeh assumed parameters ke saath rules ka faisla hai. Plant health naapi nahi gayi.

**S18. Photos mein dhoop lagti hai, phir light "low" kyun?** Rules daylight PAR ke daily mean (352) ko assumed optimum 750 se compare karte hain. Polycarbonate ke andar PAR kam ho jata hai. Optimum ka source nahi, is liye isay simulation ka natija samjhein.

**S19. Code mein page ka naam Forecasts hai lekin guide mein Climate Outlook. Sahi kaunsa?** Ek hi page hai; versions ke darmiyan label badla. *Confirm karein ke aap ka demo build kaunsa label dikhata hai.*

**S20. Agar evaluator kahe aaj se live forecast karke dikhao?** Supported nahi: models recording ke khatam hone se forecast karte hain. Live readings save karke abhi se forecast karna future work mein listed hai.

---
*Cross-references:* model ki tafseel → Document 2; har page ke requirements aur test cases → Document 5.
