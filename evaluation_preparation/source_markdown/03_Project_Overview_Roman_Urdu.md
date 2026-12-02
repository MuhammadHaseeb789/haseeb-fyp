# Document 3: Poora Project Overview aur Problem ki Justification

**Maqsad:** project ko bilkul shuru se samjhana, us shakhs ko bhi jis ne kabhi digital twin ka naam na suna ho, aur yeh batana ke yeh kaam karna kyun zaroori hai.
**Sources:** final report (`final_doc_solved.docx`, Chapters 1–3 aur 9), approved proposal (`docs/26 - AI Based Digital Twin For Sustainable Crop Growth.pdf`), purani SRS, `README.md`, `docs/requirements_and_architecture.md` aur code.

> **Statistics ka rule.** Neeche sirf wohi statistics hain jo aap ki report mein pehle se cite hain: FAO 2017 [1] aur Pakistan Economic Survey 2024–25 [2]. Presentation tayyar karte waqt 23 October 2026 ko inhein un sources se check kiya gaya tha. Crop losses ke baare mein koi aur number source ke baghair mat dein.

---

## A. Domain, subdomain, specific problem, proposed solution

Yeh chaar alfaaz bade se chhote ki taraf jate hain, jaise map par zoom karte hain.

| Level | Matlab | Hamare project mein |
|---|---|---|
| **Domain** | Bara field | **Agriculture** (khurak ki paidawar, sustainable crop management) |
| **Subdomain** | Uske andar chhota hissa | **Smart agriculture / precision farming**: controlled-environment (greenhouse) kheti ke liye sensors, data, AI aur digital twins |
| **Specific problem** | Woh khaas mushkil jis par focus hai | Ek chhota greenhouse jo kam research wali fasal (**buckwheat**) uga raha hai, uske paas koi sasta tool nahi jo live sensing, data checking, forecasting, crop simulation aur visual model ko ek saath de. Is liye halaat der se samajh aate hain aur resources zaya hote hain |
| **Proposed solution** | Jo hum ne banaya | Ek sasta **AI-based digital twin**: Windows application jo greenhouse rig ka live aur recorded data parhti hai, uski quality check karti hai, trained models se mausam forecast karti hai, bed ko asal ya "what-if" conditions mein simulate karti hai aur 3D mein dikhati hai |

**Ek jumle mein:** *Agriculture (domain) mein, smart greenhouse farming (subdomain) ke andar, buckwheat jaisi kam istemaal hone wali faslon ke chhote kashtkaron ke paas koi sasta integrated monitoring aur prediction tool nahi (problem), is liye hum ne greenhouse buckwheat bed ka ek sasta AI-based digital twin banaya (solution).*

---

## B. Problem asaan alfaaz mein

### B1. Aam agricultural problem (report se)
- Agriculture ko kam resources se zyada logon ka pet bharna hai. FAO ke mutabiq **2050 tak taqreeban 9.7 billion log** honge aur demand kam az kam **50 % zyada** hogi [1].
- Pakistan mein 2024–25 mein agriculture ka **GDP mein taqreeban 23.5 %** hissa tha aur **37 % se zyada labour force** isi mein thi [2].
- Fasal ka intezam abhi bhi zyada tar **haath se dekh kar** hota hai. Halaat har waqt badalte hain lekin check kabhi kabhar hota hai aur koi record nahi rehta, is liye stress der se nazar aata hai aur paani, bijli aur khaad zaya hoti hai.

### B2. Buckwheat kyun, greenhouse kyun
- Proposal ne **under-utilised, climate-resilient crops** ko target kiya tha (misaal ke taur par fonio). Asal mein jo fasal ugayi gayi woh **common buckwheat** (*Fagopyrum esculentum*) hai: chhota life cycle, kam nutrients ki zaroorat, gluten-free, aur nisbatan kam study hui [4].
- Buckwheat **garmi aur khushki ke liye sensitive** hai, khaas taur par shuru ki growth aur phool aane ke waqt [4]. Pakistan ki zyada tar garmiyan iski pasandeeda range se bahar hain, is liye controlled greenhouse use kiya gaya.

### B3. Sirf sensor readings kaafi kyun nahi
Sensor batata hai "abhi 58 °C hai". Lekin yeh nahi batata:
- aap ke paas jo data hai woh poora aur qabil-e-bharosa hai ya nahi (gaps, power cuts, impossible values);
- agle ghanton mein kya hone wala hai (forecasting);
- agar halaat badlein to fasal kaise react karegi (simulation);
- yeh sab photos aur plants ke saath ek jagah kaise dekhein.

