# Greek medical abbreviation glossary

Used before translation (DESIGN §4). Clinicians write `ΑΥ`, `ΧΜΘ`, `ΜΜΚΠ`; Opus-MT leaves them as letters and Qwen sometimes

expands them wrongly (`ΑΥ` → "AF", `ΠΑΥ` → "PAU").

**How it's used**

- Matched as whole words, Greek capitals only (accents ignored), so ordinary lowercase words are never touched.

- **Qwen mode:** the entries found in a description are added to the prompt as hints ("ΑΥ = αρτηριακή υπέρταση = hypertension").

- **Opus-MT mode:** the abbreviation is replaced by its Greek expansion before translation.

- **Rule column:**

  - empty: always expand

  - `ambiguous`: the same letters have more than one meaning. Qwen gets every reading as a hint and picks from context. Opus-MT leaves the text unchanged.

  - `before number`: this reading applies only when a number follows (vital signs: `ΑΣ 15`, `ΣΦ 90/λεπτό`; lab values: `Ca 9.2`).

**How to review:** fix the expansions, delete rows that are wrong or that nobody uses, add missing ones, then change

`no` → `yes` in the last column. For ambiguous rows, decide whether one reading is common enough to be the default

(then clear `ambiguous` on that row and delete the others) or keep them all. Single letters (`Α 64 ετών` = man) are

handled by the age/sex regex, not here.

## Cardiovascular

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΑΥ | αρτηριακή υπέρταση | hypertension | | yes |
| ΑΠ | αρτηριακή πίεση | blood pressure | | yes |
| ΣΑΠ | συστολική αρτηριακή πίεση | systolic blood pressure | | yes |
| ΔΑΠ | διαστολική αρτηριακή πίεση | diastolic blood pressure | | yes |
| ΣΦ | σφύξεις | heart rate | | yes |
| ΚΣ | καρδιακή συχνότητα | heart rate | | yes |
| ΚΑ | καρδιακή ανεπάρκεια | heart failure | ambiguous | yes |
| ΚΑ | κληρονομικό αναμνηστικό | family history | ambiguous | yes |
| ΚΕ | κλάσμα εξώθησης | ejection fraction | | yes |
| ΚΕΑΚ | κλάσμα εξώθησης αριστερής κοιλίας | left ventricular ejection fraction | | yes |
| ΚΜ | κολπική μαρμαρυγή | atrial fibrillation | | yes |
| ΚΠ | κολπικός πτερυγισμός | atrial flutter | ambiguous | yes |
| ΚΠ | καρκίνος του πνεύμονα | lung cancer | ambiguous | yes |
| ΣΝ | στεφανιαία νόσος | coronary artery disease | | yes |
| ΟΕΜ | οξύ έμφραγμα του μυοκαρδίου | acute myocardial infarction | | yes |
| ΟΣΣ | οξύ στεφανιαίο σύνδρομο | acute coronary syndrome | | yes |
| ΑΣΚΝ | αθηροσκληρωτική καρδιαγγειακή νόσος | atherosclerotic cardiovascular disease | | yes |
| ΠΑΥ | πνευμονική αρτηριακή υπέρταση | pulmonary arterial hypertension | | yes |
| ΠΥ | πνευμονική υπέρταση | pulmonary hypertension | ambiguous | yes |
| ΠΥ | πυλαία υπέρταση | portal hypertension | ambiguous | yes |
| ΠΕ | πνευμονική εμβολή | pulmonary embolism | | yes |
| ΕΦΘ | εν τω βάθει φλεβική θρόμβωση | deep vein thrombosis | | yes |
| ΕΒΦΘ | εν τω βάθει φλεβική θρόμβωση | deep vein thrombosis | | yes |
| ΦΘΕ | φλεβική θρομβοεμβολή | venous thromboembolism | | yes |
| ΠΑΝ | περιφερική αρτηριακή νόσος | peripheral artery disease | | yes |
| ΑΦΔ | αρτηριοφλεβώδης δυσπλασία | arteriovenous malformation | | yes |
| ΗΚΓ | ηλεκτροκαρδιογράφημα | electrocardiogram | | yes |
| ΔΛ | δυσλιπιδαιμία | dyslipidemia | | yes |
| ΔΛΠ | δυσλιπιδαιμία | dyslipidemia | | yes |
| ΥΛ | υπερλιπιδαιμία | hyperlipidemia | | yes |
| ΥΧ | υπερχοληστερολαιμία | hypercholesterolemia | | yes |
| ΔΕΚ | δεξιά έσω καρωτίδα | right internal carotid artery | | yes |
| ΑΕΚ | αριστερή έσω καρωτίδα | left internal carotid artery | | yes |
| ΚΑΡΠΑ | καρδιοαναπνευστική αναζωογόνηση | cardiopulmonary resuscitation | | yes |

