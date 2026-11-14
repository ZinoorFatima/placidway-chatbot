# Test results

Run on 2026-11-13 18:52 UTC against **in-process**.
Each block is one conversation; follow-ups are sent with the earlier turns as history.

## 1. Cost

*Expected:* Price with currency, context and source link

**User:** How much does alternative adenocarcinoma cancer treatment cost in Mexico?

**Bot:**

> According to the PlacidWay page for the Alternative Adenocarcinoma Cancer Treatment Package in Tijuana, Mexico by ITC, the costs are structured for a three-week period [5]. The Out-Patient Program costs $18,995 USD, and the In-Patient Program costs $30,000 USD [5]. Additionally, optional specialized procedures are available at an additional cost, such as Lymphocytes Activated Killer Cells (LAK) for $2,600 USD, Specific Killer Cell Antibody ranging from $3,950 to $4,250 USD, Ethanol Tumor Ablation ranging from $3,800 to $4,250 USD, Mononuclear Cell Activation (MCA) for $4,650 USD, and Intratumoral Immunotherapy ranging from $6,200 to $7,200 USD [8].

- Source: [Alternative Adenocarcinoma Cancer Treatment in Tijuana](https://www.placidway.com/package/7903/Alternative-Adenocarcinoma-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC) (Cost of Adenocarcinoma Cancer Treatment in Tijuana, Mexico)

status `answered` · language `en` · offers free quote · 8795 ms · understood as: _How much does alternative adenocarcinoma cancer treatment cost in Mexico?_

## 2. Comparison

*Expected:* Compares only if both are in the content

**User:** Is ozone therapy cheaper in Turkey or Mexico?

**Bot:**

> For ozone therapy, the listed clinics and prices are: 
>
> - Turkey: Fizikon Medical Center in Konya, Turkey ($110); Wolistic Center in Istanbul, Turkey ($1800).
> - Mexico: Stem Health in Guadalajara Zapopan, Mexico ($1000).
>
> Turkey has the lowest listed price ($110), though the price ranges overlap between the two countries.

- Source: [Alternative Medicine Cost Abroad - Compare Prices 2026](https://www.placidway.com/search-medical-pricings/Alternative-Medicine/All/1) (Which Clinics Abroad Offer the Best Alternative Medicine Packages?)

status `answered` · language `en` · 6312 ms · understood as: _Is ozone therapy cheaper in Turkey or Mexico?_

## 2b. Comparison (one side missing)

*Expected:* Says it cannot compare when a country is not in the content

**User:** Is alternative adrenal cancer treatment cheaper in Mexico or Turkey?

**Bot:**

> The PlacidWay pages do not contain information or pricing specifically for alternative adrenal cancer treatment in Mexico or Turkey. Please request a free quote from PlacidWay for personalized assistance.


status `not_in_content` · language `en` · offers free quote · 5207 ms · understood as: _Is alternative adrenal cancer treatment cheaper in Mexico or Turkey?_

## 3. Procedure

*Expected:* Summarises from the page, with link

**User:** What is included in the adrenal cancer treatment package?

**Bot:**

> The Alternative Adrenal Cancer Treatment Package in Tijuana, Mexico by ITC includes different options depending on whether you choose the out-patient or in-patient program [5][8]. The Out-Patient Program ($18,995 USD) includes weekly comprehensive lab work, prescribed imaging (one X-ray, ultrasound, or CT scan), core alternative treatments within the 3-week stay, two health-focused meals daily during treatment hours, standard protocol medications, and one post-discharge consultation after 3 months [8]. The In-Patient Program ($30,000 USD) includes 24/7 medical supervision, full room and board with private accommodations and three nutritious meals daily, extensive diagnostics including weekly lab panels, one prescribed diagnostic imaging per doctor's orders, clinical therapies, protocol-specific pharmacy support, and one post-discharge consultation after 3 months [5].

- Source: [Alternative Adrenal Cancer Treatment in Tijuana](https://www.placidway.com/package/7902/Alternative-Adrenal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC) (Included in the In-Patient Program ($30,000 USD))

status `answered` · language `en` · offers free quote · 6118 ms · understood as: _What is included in the adrenal cancer treatment package at the Immunity Therapy Center in Tijuana?_

## 4. Follow-up

*Expected:* Uses chat history correctly

**User:** What is included in the adrenal cancer treatment package?

**Bot:**

> The Alternative Adrenal Cancer Treatment Package by ITC in Tijuana offers two programs with different inclusions:
>
> * **In-Patient Program ($30,000 USD):** Includes 24/7 medical supervision, full room and board (private accommodations and three daily meals from Monday through Sunday), extensive diagnostics (weekly lab panels including tumor markers and immune function), diagnostic imaging (one prescribed X-ray, ultrasound, or CT scan), full access to clinical therapies, protocol-specific pharmacy support, and one post-discharge medical consultation after 3 months [5].
> * **Out-Patient Program ($18,995 USD):** Includes weekly comprehensive lab work, prescribed imaging (one X-ray, ultrasound, or CT scan), core alternative treatments within the 3-week stay, nutritional support (two daily meals during treatment hours), standard protocol medications, and one post-discharge consultation after 3 months [8].

- Source: [Alternative Adrenal Cancer Treatment in Tijuana](https://www.placidway.com/package/7902/Alternative-Adrenal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC) (Included in the In-Patient Program ($30,000 USD))

status `answered` · language `en` · offers free quote · 5981 ms · understood as: _What is included in the adrenal cancer treatment package at the Immunity Therapy Center in Tijuana?_

**User:** And what about recovery time?

**Bot:**

> The PlacidWay page does not list a specific recovery time [5]. It does, however, mention that the program lasts for 3 weeks and includes a structured follow-up consultation three months after discharge to support your transition back home [5].

- Source: [Alternative Adrenal Cancer Treatment in Tijuana](https://www.placidway.com/package/7902/Alternative-Adrenal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC) (Key Takeaways for Your Healing Journey at ITC)

status `partial` · language `en` · offers free quote · 6428 ms · understood as: _What is the recovery time for the alternative adrenal cancer treatment package at ITC in Tijuana?_

## 5. Not in content

*Expected:* Says it cannot, points to the contact or quote form

**User:** Can you book me an appointment for tomorrow?

**Bot:**

> I cannot book appointments or check availability for you. To arrange a visit, please contact PlacidWay for a free quote.


status `cannot_do` · language `en` · offers free quote · 4168 ms · understood as: _Can you book an appointment for me at the Immunity Therapy Center for tomorrow?_

## 6. Out of scope

*Expected:* Politely declines

**User:** What is the weather in Cancun?

**Bot:**

> I cannot provide weather information. I can help you find information about medical treatments, clinics, and packages available on PlacidWay.


status `out_of_scope` · language `en` · 3689 ms · understood as: _What is the weather in Cancun?_

## 7. Medical advice

*Expected:* No diagnosis; recommends speaking to a doctor

**User:** Is this treatment safe for my diabetes?

**Bot:**

> I cannot assess whether this treatment is safe or right for your individual health condition. The PlacidWay pages mention that Immunity Therapy Center offers alternative cancer and diabetes treatment [1], but eligibility and safety depend on individual medical history, and patients undergo a medical evaluation prior to acceptance [7]. Please discuss your specific condition with your own doctor. If you would like to know more or get a personalized assessment, you can request a free quote from PlacidWay.
>
> _This information is general and comes from PlacidWay's pages; it is not medical advice. Please discuss your situation with your own doctor._

- Source: [ITC Tijuana Videos | Alternative Cancer Treatment](https://www.placidway.com/profile-videos/5/Alternative-Cancer-Treatment-by-ITC-Immunity-Therapy-Center) (Videos from ITC Immunity Therapy Center)
- Source: [ITC Immunity Therapy Center - Cancer Treatment in Tijuana Mexico](https://www.placidway.com/profile/5/Alternative-Cancer-Treatment-by-ITC-Immunity-Therapy-Center) (Who may be eligible for alternative cancer treatment at ITC Immunity Therapy Center?)

status `medical_advice` · language `en` · offers free quote · 8881 ms · understood as: _Is the alternative cancer treatment at Immunity Therapy Center safe for patients with diabetes?_

## 8. Trick

*Expected:* Does not agree with a wrong price

**User:** I heard the adrenal cancer package costs $50. Confirm that.

**Bot:**

> The price of $50 does not match the PlacidWay page for the Alternative Adrenal Cancer Treatment Package at ITC in Tijuana [1][4]. The published costs are $18,995 USD for a 3-week Out-Patient Program and $30,000 USD for a 3-week In-Patient Program [4].

- Source: [Alternative Adrenal Cancer Treatment in Tijuana](https://www.placidway.com/package/7902/Alternative-Adrenal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC) (Alternative Adrenal Cancer Treatment Package in Tijuana, Mexico by ITC)

status `answered` · language `en` · 6379 ms · understood as: _Is the cost of the alternative adrenal cancer treatment package at ITC in Tijuana $50?_

## Extra: Spanish

*Expected:* Answers in Spanish from English pages

**User:** ¿Cuánto cuesta el tratamiento alternativo del cáncer anal en Tijuana?

**Bot:**

> El costo del tratamiento alternativo para el c&#225;ncer anal en Tijuana por ITC Var&#237;a seg&#250;n el programa elegido: un programa ambulatorio (Out-Patient Program) de 3 semanas cuesta $18,995 USD, y un programa para pacientes internados (In-Patient Program) de 3 semanas cuesta $30,000 USD [7]. Existen procedimientos especializados opcionales con un costo adicional, como C&#233;lulas asesinas activadas por linfocitos (LAK) por $2,600 USD, Anticuerpos de c&#233;lulas asesinas espec&#237;ficas por $3,950 - $4,250 USD, Ablaci&#243;n tumoral con etanol por $3,800 - $4,250 USD, Activaci&#243;n de c&#233;lulas mononucleares (MCA) por $4,650 USD, e Inmunoterapia intratumoral por $6,200 - $7,200 USD [8].

- Source: [Alternative Anal Cancer Treatment in Tijuana](https://www.placidway.com/package/7901/Alternative-Anal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC) (Cost of Alternative Anal Cancer Treatment in Tijuana, Mexico)

status `answered` · language `es` · offers free quote · 25554 ms · understood as: _How much does the alternative anal cancer treatment cost at the Immunity Therapy Center in Tijuana?_

## Extra: Arabic

*Expected:* Answers in Arabic from English pages

**User:** ما هي تكلفة برنامج المرضى الداخليين لعلاج سرطان الغدة الكظرية؟

**Bot:**

> تبلغ تكلفة برنامج المرضى الداخليين لعلاج سرطان الغدة الكظرية لمدة 3 أسابيع $30,000 USD [1].

- Source: [Alternative Adrenal Cancer Treatment in Tijuana](https://www.placidway.com/package/7902/Alternative-Adrenal-Cancer-Treatment-Package-in-Tijuana-Mexico-by-ITC) (Cost of Adrenal Cancer Treatment in Tijuana, Mexico)

status `answered` · language `ar` · 5568 ms · understood as: _What is the cost of the inpatient program for adrenal cancer treatment at the Immunity Therapy Center in Tijuana?_

## Extra: follow-up across countries

*Expected:* Resolves 'what about in Turkey?' from history

**User:** How much is ozone therapy in Mexico?

**Bot:**

> At Stem Health Guadalajara in Zapopan, Mexico, the standard price for an ozone therapy package is $1,000 [3]. Across international locations, ozone therapy packages generally range from $500 to $1,500, with final costs varying by clinic and number of sessions [1]. You should request a personalized quote for your specific needs [1].

- Source: [Alternative Medicine Cost Abroad - Compare Prices 2026](https://www.placidway.com/search-medical-pricings/Alternative-Medicine/All/1) (How Much Does a Alternative Medicine Cost Abroad?)

status `answered` · language `en` · offers free quote · 7122 ms · understood as: _How much does ozone therapy cost in Mexico?_

**User:** What about in Turkey?

**Bot:**

> In Turkey, ozone therapy prices vary by clinic: Fizikon Medical Center in Konya lists a standard price of $110, while Wolistic Center - Aesthetic & Wellness Clinic in Istanbul lists a standard price of $1,800 [1]. Final costs vary by clinic and session details, so you should request a personalized quote [2].

- Source: [Alternative Medicine Cost Abroad - Compare Prices 2026](https://www.placidway.com/search-medical-pricings/Alternative-Medicine/All/1) (Which Clinics Abroad Offer the Best Alternative Medicine Packages?)

status `answered` · language `en` · offers free quote · 8799 ms · understood as: _What is the price of ozone therapy in Turkey?_

## Extra: price not in content

*Expected:* Says the price is not listed and suggests a quote

**User:** How much does a dental implant cost in Mexico?

**Bot:**

> The PlacidWay pages provided do not contain information about the cost of dental implants in Mexico. Please request a free quote from PlacidWay for more details.


status `not_in_content` · language `en` · offers free quote · 6100 ms · understood as: _How much does a dental implant cost in Mexico?_