### B4. Faida kis ko ho sakta hai
Greenhouse experiments karne wale students aur researchers, chhote kashtkar, aur supervisors/evaluators jinhein saaf dekhna hai ke kaunsi values naapi gayi hain aur kaunsi model se aayi hain. *(Yeh report Section 4.2.3 ki user classes hain. Project asal kashtkaron ke saath test nahi hua; yeh claim mat karein.)*

### B5. Hamare apne data ke masail jo project ko sambhalne pare (verified)
- 3,116 readings, yaani expected five-minute slots ka **68.6 %**; **11 logging gaps**, sab se lamba **43.4 ghante** (26–28 Sep).
- Power cut ki wajah se 21 September ki file ke aakhir mein **124 NUL bytes**.
- 20 September ko **6 impossible light readings** (sensor ki mumkin range se upar).
- 26 September ko soil temperature probe 2 ki **37 missing values**.
- **694 readings ki koi photo nahi**, 639 kaali raat wali frames, aur camera hilaya gaya: **16 camera positions**.
- Soil moisture **uncalibrated raw counts** mein hai; **pH ya EC sensor nahi**; **plant height ya leaf count naapa nahi gaya**.

### B6. Assumptions aur limitations (imandari se bataiye)
- Ek bed, ek run, 16 din ka data; forecasts 3 din par test hue.
- Plant growth model 3D generator ke **assumed** parameters use karta hai; yeh calibrate nahi hua.
- System decision support hai. **Desktop application greenhouse ka koi equipment control nahi karti** (ESP32 firmware ka apna fan relay rule hai; Document 1, S20 dekhein).

---

## C. Hamara solution: sensor se screen tak

### C1. Asal workflow (code mein verified)

```
1. Sensors (air temp/humidity, 2 soil temp, 2 soil moisture, CO2, NPK, PAR)
        │  wires: I2C, 1-Wire, analogue, UART, RS485/Modbus
2. ESP32 sensor node: har sensor apne timer par parhta hai, har second ek JSON line bhejta hai
        │  USB serial cable
3. Raspberry Pi logger: latest reading rakhta hai; har 5 minute time lagata hai,
   1920×1080 photo leta hai, us din ki sensor_data.csv mein row jorta hai
        │                                         │
        │ folders PC par copy                     │ dashboard HTTPS par jawab deta hai (Tailscale)
        ▼                                         ▼
4. Desktop application (Buckwheat Digital Twin)
   ├─ Import + validation (files kabhi nahi badalti)          → Data Integrity page
   ├─ History charts + har lamhe ki photo                     → Growing Conditions page
   ├─ Har 5 s live readings                                   → Live Monitoring page
   ├─ Forecasting: 7 models, unseen dino par test             → Forecasts page
   ├─ Rule-based plant simulation, recorded ya what-if        → Scenario Lab page
   └─ Pehle se exported states se Three.js 3D bed            → 3D Digital Twin page
```

### C2. Har hisse ka maqsad
| Hissa | Maqsad |
|---|---|
| ESP32 | Bohat saare mukhtalif sensors ki reliable aur waqt par reading |
| Raspberry Pi | Time-stamp, photos, storage, live dashboard |
| CSV files + photos | Pakka, asal record (kabhi modify nahi hota) |
| SQLite database | Jo app add karti hai: photo measurements, camera labels, sowing date, forecast results |
| ML forecasting | "1 ya 3 ghante baad mausam kaisa hoga?", naape gaye error ke saath |
| Rule-based simulation | "Rules ke mutabiq in conditions mein plants ka kya hoga?" |
| 3D view | Simulated halat ko dekhna aur samjhana asaan |

### C3. Har value ka label hai (ek bari khoobi)
| Label | Matlab |
|---|---|
| **Live** | Abhi Pi se parhi gayi; save nahi hoti |
| **Observed** | Rig ne record ki |
| **Manual** | Kisi insaan ne type ki (sowing date, camera labels) |
| **Predicted** | Trained model ka output, test error ke saath |
| **Simulated** | Rule-based plant model ka output |

