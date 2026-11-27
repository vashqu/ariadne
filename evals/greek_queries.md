# Hand-written Greek queries (real Greek corpus)

Queries against our real Greek trials index (`data/index/`, open trials), DESIGN §6. Half are written the way a
patient or relative would write (**patient**), half in clinician shorthand (**clinician**). Each targets conditions
that have open trials in Greece, and several test specific difficulties (noted in *Tests*).

**How to review:** keep, edit or delete each query. Make the Greek sound like a real person wrote it. Then change
`reviewed: no` to `reviewed: yes`. The `>` lines (intent and tests, in English) are notes for judging and are ignored
by the eval. Once the queries are final, the next step is relevance judgments: the top results from several runs
are pooled and you mark which trials are relevant.

## gq01 · patient · reviewed: yes

> Intent: HR+/HER2− metastatic breast cancer with bone metastases, woman 68, Central Macedonia.
> Tests: colloquial "ορμονοεξαρτώμενος", biomarker polarity, region from city name.

Η μητέρα μου είναι 68 χρονών και έχει καρκίνο στο στήθος που έχει κάνει μεταστάσεις στα κόκαλα. Είναι ορμονοεξαρτώμενος και HER2 αρνητικός. Μένουμε στη Θεσσαλονίκη.

## gq02 · patient · reviewed: yes

> Intent: type 2 diabetes with obesity, inadequately controlled on metformin, man 45.
> Tests: lay terms "ζάχαρο", "δεν πέφτει" (not a negated finding).

Είμαι 45 χρονών, είμαι παχύσαρκος και έχω διαβήτη τύπου 2 εδώ και χρόνια. Παίρνω μετφορμίνη αλλά το ζάχαρο δεν πέφτει.

## gq03 · patient · reviewed: yes

> Intent: relapsed/refractory multiple myeloma after autologous transplant, ≥3 prior lines, man 72.

Ο πατέρας μου είναι 72 χρονών και έχει πολλαπλό μυέλωμα που ξαναγύρισε μετά τη μεταμόσχευση με δικά του κύτταρα. Έχει κάνει ήδη 3 διαφορετικές θεραπείες.

## gq04 · patient · reviewed: yes

> Intent: moderate–severe ulcerative colitis refractory to biologics, age 34, Attica.
> Tests: "δεν έχω βελτίωση" is a pseudo-negation (failure of treatment), must not remove "βιολογικά".

Έχω ελκώδη κολίτιδα από τα 25 μου, τώρα είμαι 34, και δεν έχω βελτίωση με τα βιολογικά φάρμακα. Μένω στην Αθήνα.

## gq05 · patient · reviewed: yes

> Intent: pediatric sickle cell disease with vaso-occlusive crises, child 9.

Το παιδί μου είναι 9 χρονών και έχει δρεπανοκυτταρική αναιμία. Κάνει συχνά κρίσεις πόνου και έχει μπει πολλές φορές στο νοσοκομείο.

## gq06 · patient · reviewed: yes

> Intent: mild cognitive impairment / early Alzheimer's, woman 76.

Η γιαγιά μου είναι 76 και τον τελευταίο χρόνο ξεχνάει πολλά. Ο νευρολόγος είπε ότι έχει ήπια γνωστική διαταραχή.

## gq07 · patient · reviewed: yes

> Intent: severe/uncontrolled asthma despite inhaled therapy, woman 29, Western Greece.

Είμαι γυναίκα, 29 χρονών, και έχω άσθμα. Παρόλο που κάνω κανονικά τις εισπνοές μου, το άσθμα δεν ελέγχεται. Μένω στην Πάτρα.

## gq08 · patient · reviewed: yes

> Intent: migraine prevention after several failed preventive drugs.
> Tests: "χωρίς αποτέλεσμα" (treatment failure, not a negated condition).

Έχω ημικρανίες με αύρα 3–4 φορές τον μήνα. Έχω δοκιμάσει διάφορα χάπια για να μην παθαίνω τόσο συχνά, χωρίς αποτέλεσμα.

## gq09 · patient · reviewed: yes

> Intent: acute ischemic stroke with arm weakness, man 63.
> Tests: time-sensitive trials; most acute-stroke trials need enrollment within hours.