## Endocrine and metabolic

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΣΔ | σακχαρώδης διαβήτης | diabetes mellitus | | yes |
| ΣΔ1 | σακχαρώδης διαβήτης τύπου 1 | type 1 diabetes | | yes |
| ΣΔ2 | σακχαρώδης διαβήτης τύπου 2 | type 2 diabetes | | yes |
| ΣΔτ1 | σακχαρώδης διαβήτης τύπου 1 | type 1 diabetes | | yes |
| ΣΔτ2 | σακχαρώδης διαβήτης τύπου 2 | type 2 diabetes | | yes |
| ΣΔΤ1 | σακχαρώδης διαβήτης τύπου 1 | type 1 diabetes | | yes |
| ΣΔΤ2 | σακχαρώδης διαβήτης τύπου 2 | type 2 diabetes | | yes |
| ΔΚΟ | διαβητική κετοξέωση | diabetic ketoacidosis | | yes |
| ΔΜΣ | δείκτης μάζας σώματος | body mass index | | yes |
| ΜΑΛΝΗ | μη αλκοολική λιπώδης νόσος του ήπατος | non-alcoholic fatty liver disease | | yes |
| ΜΑΣΗ | μη αλκοολική στεατοηπατίτιδα | non-alcoholic steatohepatitis | | yes |

## Kidney and urology

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΧΝΝ | χρόνια νεφρική νόσος | chronic kidney disease | | yes |
| ΧΝΑ | χρόνια νεφρική ανεπάρκεια | chronic renal failure | | yes |
| ΟΝΒ | οξεία νεφρική βλάβη | acute kidney injury | | yes |
| ΟΝΑ | οξεία νεφρική ανεπάρκεια | acute renal failure | | yes |
| ΤΝ | τεχνητός νεφρός | hemodialysis | | yes |
| ΜΤΝ | μονάδα τεχνητού νεφρού | hemodialysis unit | | yes |
| ΡΣΔ | ρυθμός σπειραματικής διήθησης | glomerular filtration rate | | yes |
| ΚΥΠ | καλοήθης υπερπλασία του προστάτη | benign prostatic hyperplasia | | yes |
| ΛΟΥ | λοίμωξη του ουροποιητικού | urinary tract infection | | yes |

## Respiratory

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΧΑΠ | χρόνια αποφρακτική πνευμονοπάθεια | chronic obstructive pulmonary disease | | yes |
| ΙΠΙ | ιδιοπαθής πνευμονική ίνωση | idiopathic pulmonary fibrosis | | yes |
| ΔΠΝ | διάμεση πνευμονοπάθεια | interstitial lung disease | | yes |
| ΚΙ | κυστική ίνωση | cystic fibrosis | | yes |
| ΟΑΑ | οξεία αναπνευστική ανεπάρκεια | acute respiratory failure | | yes |
| ΣΑΑΥ | σύνδρομο αποφρακτικής άπνοιας ύπνου | obstructive sleep apnea | | yes |
| ΣΑΥ | σύνδρομο άπνοιας ύπνου | sleep apnea | | yes |
| ΣΟΑΔ | σύνδρομο οξείας αναπνευστικής δυσχέρειας | acute respiratory distress syndrome | | yes |
| ΑΣ | αναπνευστική συχνότητα | respiratory rate | before number | yes |
| ΜΚΠ | μικροκυτταρικός καρκίνος του πνεύμονα | small cell lung cancer | | yes |
| ΜΜΚΠ | μη μικροκυτταρικός καρκίνος του πνεύμονα | non-small cell lung cancer | | yes |