### C4. Digital twin kya hai? (rozmarra ki misaal)
Ek **flight simulator** sochiye jo ek asal hawai jahaz se jura ho. Simulator jahaz ki asal position aur instruments copy karta hai (monitoring), pilot ko batata hai ke agle kuch minute mein kya hoga (prediction), aur pilot simulator mein koi khatarnak maneuver try kar sakta hai, asal jahaz ko koi khatra nahi (what-if). Digital twin kisi physical cheez ke liye yahi karta hai: yahan greenhouse ka buckwheat bed.

Ek aur simple misaal: **cricket match ki analysis screen** live score dikhati hai (live data), overs ki history (records), predicted final score (forecast) aur "agar yeh abhi out ho jaye to?" (scenario).

---

## D. Hamara project mukhtalif kyun hai (bina mubalgha)

### D1. Aam approaches se muqabla

| Approach | Kya deti hai | Kya kami hai | Hamara project |
|---|---|---|---|
| Basic greenhouse monitoring | Current readings | History, forecasts, simulation | Shamil hai (Live Monitoring) |
| Sensor dashboard | Readings ke graphs | Data quality report, prediction | Shamil hai, saath plain-language data integrity |
| Threshold automation | Limit par device on/off (maslan fan) | Samajh, prediction | Sirf ESP32 firmware mein (fan relay); app kuch control nahi karti |
| Historical visualisation | Maazi ke trends | Photos aur fasal se link | Charts har lamhe ki photo se jure hain |
| Forecasting system | Future climate values | Aksar fasal ya 3D view nahi | 7 models, unseen dino par evaluate, error bars ke saath |
| 3D digital twin | Fasal ka visual model | Aksar game engine ya ghane sensors chahiye | Aam Windows app mein rule-based 3D bed, Blender ya GPU ki zaroorat nahi |

**Hamara combination:** live + recorded data, transparent data quality, evaluated forecasting, scenario simulation aur andar bana 3D bed, ek sasti desktop app mein, aur har value par uske source ka label.

**Yeh kehne se bachein:** "duniya mein pehla" ya "akela". Report ehtiyat se kehti hai: "to the best of the team's knowledge, no fully functional digital twin is available on the market for a small greenhouse crop such as buckwheat". Isi jumle tak rahiye.

### D2. Abhi kya *nahi* deta
- 3D bed **live readings se nahi chalta**, aur plant ki halat **simulated hai, naapi hui nahi**.
- App se irrigation ya ventilation ka automatic control nahi.
- Alerts ki history nahi; live readings save nahi hotin.
- pH/EC sensing nahi; soil moisture uncalibrated; naape gaye plant data se growth ya yield prediction nahi.
- Single user, koi accounts nahi.

### D3. Prototype vs monitoring system vs control system vs digital twin
| Term | Matlab | Kya hum yeh hain? |
|---|---|---|
| Prototype | Idea saabit karne ke liye pehla chalta hua version | **Haan**, research prototype |
| Monitoring system | Readings jama karke dikhata hai | **Haan**, iska hissa |
| Automated control system | Khud mahol badalta hai | **Nahi** (sirf firmware ka fan rule) |
| Digital twin | Asal system se jura virtual copy, monitor, predict aur explore ke liye | **Decision-support ke maani mein haan**; fully synchronised twin nahi, kyunke plant wala hissa simulated hai aur live readings 3D bed update nahi kartin |

---

## E. Objectives, scope aur limitations

### E1. Main objective (aim, report Section 1.6)
Greenhouse buckwheat bed ka ek AI-based digital twin banana jo environmental monitoring, data validation, forecasting, growth simulation aur 3D visualisation ko jor kar sochi samjhi aur sustainable crop management mein madad de.

### E2. Specific objectives aur unka status

| # | Objective | Status (code/tests mein verified) |
|---|---|---|
| 1 | Pi se live aur recorded dataset se data lena, files badle baghair | Implement hua (live client; read-only importer; test jo check karta hai ke source files nahi badlin) |
| 2 | Data validate karna aur missing values, damaged files, gaps aur impossible readings saaf zubaan mein batana | Implement hua (Data Integrity page) |
| 3 | History ko har lamhe ki photo ke saath jure charts mein dikhana, aur photos naapna | Implement hua (Growing Conditions; photo measurement aur 16 camera positions) |
| 4 | Baseline, ML aur deep models train karke unseen dino par evaluate karna | Implement hua (7 models, 23 Sep par split) |
| 5 | Recorded ya user ki di hui conditions ke liye scenario engine | Implement hua (rule-based) |
| 6 | App ke andar interactive 3D model, Blender ya dedicated GPU ke baghair | Implement hua (Qt WebEngine mein Three.js) |
| 7 | Test, document aur Windows application ki tarah package karna | Implement hua (129 tests, user guide, PyInstaller build) |