Ο άντρας μου έπαθε ισχαιμικό εγκεφαλικό πριν από 2 μέρες. Είναι 63 χρονών και έχει αδυναμία στο δεξί χέρι και δυσκολεύεται να μιλήσει.

## gq10 · patient · reviewed: yes

> Intent: heart failure with atrial fibrillation, man 70.

Έχω καρδιακή ανεπάρκεια και κολπική μαρμαρυγή. Είμαι 70 χρονών και κουράζομαι πολύ όταν ανεβαίνω σκάλες.

## gq11 · patient · reviewed: yes

> Intent: fibromyalgia with poor sleep, woman 52.

Είμαι 52 χρονών και έχω ινομυαλγία. Πονάω σε όλο το σώμα και δεν κοιμάμαι καλά τα βράδια.

## gq12 · patient · reviewed: yes

> Intent: type 1 diabetes in an adolescent on an insulin pump, boy 15.

Ο γιος μου είναι 15 χρονών και έχει διαβήτη τύπου 1 από τα 8 του. Φοράει αντλία ινσουλίνης.

## gq13 · patient · reviewed: yes

> Intent: recurrent ovarian cancer after surgery + chemotherapy, BRCA-mutated.
> Tests: "μετάλλαξη BRCA" → brcapos token.

Μου βρήκαν καρκίνο στις ωοθήκες, έκανα χειρουργείο και χημειοθεραπείες, αλλά τώρα ξαναεμφανίστηκε. Έχω μετάλλαξη BRCA.

## gq14 · patient · reviewed: yes

> Intent: psoriatic arthritis, age 41, Crete.

Έχω ψωρίαση και πονάνε οι αρθρώσεις μου. Ο ρευματολόγος είπε ότι έχω ψωριασική αρθρίτιδα. Είμαι 41 χρονών και μένω στο Ηράκλειο.

## gq15 · patient · reviewed: yes

> Intent: metastatic lung cancer with liver metastases in a heavy smoker, no brain metastases.
> Tests: negation "δεν έχω μεταστάσεις στον εγκέφαλο" must be removed from the query.

Κάπνιζα 40 χρόνια και τώρα έχω καρκίνο στον πνεύμονα με μεταστάσεις στο συκώτι. Δεν έχω μεταστάσεις στον εγκέφαλο.

## gq16 · clinician · reviewed: yes

> Intent: EGFR exon 19 deletion NSCLC, stage IV, progression on osimertinib, ECOG 1, no brain metastases.
> Tests: ΜΜΚΠ, PD (progressive disease), negation.

Α 64 ετών, ΜΜΚΠ σταδίου IV, αδενοκαρκίνωμα, EGFR exon 19 del, PD μετά από osimertinib, ECOG 1, χωρίς εγκεφαλικές μεταστάσεις.

## gq17 · clinician · reviewed: yes

> Intent: HR+/HER2− metastatic breast cancer progressing on CDK4/6 inhibitor + aromatase inhibitor.
> Tests: "ER+/PR+/HER2-" biomarker tokens, Greek abbreviation ΑΑ.

Γ 58 ετών, μεταστατικό Ca μαστού ER+/PR+/HER2-, PD σε CDK4/6i + ΑΑ, ECOG 0.

## gq18 · clinician · reviewed: yes

> Intent: relapsed/refractory multiple myeloma, triple-class exposed.
> Tests: ΠΜ, drug-class abbreviations.

Α 67 ετών, ΠΜ υποτροπιάζον/ανθεκτικό, 3 προηγούμενες γραμμές (IMiD, PI, anti-CD38), ECOG 1, κρεατινίνη φ.τ.

## gq19 · clinician · reviewed: yes

> Intent: systemic lupus erythematosus with class IV lupus nephritis.
> Tests: ΣΕΛ.

Γ 49 ετών, ΣΕΛ με νεφρίτιδα λύκου κλάσης IV, σε MMF και κορτικοειδή, SLEDAI 10.

## gq20 · clinician · reviewed: yes

> Intent: type 2 diabetes with obesity (BMI 36), uncontrolled on metformin + SGLT2 inhibitor, hypertension, dyslipidemia.
> Tests: ΣΔ2, ΔΜΣ, ΑΥ, ΔΛ.