## Gastrointestinal and liver

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΕΚ | ελκώδης κολίτιδα | ulcerative colitis | | yes |
| ΙΦΝΕ | ιδιοπαθής φλεγμονώδης νόσος του εντέρου | inflammatory bowel disease | | yes |
| ΓΟΠΝ | γαστροοισοφαγική παλινδρομική νόσος | gastroesophageal reflux disease | | yes |
| ΓΟΠ | γαστροοισοφαγική παλινδρόμηση | gastroesophageal reflux | | yes |
| ΣΕΕ | σύνδρομο ευερέθιστου εντέρου | irritable bowel syndrome | | yes |
| ΑΑΠ | αιμορραγία ανωτέρου πεπτικού | upper gastrointestinal bleeding | | yes |
| ΑΚΠ | αιμορραγία κατωτέρου πεπτικού | lower gastrointestinal bleeding | | yes |
| ΗΚΚ | ηπατοκυτταρικός καρκίνος | hepatocellular carcinoma | | yes |
| ΚΠΕ | καρκίνος του παχέος εντέρου | colorectal cancer | | yes |

## Oncology and hematology

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| Ca | καρκίνος | cancer | | yes |
| Ca | ασβέστιο | calcium | before number | yes |
| ΧΜΘ | χημειοθεραπεία | chemotherapy | | yes |
| ΑΚΘ | ακτινοθεραπεία | radiotherapy | | yes |
| ΑΘ | ανοσοθεραπεία | immunotherapy | ambiguous | yes |
| ΑΘ | αιφνίδιος θάνατος | sudden death | ambiguous | yes |
| ΟΘ | ορμονοθεραπεία | hormone therapy | | yes |
| ΑΑ | αναστολείς αρωματάσης | aromatase inhibitor | ambiguous | yes |
| ΑΑ | ατομικό αναμνηστικό | past medical history | ambiguous | yes |
| ΑΑ | αναπνευστική ανεπάρκεια | respiratory failure | ambiguous | yes |
| ΜΤΣ | μεταστάσεις | metastases | | yes |
| ΚΝΣ | κεντρικό νευρικό σύστημα | central nervous system | | yes |
| ΠΜ | πολλαπλούν μυέλωμα | multiple myeloma | | yes |
| ΧΛΛ | χρόνια λεμφοκυτταρική λευχαιμία | chronic lymphocytic leukemia | | yes |
| ΧΜΛ | χρόνια μυελογενής λευχαιμία | chronic myeloid leukemia | | yes |
| ΟΜΛ | οξεία μυελογενής λευχαιμία | acute myeloid leukemia | | yes |
| ΟΛΛ | οξεία λεμφοβλαστική λευχαιμία | acute lymphoblastic leukemia | | yes |
| ΜΔΣ | μυελοδυσπλαστικό σύνδρομο | myelodysplastic syndrome | | yes |
| ΜΥΝ | μυελοϋπερπλαστικά νεοπλάσματα | myeloproliferative neoplasms | | yes |
| ΜΜΟ | μεταμόσχευση μυελού των οστών | bone marrow transplant | | yes |
| ΜΑΑΚ | μεταμόσχευση αρχέγονων αιμοποιητικών κυττάρων | hematopoietic stem cell transplant | | yes |
| ΙΘΠ | ιδιοπαθής θρομβοπενική πορφύρα | immune thrombocytopenia | | yes |
| ΑΙΑ | αυτοάνοση αιμολυτική αναιμία | autoimmune hemolytic anemia | | yes |
| ΜΑ | μεσογειακή αναιμία | thalassemia | | yes |
| ΔΑ | δρεπανοκυτταρική αναιμία | sickle cell disease | | yes |