### E3. Intended users
Students aur researchers (primary), supervisors aur evaluators, aur developers jo system ko maintain karte hain (report 4.2.3).

### E4. Scope (andar) aur scope se bahar
- **Andar:** rig as data source, live acquisition, import aur validation, history aur photos, photo measurement, forecasting, scenario engine, 3D twin, tests, Windows packaging.
- **Bahar:** equipment control, user accounts, cloud hosting, naape gaye plants se growth/yield prediction.

### E5. Proposal/purani SRS ke muqable mein planned ya adhoora
| Pehle plan | Ab |
|---|---|
| Fasal: fonio | Buckwheat (jo asal mein ugayi) |
| Web dashboard + cloud (Firebase/MongoDB), MQTT | Desktop app + local SQLite; USB serial aur HTTPS |
| Unity/WebGL | App ke andar Three.js |
| pH aur EC sensors | Mojood nahi |
| LSTM/GRU/TCN se crop growth/yield prediction | 7 models se climate forecasting; TCN nahi hua; growth rule-based hai |
| Ghair maamooli halaat par alarms | Sirf live readings par optional watch ranges (default mein koi set nahi) |
| Roles aur login | Implement nahi hua (single user) |
| Height aur notes jaisi manual observations (project notes mein R8) | Implement nahi hua; sirf sowing date aur camera labels manual hain |

### E6. Aage behtari (report Chapter 9 aur project notes)
Soil moisture calibrate karna; pH/EC sensors lagana; plant height aur leaf count naap kar rule parameters fit karna ya growth model train karna; live readings save karna aur alerts dena; fixed camera aur scale marker; photos se disease/stress detection; pest monitoring; multi-user access.

---

## F. Project mukhtalif lambai mein

### F1. 30 second ka taaruf
"Hamara project greenhouse ke buckwheat bed ka ek AI-based digital twin hai. ESP32 aur Raspberry Pi se jure sensors har paanch minute greenhouse ko photo ke saath record karte hain. Hamari Windows application live readings dikhati hai, recorded data mein masail check karti hai, trained models se temperature, humidity, soil temperature aur CO2 ka ek aur teen ghante aage forecast karti hai, aur fasal ko asal ya what-if conditions mein interactive 3D view mein simulate karti hai. Har value par label hai ke woh live, observed, predicted ya simulated hai."

### F2. Ek minute ki wazahat
"Agriculture ko kam resources se zyada paida karna hai, aur zyada tar fasal ki monitoring abhi bhi haath se hoti hai. Buckwheat jaisi kam istemaal wali faslon ke liye yeh aur bura hai, aur buckwheat garmi aur drought ke liye sensitive hai. Hum ne ek greenhouse bed ke liye sasta digital twin banaya. Hardware ki taraf ESP32 air temperature aur humidity, do soil temperature probes, do soil moisture probes, CO2, NPK aur light parhta hai aur Raspberry Pi ko bhejta hai, jo har paanch minute ek reading aur photo save karta hai. Software ki taraf ek Python desktop application yeh data badle baghair import karti hai aur gaps, power-cut wali file aur impossible values report karti hai. Yeh photos ke saath jure history charts, Pi se live readings, aur saat models ke forecasts dikhati hai, simple baselines se LSTM aur GRU tak, jo un dino par test hue jo inhon ne kabhi nahi dekhe. Ek ghante aage, chaaron measurements ke liye trained models ne simple forecasts ko beat kiya. Hamare Blender generator se port kiya gaya rule-based plant model growth aur health simulate karta hai, aur bed app ke andar 3D mein draw hota hai."