Α 55 ετών, ΣΔ2, ΔΜΣ 36, HbA1c 8,4% σε μετφορμίνη + iSGLT2, ΑΥ, ΔΛ.

## gq21 · clinician · reviewed: yes

> Intent: heart failure with reduced ejection fraction, NYHA III, atrial fibrillation, CKD stage 3.
> Tests: ΚΑ, ΚΕ, ΚΜ, ΧΝΝ.

Α 71 ετών, ΚΑ με ΚΕ 30%, NYHA III, ΚΜ σε αντιπηκτική αγωγή, ΧΝΝ σταδίου 3.

## gq22 · clinician · reviewed: yes

> Intent: ileocolonic Crohn's disease after anti-TNF failure.

Γ 38 ετών, ειλεοκολική νόσος Crohn, αποτυχία anti-TNF, CDAI 280.

## gq23 · clinician · reviewed: yes

> Intent: moderate–severe ulcerative colitis, biologic-naive, inadequate response to 5-ASA and azathioprine.
> Tests: ΕΚ; "naive σε βιολογικούς" is not a negation of the condition.

Α 52 ετών, ΕΚ μέτριας–σοβαρής βαρύτητας, Mayo 9, ανεπαρκής ανταπόκριση σε 5-ASA και αζαθειοπρίνη, naive σε βιολογικούς παράγοντες.

## gq24 · clinician · reviewed: yes

> Intent: idiopathic pulmonary fibrosis on nintedanib, FVC 65%.
> Tests: ΙΠΙ.

Α 68 ετών, ΙΠΙ, FVC 65%, σε nintedanib, χωρίς οξεία παρόξυνση το τελευταίο εξάμηνο.

## gq25 · clinician · reviewed: yes

> Intent: relapsing–remitting multiple sclerosis with breakthrough relapses on first-line therapy.
> Tests: ΠΣ, ΥΔ.

Γ 45 ετών, ΥΔ-ΠΣ, EDSS 3,0, 2 ώσεις το τελευταίο έτος υπό θεραπεία πρώτης γραμμής.

## gq26 · clinician · reviewed: yes

> Intent: acute ischemic stroke, large-vessel occlusion (MCA), within 3 hours of onset.
> Tests: ΑΕΕ, ΜΕΑ (μέση εγκεφαλική αρτηρία).

Α 59 ετών, οξύ ισχαιμικό ΑΕΕ, NIHSS 12, έναρξη συμπτωμάτων πριν από 3 ώρες, απόφραξη ΜΕΑ αριστερά.

## gq27 · clinician · reviewed: yes

> Intent: recurrent endometrial cancer, dMMR/MSI-H, after carboplatin–paclitaxel.
> Tests: ΧΜΘ, MSI-H.

Γ 62 ετών, Ca ενδομητρίου σε υποτροπή, dMMR/MSI-H, μετά από ΧΜΘ με καρβοπλατίνη-πακλιταξέλη.

## gq28 · clinician · reviewed: yes

> Intent: asymptomatic severe aortic stenosis with normal ejection fraction.

Α 74 ετών, σοβαρή στένωση αορτικής βαλβίδας, ασυμπτωματικός, ΚΕ φ.τ.

## gq29 · clinician · reviewed: yes

> Intent: generalized myasthenia gravis, AChR antibody positive, on pyridostigmine + steroids.

Γ 33 ετών, γενικευμένη μυασθένεια, anti-AChR (+), MG-ADL 8, σε πυριδοστιγμίνη και κορτικοειδή.

## gq30 · clinician · reviewed: yes

> Intent: untreated CLL, del(17p) negative, unmutated IGHV.
> Tests: ΧΛΛ, biomarker negation that is a fact, not a negated condition.

Α 66 ετών, ΧΛΛ χωρίς προηγούμενη θεραπεία, del(17p) αρνητική, μη μεταλλαγμένο IGHV.

## gq31 · clinician · reviewed: yes

> Intent: pulmonary arterial hypertension group 1, WHO FC III, on double therapy (ERA + PDE5i).
> Tests: ΠΑΥ.

Γ 70 ετών, ΠΑΥ ομάδας 1, WHO FC III, υπό διπλή αγωγή (ERA + PDE5i).