## Neurology

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΑΕΕ | αγγειακό εγκεφαλικό επεισόδιο | stroke | | yes |
| ΠΙΕ | παροδικό ισχαιμικό επεισόδιο | transient ischemic attack | | yes |
| ΜΕΑ | μέση εγκεφαλική αρτηρία | middle cerebral artery | | yes |
| ΠΕΑ | πρόσθια εγκεφαλική αρτηρία | anterior cerebral artery | | yes |
| ΟΕΑ | οπίσθια εγκεφαλική αρτηρία | posterior cerebral artery | | yes |
| ΥΑΑ | υπαραχνοειδής αιμορραγία | subarachnoid hemorrhage | | yes |
| ΕΕΑ | ενδοεγκεφαλική αιμορραγία | intracerebral hemorrhage | | yes |
| ΚΕΚ | κρανιοεγκεφαλική κάκωση | traumatic brain injury | | yes |
| ΠΣ | πολλαπλή σκλήρυνση | multiple sclerosis | | yes |
| ΣΚΠ | σκλήρυνση κατά πλάκας | multiple sclerosis | | yes |
| ΥΔ-ΠΣ | υποτροπιάζουσα-διαλείπουσα πολλαπλή σκλήρυνση | relapsing-remitting multiple sclerosis | | yes |
| ΔΠ-ΠΣ | δευτεροπαθώς προϊούσα πολλαπλή σκλήρυνση | secondary progressive multiple sclerosis | | yes |
| ΠΠ-ΠΣ | πρωτοπαθώς προϊούσα πολλαπλή σκλήρυνση | primary progressive multiple sclerosis | | yes |
| ΥΔ | υποτροπιάζουσα-διαλείπουσα | relapsing-remitting | ambiguous | yes |
| ΥΔ | υποδορίως | subcutaneous | ambiguous | yes |
| ΠΜΣ | πλάγια μυατροφική σκλήρυνση | amyotrophic lateral sclerosis | | yes |
| ΝΠ | νόσος Parkinson | Parkinson's disease | | yes |
| ΗΓΔ | ήπια γνωστική διαταραχή | mild cognitive impairment | | yes |
| ΕΝΥ | εγκεφαλονωτιαίο υγρό | cerebrospinal fluid | | yes |
| ΗΕΓ | ηλεκτροεγκεφαλογράφημα | electroencephalogram | | yes |
| ΗΜΓ | ηλεκτρομυογράφημα | electromyography | | yes |

## Psychiatry

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΜΚΔ | μείζων καταθλιπτική διαταραχή | major depressive disorder | | yes |
| ΓΑΔ | γενικευμένη αγχώδης διαταραχή | generalized anxiety disorder | | yes |
| ΔΜΤΣ | διαταραχή μετατραυματικού στρες | post-traumatic stress disorder | | yes |
| ΙΨΔ | ιδεοψυχαναγκαστική διαταραχή | obsessive-compulsive disorder | | yes |
| ΔΕΠΥ | διαταραχή ελλειμματικής προσοχής-υπερκινητικότητας | attention deficit hyperactivity disorder | | yes |
| ΔΑΦ | διαταραχή αυτιστικού φάσματος | autism spectrum disorder | | yes |
| ΔΔ | διπολική διαταραχή | bipolar disorder | ambiguous | yes |
| ΔΔ | διαφορική διάγνωση | differential diagnosis | ambiguous | yes |

## Rheumatology, immunology, skin

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΣΕΛ | συστηματικός ερυθηματώδης λύκος | systemic lupus erythematosus | | yes |
| ΡΑ | ρευματοειδής αρθρίτιδα | rheumatoid arthritis | | yes |
| ΨΑ | ψωριασική αρθρίτιδα | psoriatic arthritis | | yes |
| ΑΣ | αγκυλοποιητική σπονδυλίτιδα | ankylosing spondylitis | ambiguous | yes |
| ΑΣ | αορτική στένωση | aortic stenosis | ambiguous | yes |
| ΟΑ | οστεοαρθρίτιδα | osteoarthritis | | yes |
| ΣΣ | συστηματική σκλήρυνση | systemic sclerosis | ambiguous | yes |
| ΣΣ | σπονδυλική στήλη | spine | ambiguous | yes |
| ΑΜΣΣ | αυχενική μοίρα σπονδυλικής στήλης | cervical spine | | yes |
| ΘΜΣΣ | θωρακική μοίρα σπονδυλικής στήλης | thoracic spine | | yes |
| ΟΜΣΣ | οσφυϊκή μοίρα σπονδυλικής στήλης | lumbar spine | | yes |
| ΑΔ | ατοπική δερματίτιδα | atopic dermatitis | | yes |
| ΜΣΑΦ | μη στεροειδή αντιφλεγμονώδη φάρμακα | non-steroidal anti-inflammatory drugs | | yes |