### F3. Panel ke liye teen minute ki wazahat
1. **Problem (30 s):** khurak ki demand barh rahi hai, resources mehdood hain; Pakistan mein agriculture GDP ka 23.5 % hai. Monitoring haath se hoti hai; buckwheat jaisi faslon ko technology kam milti hai; buckwheat garmi aur khushki ke liye sensitive hai.
2. **Goal (15 s):** ek sasta digital twin jo chhote greenhouse ke raw sensor data ko samajh aur prediction mein badal de.
3. **Hardware (30 s):** ESP32 ke saath SHT45, do DS18B20, do capacitive soil probes, MH-Z19C, ek NPK probe aur RS485 par PAR sensor. USB se camera wale Raspberry Pi tak (report camera log se isay Raspberry Pi 5 batati hai). Har 5 minute ek CSV row aur 1920×1080 photo. September run: 3,116 readings, 2,422 photos.
4. **Data quality (20 s):** importer files kabhi nahi badalta; is ne 11 gaps, ek power-cut file, 6 impossible light values aur 37 missing soil values dhoondhin, aur app har ek ko saaf zubaan mein samjhati hai.
5. **Forecasting (40 s):** 15-minute steps, 23 September par time se split. Saat models unhi test moments par. Ek ghante aage: air temperature mein random forest 1.14 °C, humidity mein GRU 2.97 %, soil temperature mein random forest 0.23 °C, CO2 mein ridge 19.1 ppm; sab ne simple forecasts ko beat kiya. Teen ghante aage time-of-day average kisi bhi model jitna acha tha, jo 11 training dino ke saath expected hai.
6. **Simulation aur 3D (30 s):** Blender generator ke rules 30 plants ki har din ki growth aur health nikalte hain, recorded greenhouse ke peeche ya kisi what-if change ke saath, maslan day 19 se drought. 3D bed app ke andar Three.js se draw hota hai; har output par Simulated label hai aur har parameter assumption ke taur par listed hai.
7. **Akhir (15 s):** 129 automated tests, Windows package, user guide. Agla qadam: lamba data, rules calibrate karne ke liye plant measurements, aur zyada sensors.

### F4. "Aap kaunsa problem hal kar rahe hain, aur kaise?"
"Buckwheat jaisi kam istemaal wali faslon ke chhote greenhouse kashtkaron ke paas apne growing conditions ko fasal ke saath dekhne, check karne aur pehle se samajhne ka koi sasta tareeqa nahi. Hum isay digital twin se hal karte hain: sensors aur Raspberry Pi data jama karte hain, aur hamari application usay validate karti hai, tested models se mausam forecast karti hai, aur fasal ko simulate karke 3D mein dikhati hai."

### F5. "Aap ke project mein naya kya hai?"
"Koi ek algorithm nahi, balke integration aur imandari. Hum live aur recorded sensing, plain-language data quality reporting, unseen dino par evaluate hui forecasting, scenario engine aur andar bana 3D bed ek sasti desktop application mein jorte hain, ek kam study hui fasal ke liye. Aur har value par live, observed, manual, predicted ya simulated ka label lagate hain taake koi simulation ko measurement na samjhe."

---

## G. Viva sawal o jawab: overview aur justification

### 1. Basic sawal

**S1. Aap ka project ek line mein?**
Greenhouse ke buckwheat bed ka AI-based digital twin jo growing conditions ko monitor, check, forecast aur simulate karta hai aur bed ko 3D mein dikhata hai.

**S2. Digital twin kya hai?**
Kisi asal system ki virtual copy jo usi ke data se update rehti hai, aur usay monitor karne, predict karne aur asal cheez ko khatre mein daale baghair tabdeeliyan try karne ke kaam aati hai.

**S3. Aap ka domain aur subdomain kya hai?**
Domain: agriculture. Subdomain: IoT, AI aur digital twins ke saath smart agriculture / precision greenhouse farming.

**S4. Buckwheat kyun?**
Yahi fasal asal mein project greenhouse mein ugayi gayi: chhota cycle, nutritious, gluten-free aur kam study hui, lekin garmi aur drought ke liye sensitive, is liye iski monitoring faidamand hai.

**S5. System kaun use karega?**
Greenhouse experiments karne wale students aur researchers, aur supervisors aur evaluators. Chhote kashtkaron ke kaam aa sakta hai, lekin unke saath test nahi hua.

### 2. Samajh wale sawal

**S6. Monitoring aur digital twin mein kya farq hai?**
Monitoring readings dikhati hai. Twin unhein fasal ke model se jorta bhi hai, aage kya hoga woh predict karta hai, aur what-if tabdeeliyan test karne deta hai.

**S7. Sirf sensor readings kaafi kyun nahi?**
Yeh nahi batatin ke data missing ya ghalat hai, aage kya hoga, ya fasal kaise react karegi. Hamari app data quality checks, forecasts aur simulation add karti hai.

**S8. Aap ke objectives kya hain?**
Saat: live aur recorded data lena, usay validate karna, photos ke saath history dikhana, forecasting models train aur evaluate karna, scenario engine dena, interactive 3D bed dikhana, aur system ko test/document/package karna.