## Women's health

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΣΠΩ | σύνδρομο πολυκυστικών ωοθηκών | polycystic ovary syndrome | | yes |
| ΣΜΝ | σεξουαλικώς μεταδιδόμενα νοσήματα | sexually transmitted infections | | yes |
| ΚΤ | καισαρική τομή | caesarean section | | yes |
| ΦΤ | φυσιολογικός τοκετός | vaginal delivery | | yes |

## Eye

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΗΕΩ | ηλικιακή εκφύλιση της ωχράς κηλίδας | age-related macular degeneration | | yes |
| ΔΟΩ | διαβητικό οίδημα της ωχράς κηλίδας | diabetic macular edema | | yes |

## Tests, imaging, care settings

| Abbr | Greek | English | Rule | Reviewed |
|---|---|---|---|---|
| ΓΕΑ | γενική εξέταση αίματος | complete blood count | | yes |
| ΓΕΟ | γενική εξέταση ούρων | urinalysis | | yes |
| ΤΚΕ | ταχύτητα καθίζησης ερυθρών | erythrocyte sedimentation rate | | yes |
| ΑΤ | αξονική τομογραφία | CT scan | | yes |
| ΜΤ | μαγνητική τομογραφία | MRI | | yes |
| ΥΗΓ | υπερηχογράφημα | ultrasound | | yes |
| φ.τ. | φυσιολογικές τιμές | normal | | yes |
| φ.ο. | φυσιολογικά όρια | normal limits | | yes |
| ΤΕΠ | τμήμα επειγόντων περιστατικών | emergency department | | yes |
| ΜΕΘ | μονάδα εντατικής θεραπείας | intensive care unit | | yes |
| ΜΑΦ | μονάδα αυξημένης φροντίδας | high-dependency unit | | yes |
| ΕΦ | ενδοφλεβίως | intravenous | | yes |

## Everyday terms (written out, no abbreviation)

Common conditions and treatments as patients write them. Matched in any grammatical form ("καρκίνου του μαστού"),

like the written-out terms above. **Match**: empty = automatic (long words lose their last 3 letters, any ending);

`exact` = only as written (accents and case ignored); or explicit stems, `*` = any ending, where the automatic stem

would match unrelated words (λέμφωμα → λεμφ* would match λεμφαδένες, so `λεμφωμ*`). Review as above: fix, delete,

add, then `no` → `yes`.