**S9. Scope mein kya hai aur kya bahar hai?**
Andar: data acquisition, validation, history, forecasting, simulation, 3D, tests aur packaging. Bahar: equipment control, user accounts, cloud hosting, naapi hui growth ka prediction.

**S10. Aap ke project mein "AI" kaise use hua?**
Machine learning aur deep learning models greenhouse ka mausam forecast karte hain. Plant growth wala hissa rule-based hai, AI nahi, aur us par simulation ka label hai.

### 3. "Yeh kyun choose kiya?" wale sawal

**S11. Khule khet ke bajaye greenhouse kyun?**
Buckwheat Pakistan ki sakht garmi aur khushki ko achi tarah bardasht nahi karta; greenhouse mein mahol ko qareeb se naapa ja sakta hai aur, jahan equipment ho, badla bhi ja sakta hai.

**S12. Fonio se buckwheat par kyun shift kiya?**
Buckwheat hi asal mein ugaya aur record kiya gaya; proposal ne fonio ko under-utilised fasal ki misaal ke taur par liya tha.

**S13. SRS wale web dashboard ke bajaye desktop app kyun?**
Ek greenhouse, ek user; server, accounts ya hosting ki zaroorat nahi. Supervisor ke saath tay hua.

### 4. Implementation ke sawal

**S14. Aap ne kitna data jama kiya?**
12 September 17:41 se 28 September 11:57, 2026 tak: 16 daily CSV files, 3,116 readings, 1920 × 1080 ki 2,422 photos.

**S15. Fasal kab boyi gayi aur yeh kyun ahem hai?**
4 September 2026 (manual data ke taur par save). Yeh dates ko "days after sowing" mein badalti hai, is liye simulation mein recording days 9 se 21 ko cover karti hai. *Note: report ka live screenshot 5 October 2026 ko boye gaye naye bed ka hai; confirm karein ke aap ka demo build kaunsi date use karta hai.*

**S16. Main results kya thay?**
Data ke masail files badle baghair dhoonde aur report kiye gaye; ek ghante aage chaaron measurements ke liye trained models ne simple forecasts ko beat kiya; scenario engine Blender generator se bilkul match karta hai; 129 automated tests.

### 5. Mushkil follow-up sawal

**S17. Agar plant ki halat simulated hai to kya yeh waqai digital twin hai?**
Yeh decision-support digital twin hai: recorded conditions mirror karta hai, live readings dikhata hai, mausam predict karta hai aur tabdeeliyan explore karne deta hai. Asal plants ke saath fully synchronised nahi kyunke hamare paas plant measurements nahi thin, aur live readings 3D bed ko update nahi kartin. Hum yeh saaf batate hain.

**S18. Aap ko kaise pata ke aap ka simulation buckwheat ke liye sahi hai?**
Hum yeh claim nahi karte. Hum ne verify kiya ke Python rules Blender generator ko bilkul reproduce karte hain, lekin parameters assumptions hain jo abhi calibrate nahi hue. Calibration ke liye naapi hui plant height aur leaf counts chahiye.

**S19. Agar har component kahin aur mojood hai to naya kya hai?**
Ek kam study hui fasal ke liye ek saste tool mein integration, transparent data quality reporting, aur measured, predicted aur simulated values ka sakhti se label.

**S20. Kya yeh project ek asal kashtkar ke liye qabil-e-amal hai?**
Hardware sasta hai aur app aam Windows PC par GPU ke baghair chalti hai. Kashtkaron ke saath field test nahi hua; yeh future work hai.

**S21. Kya aap ke system ne paani ya bijli bachayi?**
Naapa nahi gaya. System behtar faislon mein madad deta hai, lekin bachat saabit karne wala koi experiment hamare paas nahi. Yeh claim mat karein.

**S22. Main limitations kya hain?**
Ek chhota run (16 din, 3 test din); uncalibrated soil moisture; pH/EC nahi; plant measurements nahi; assumed plant parameters; run ke dauran camera hila; 3D live data se nahi chalta.

**S23. Future work kya hai?**
Plant measurements ke saath lambi recording, rule parameters calibrate ya replace karna, calibrated sensors, alerts ke saath live data save karna, photos se health aur pest detection, aur multi-user access.

---
*Cross-references:* technologies → Document 1; models aur twin → Document 2; demonstration → Document 4; requirements aur tests → Document 5.