| Greek | English | Match | Reviewed |
|---|---|---|---|
| καρκίνος του μαστού | breast cancer | καρκιν* μαστου | yes |
| καρκίνος του πνεύμονα | lung cancer | καρκιν* πνευμονα* | yes |
| καρκίνος του προστάτη | prostate cancer | καρκιν* προστατη* | yes |
| καρκίνος του παχέος εντέρου | colon cancer | καρκιν* παχε* εντερ* | yes |
| καρκίνος του ορθού | rectal cancer | καρκιν* ορθου | yes |
| καρκίνος του στομάχου | gastric cancer | καρκιν* στομαχ* | yes |
| καρκίνος του παγκρέατος | pancreatic cancer | καρκιν* παγκρεατ* | yes |
| καρκίνος των ωοθηκών | ovarian cancer | καρκιν* ωοθηκ* | yes |
| καρκίνος του τραχήλου της μήτρας | cervical cancer | καρκιν* τραχηλ* μητρ* | yes |
| καρκίνος του ενδομητρίου | endometrial cancer | καρκιν* ενδομητρι* | yes |
| καρκίνος του ήπατος | liver cancer | καρκιν* ηπατ* | yes |
| καρκίνος του νεφρού | kidney cancer | καρκιν* νεφρου | yes |
| καρκίνος της ουροδόχου κύστης | bladder cancer | καρκιν* ουροδοχ* κυστ* | yes |
| καρκίνος του θυρεοειδούς | thyroid cancer | καρκιν* θυρεοειδ* | yes |
| καρκίνος του δέρματος | skin cancer | καρκιν* δερματ* | yes |
| όγκος του εγκεφάλου | brain tumor | ογκ* εγκεφαλ* | yes |
| μελάνωμα | melanoma | μελανωμ* | yes |
| λέμφωμα | lymphoma | λεμφωμ* | yes |
| λευχαιμία | leukemia | λευχαιμι* | yes |
| μεταστάσεις στα οστά | bone metastases | μεταστασ* οστα | yes |
| οστικές μεταστάσεις | bone metastases | οστικ* μεταστασ* | yes |
| εγκεφαλικές μεταστάσεις | brain metastases | εγκεφαλικ* μεταστασ* | yes |
| ηπατικές μεταστάσεις | liver metastases | ηπατικ* μεταστασ* | yes |
| χημειοθεραπεία | chemotherapy | χημειοθεραπει* | yes |
| ακτινοθεραπεία | radiotherapy | ακτινοθεραπει* | yes |
| ανοσοθεραπεία | immunotherapy | ανοσοθεραπει* | yes |
| ορμονοθεραπεία | hormone therapy | ορμονοθεραπει* | yes |
| μαστεκτομή | mastectomy | μαστεκτομ* | yes |
| έμφραγμα | infarction | εμφραγμ* | yes |
| εγκεφαλικό επεισόδιο | stroke | εγκεφαλικ* επεισοδι* | yes |
| αρρυθμία | arrhythmia | αρρυθμι* | yes |
| υπέρταση | hypertension | υπερτασ* | yes |
| υψηλή χοληστερίνη | high cholesterol | υψηλ* χοληστεριν* | yes |
| διαβήτης | diabetes | διαβητ* | yes |
| διαβήτης τύπου 1 | type 1 diabetes | διαβητ* τυπ* 1 | yes |
| διαβήτης τύπου 2 | type 2 diabetes | διαβητ* τυπ* 2 | yes |
| παχυσαρκία | obesity | παχυσαρκι* | yes |
| υποθυρεοειδισμός | hypothyroidism | υποθυρεοειδισμ* | yes |
| υπερθυρεοειδισμός | hyperthyroidism | υπερθυρεοειδισμ* | yes |
| οστεοπόρωση | osteoporosis | οστεοπορωσ* | yes |
| άσθμα | asthma | exact | yes |
| πνευμονία | pneumonia | πνευμονια* | yes |
| νόσος του Crohn | Crohn's disease | νοσ* crohn | yes |
| ελκώδης κολίτιδα | ulcerative colitis | ελκωδ* κολιτιδ* | yes |
| κίρρωση | cirrhosis | κιρρωσ* | yes |
| ηπατίτιδα | hepatitis | ηπατιτιδ* | yes |
| λιπώδες ήπαρ | fatty liver disease | λιπωδ* ηπαρ | yes |
| νεφρική ανεπάρκεια | kidney failure | νεφρικ* ανεπαρκ* | yes |
| χρόνια νεφρική νόσος | chronic kidney disease | χρονι* νεφρικ* νοσ* | yes |
| αιμοκάθαρση | hemodialysis | αιμοκαθαρσ* | yes |
| σκλήρυνση κατά πλάκας | multiple sclerosis | σκληρυνσ* κατα πλακ* | yes |
| νόσος Πάρκινσον | Parkinson's disease | νοσ* παρκινσον | yes |
| νόσος Αλτσχάιμερ | Alzheimer's disease | νοσ* αλτσχαιμερ | yes |
| άνοια | dementia | ανοια* | yes |
| επιληψία | epilepsy | επιληψι* | yes |
| ημικρανία | migraine | ημικρανι* | yes |
| κατάθλιψη | depression | καταθλιψ* | yes |
| σχιζοφρένεια | schizophrenia | σχιζοφρενει* | yes |
| διπολική διαταραχή | bipolar disorder | διπολικ* διαταραχ* | yes |
| αυτισμός | autism | αυτισμ* | yes |
| ρευματοειδής αρθρίτιδα | rheumatoid arthritis | ρευματοειδ* αρθριτιδ* | yes |
| ψωρίαση | psoriasis | ψωριαση* | yes |
| ψωριασική αρθρίτιδα | psoriatic arthritis | ψωριασικ* αρθριτιδ* | yes |
| ατοπική δερματίτιδα | atopic dermatitis | ατοπικ* δερματιτιδ* | yes |
| συστηματικός ερυθηματώδης λύκος | systemic lupus erythematosus | συστηματικ* ερυθηματωδ* λυκ* | yes |
| αναιμία | anemia | αναιμι* | yes |
| μεσογειακή αναιμία | thalassemia | μεσογειακ* αναιμι* | yes |
| δρεπανοκυτταρική αναιμία | sickle cell disease | δρεπανοκυτταρικ* αναιμι* | yes |
| αιμοφιλία | hemophilia | αιμοφιλι* | yes |
| κυστική ίνωση | cystic fibrosis | κυστικ* ινωσ* | yes |
| ενδομητρίωση | endometriosis | ενδομητριωσ* | yes |
| εμμηνόπαυση | menopause | εμμηνοπαυσ* | yes |
| καρκίνος στο στήθος | breast cancer | καρκιν* στηθ* | yes |
| καρκίνος στο συκώτι | liver cancer | καρκιν* συκωτι* | yes |
| καρκίνος στο πάγκρεας | pancreatic cancer | καρκιν* παγκρεας | yes |
| ορθοκολικός καρκίνος | colorectal cancer | ορθοκολικ* καρκιν* | yes |
| μεταστάσεις στα κόκαλα | bone metastases | μεταστασ* κοκαλ* | yes |
| μεταστάσεις στον εγκέφαλο | brain metastases | μεταστασ* εγκεφαλ* | yes |
| μεταστάσεις στο συκώτι | liver metastases | μεταστασ* συκωτι* | yes |
| μεταστάσεις στους πνεύμονες | lung metastases | μεταστασ* πνευμον* | yes |
| πνευμονικές μεταστάσεις | lung metastases | πνευμονικ* μεταστασ* | yes |
| έμφραγμα του μυοκαρδίου | myocardial infarction | εμφραγμ* μυοκαρδι* | yes |
| ισχαιμικό εγκεφαλικό | ischemic stroke | ισχαιμικ* εγκεφαλικ* | yes |
| αιμορραγικό εγκεφαλικό | hemorrhagic stroke | αιμορραγικ* εγκεφαλικ* | yes |
| καρδιακή ανεπάρκεια | heart failure | καρδιακ* ανεπαρκ* | yes |
| κολπική μαρμαρυγή | atrial fibrillation | κολπικ* μαρμαρυγ* | yes |
| στεφανιαία νόσος | coronary artery disease | στεφανιαι* νοσ* | yes |
| στένωση αορτικής βαλβίδας | aortic valve stenosis | στενωσ* αορτικ* βαλβιδ* | yes |
| πνευμονική ίνωση | pulmonary fibrosis | πνευμονικ* ινωσ* | yes |
| ιδιοπαθής πνευμονική ίνωση | idiopathic pulmonary fibrosis | ιδιοπαθ* πνευμονικ* ινωσ* | yes |
| χρόνια αποφρακτική πνευμονοπάθεια | chronic obstructive pulmonary disease | χρονι* αποφρακτικ* πνευμονοπαθει* | yes |
| πνευμονική αρτηριακή υπέρταση | pulmonary arterial hypertension | πνευμονικ* αρτηριακ* υπερτασ* | yes |
| άσθματος | asthma | exact | yes |
| πνευμονίες | pneumonia | πνευμονιε* | yes |
| νόσος του Κρον | Crohn's disease | νοσ* κρον | yes |
| λιπώδης διήθηση του ήπατος | fatty liver disease | λιπωδ* διηθησ* ηπατ* | yes |
| λίπος στο συκώτι | fatty liver disease | λιπος συκωτι* | yes |
| πολλαπλό μυέλωμα | multiple myeloma | πολλαπλ* μυελωμ* | yes |
| χρόνια λεμφοκυτταρική λευχαιμία | chronic lymphocytic leukemia | χρονι* λεμφοκυτταρικ* λευχαιμι* | yes |
| ήπια γνωστική διαταραχή | mild cognitive impairment | ηπι* γνωστικ* διαταραχ* | yes |
| Αλτσχάιμερ | Alzheimer's disease | exact | yes |
| Πάρκινσον | Parkinson's disease | exact | yes |
| πολλαπλή σκλήρυνση | multiple sclerosis | πολλαπλ* σκληρυνσ* | yes |
| ινομυαλγία | fibromyalgia | ινομυαλγι* | yes |
| μυασθένεια gravis | myasthenia gravis | μυασθενει* gravis | yes |
| γενικευμένη μυασθένεια | generalized myasthenia gravis | γενικευμεν* μυασθενει* | yes |
| έπαθα εγκεφαλικό | stroke | επαθ* εγκεφαλικο | yes |
