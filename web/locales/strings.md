# UI strings

One row per string: `| key | English | Greek | Reviewed |`. The Greek column was drafted by Claude; a native speaker

reviews each row and sets **Reviewed** to `yes`. Until then the Greek UI shows the English text for that row.

Placeholders in braces (`{n}`, `{term}`, …) must stay in both languages. Don't use the `|` character in a string.

After editing: `uv run python -m api.locales` (writes `en.json` and `el.json`).

## 1. Notices: regulatory, AI and privacy (review these first)

The tool retrieves information from public registries; it never decides eligibility (DESIGN §7). Wording stays

neutral: no "you qualify", "you may not qualify", "suitable for you".

| Key | English | Greek | Reviewed |
|---|---|---|---|
| notice.not_advice_title | Not medical advice. | Δεν αποτελεί ιατρική συμβουλή. | yes |
| notice.not_advice | This tool searches two public trial registries, {ctgov} and the EU Clinical Trials Information System ({ctis}). It does not decide whether anyone can take part in a trial. Always check the official registry and talk to a doctor. | Το εργαλείο πραγματοποιεί αναζητήσεις σε δύο δημόσια μητρώα κλινικών μελετών, το {ctgov} και το Σύστημα Πληροφοριών για τις Κλινικές Δοκιμές της ΕΕ ({ctis}). Δεν αποφασίζει αν κάποιος μπορεί να συμμετάσχει σε μια μελέτη. Να συμβουλεύεστε πάντα το επίσημο μητρώο και να συζητάτε τα ευρήματα με γιατρό. | yes |
| privacy.local | Your description stays on this computer: it is processed here and not sent anywhere. | Η περιγραφή σας παραμένει σε αυτόν τον υπολογιστή: η επεξεργασία της γίνεται τοπικά και δεν αποστέλλεται σε κανέναν άλλο προορισμό. | yes |
| footer.ai | Search, analysis of the description, translation and simplified summaries use AI and can contain errors. Check every result against the official registry, together with a doctor. | Η αναζήτηση, η ανάλυση της περιγραφής, η μετάφραση και η δημιουργία απλοποιημένων περιλήψεων γίνονται με τη βοήθεια τεχνητής νοημοσύνης και ενδέχεται να περιέχουν λάθη. Διασταυρώστε κάθε αποτέλεσμα με το επίσημο μητρώο, σε συνεργασία με γιατρό. | yes |
| results.not_verdict | Results are trials whose registry text matches your search. They are not a judgement on whether the person can take part. | Στα αποτελέσματα εμφανίζονται μελέτες των οποίων το κείμενο στο μητρώο αντιστοιχεί στην αναζήτησή σας. Τα αποτελέσματα δεν αποτελούν αξιολόγηση της δυνατότητας συμμετοχής του ατόμου σε αυτές. | yes |
| detail.verify | Found with AI-assisted search. Check the details in the official registry and with a doctor. | Η μελέτη εντοπίστηκε με τη βοήθεια τεχνητής νοημοσύνης. Διασταυρώστε τα στοιχεία με το επίσημο μητρώο και συζητήστε τα με γιατρό. | yes |
| detail.requirements | Key trial requirements (from the registry) | Βασικά κριτήρια συμμετοχής (από το μητρώο) | yes |
| detail.requirements_hint | The first criteria as the registry lists them, word for word. Only the study team decides who can take part. | Παρατίθενται αυτούσια τα πρώτα κριτήρια, όπως αναγράφονται στο μητρώο. Μόνο η ερευνητική ομάδα αποφασίζει ποιος μπορεί να συμμετάσχει. | yes |
| notice.exclusion_mention | Mentioned in the exclusion criteria: "{term}". Check the trial text. | Αναφέρεται στα κριτήρια αποκλεισμού: «{term}». Ελέγξτε το κείμενο της μελέτης. | yes |
| notice.inclusion_negated | “{term}”, which the patient does not have, is mentioned in the inclusion criteria. Check the trial text. | Ο όρος «{term}», που ο ασθενής δεν έχει, αναφέρεται στα κριτήρια ένταξης. Ελέγξτε το κείμενο της μελέτης. | yes |
| detail.simplify_label | Simplified by AI (Qwen, on this computer). It may contain errors or leave things out; the registry text below is the reference. | Απλοποιημένο κείμενο με τη βοήθεια τεχνητής νοημοσύνης (Qwen, σε αυτόν τον υπολογιστή). Ενδέχεται να περιέχει λάθη ή παραλείψεις· ως σημείο αναφοράς χρησιμοποιήστε το κείμενο του μητρώου που ακολουθεί. | yes |
| review.hint | These fields were filled in from your description, partly by AI, and can be wrong. Correct them before searching: only what is shown here is searched. | Τα πεδία συμπληρώθηκαν με βάση την περιγραφή σας, εν μέρει με τη βοήθεια τεχνητής νοημοσύνης, και ενδέχεται να περιέχουν λάθη. Διορθώστε τα πριν από την αναζήτηση: θα χρησιμοποιηθούν μόνο τα στοιχεία που εμφανίζονται εδώ. | yes |
| review.translation_hint | Machine translation into English, used for the search (most trial texts are in English). Check that it says what you meant. | Αυτόματη μετάφραση στα αγγλικά για την αναζήτηση (τα περισσότερα κείμενα μελετών είναι στα αγγλικά). Ελέγξτε αν αποδίδει σωστά αυτό που εννοείτε. | yes |
| llm.no_text_sent | Downloading or removing the model never sends your description anywhere. The model runs on this computer. | Κατά τη λήψη ή την αφαίρεση του μοντέλου, η περιγραφή σας δεν αποστέλλεται πουθενά. Το μοντέλο εκτελείται σε αυτόν τον υπολογιστή. | yes |
| detail.share | Link to this trial: {link}. It does not contain your description. | Σύνδεσμος προς τη μελέτη: {link}. Δεν περιέχει την περιγραφή σας. | yes |
| privacy.browser | Your description stays on this device: it is processed in your browser and is not sent anywhere. | Η περιγραφή σας παραμένει σε αυτή τη συσκευή: η επεξεργασία της γίνεται στο πρόγραμμα περιήγησής σας και δεν αποστέλλεται πουθενά. | yes |
| footer.browser | Search and the analysis of the description are automatic and can contain errors. Check every result against the official registry, together with a doctor. | Η αναζήτηση και η ανάλυση της περιγραφής γίνονται αυτόματα και ενδέχεται να περιέχουν λάθη. Διασταυρώστε κάθε αποτέλεσμα με το επίσημο μητρώο, σε συνεργασία με έναν γιατρό. | yes |
| review.hint_browser | These fields were filled in automatically from your description and can be wrong. Correct them before searching: only what is shown here is searched. | Τα πεδία συμπληρώθηκαν αυτόματα με βάση την περιγραφή σας και ενδέχεται να περιέχουν λάθη. Διορθώστε τα πριν από την αναζήτηση: θα χρησιμοποιηθούν μόνο τα στοιχεία που εμφανίζονται εδώ. | yes |
| detail.verify_browser | Found by automatic search. Check the details in the official registry and with a doctor. | Η μελέτη εντοπίστηκε με αυτόματη αναζήτηση. Διασταυρώστε τα στοιχεία με το επίσημο μητρώο και συζητήστε τα με έναν γιατρό. | yes |

## 2. Everything else

| Key | English | Greek | Reviewed |
|---|---|---|---|
| app.title | Clinical trials in Greece | Κλινικές μελέτες στην Ελλάδα | yes |
| app.tagline | Search recruiting trials with sites in Greece, in Greek or English | Αναζητήστε στα ελληνικά ή στα αγγλικά κλινικές μελέτες που δέχονται συμμετέχοντες και διεξάγονται σε κέντρα στην Ελλάδα. | yes |
| mode.label | View | Προβολή | yes |
| mode.patient | Patient | Ασθενής | yes |
| mode.clinician | Clinician | Γιατρός | yes |
| describe.title | Describe the patient | Περιγράψτε τον ασθενή | yes |
| describe.hint | In your own words or in clinical shorthand: age, sex, diagnosis, important results, treatments so far, where they live. | Με δικά σας λόγια ή με ιατρικές συντομογραφίες: ηλικία, φύλο, διάγνωση, σημαντικά ευρήματα εξετάσεων, θεραπείες μέχρι σήμερα και τόπος κατοικίας. | yes |
| describe.placeholder | e.g. My mother is 68 and has breast cancer that has spread to the bones. HER2 negative. We live in Thessaloniki. | π.χ. Η μητέρα μου είναι 68 χρονών και έχει καρκίνο στο στήθος με μεταστάσεις στα κόκαλα. Ο καρκίνος είναι HER2 αρνητικός. Μένουμε στη Θεσσαλονίκη. | yes |
| describe.analyse | Analyse description | Ανάλυση περιγραφής | yes |
| describe.analysing_llm | Analysing with AI (about 15 seconds) … | Ανάλυση με τεχνητή νοημοσύνη (περίπου 15 δευτερόλεπτα) … | yes |
| describe.analysing | Analysing … | Ανάλυση … | yes |
| describe.analysing_download | Analysing … The first time, the translation model ({gb} GB) is downloaded; this can take a few minutes. | Ανάλυση … Κατά την πρώτη χρήση γίνεται λήψη του μοντέλου μετάφρασης ({gb} GB), η οποία μπορεί να διαρκέσει μερικά λεπτά. | yes |
| describe.empty | Write a description first. | Γράψτε πρώτα μια περιγραφή. | yes |
| review.title | Check what will be searched | Ελέγξτε τα στοιχεία της αναζήτησης | yes |
| review.translation | Translation | Μετάφραση | yes |
| review.text | Text used for the search | Κείμενο που θα χρησιμοποιηθεί στην αναζήτηση | yes |
| review.glossary | Abbreviations recognised ({n}) | Συντομογραφίες που αναγνωρίστηκαν ({n}) | yes |
| review.age | Age | Ηλικία | yes |
| review.sex | Sex | Φύλο | yes |
| review.region | Region | Περιφέρεια | yes |
| review.region_all | All of Greece | Όλη η Ελλάδα | yes |
| review.conditions | Conditions | Παθήσεις | yes |
| review.negated | Does not have | Δεν έχει | yes |
| review.negated_hint | Conditions or findings the patient does not have, for example “no brain metastases” or “non-smoker”. They are not searched for. If a trial’s inclusion criteria mention one of them, a note points it out. | Παθήσεις ή ευρήματα που ο ασθενής δεν έχει, π.χ. «χωρίς εγκεφαλικές μεταστάσεις» ή «μη καπνιστής». Δεν χρησιμοποιούνται στην αναζήτηση. Αν τα κριτήρια ένταξης μιας μελέτης αναφέρουν κάποιο από αυτά, εμφανίζεται σχετική σημείωση. | yes |
| review.biomarkers | Biomarkers and key results | Βιοδείκτες και σημαντικά ευρήματα εξετάσεων | yes |
| review.prior_treatments | Treatments so far | Θεραπείες μέχρι σήμερα | yes |
| review.stage | Stage or class | Στάδιο ή κατηγορία | yes |
| review.prior_lines | Prior lines of therapy | Προηγούμενες γραμμές θεραπείας | yes |
| review.not_filters | Stage, ECOG and prior lines don't filter results, because the registries don't record them in a structured way. They are highlighted in the trial criteria. | Το στάδιο, η λειτουργική κατάσταση κατά ECOG και οι προηγούμενες γραμμές θεραπείας δεν χρησιμοποιούνται ως φίλτρα, επειδή τα μητρώα δεν τα καταγράφουν σε δομημένα πεδία. Επισημαίνονται στα κριτήρια της μελέτης. | yes |
| review.also_used | Also searched for: {items}. Switch to the clinician view to edit. | Στην αναζήτηση χρησιμοποιούνται επίσης: {items}. Για να τα επεξεργαστείτε, επιλέξτε την προβολή γιατρού. | yes |
| review.more_filters | More filters | Περισσότερα φίλτρα | yes |
| review.phase | Phase | Φάση | yes |
| review.include_closed | Include trials that are no longer recruiting | Να περιλαμβάνονται μελέτες που δεν δέχονται πλέον συμμετέχοντες | yes |
| review.search | Search trials | Αναζήτηση μελετών | yes |
| review.searching | Searching … | Αναζήτηση … | yes |
| review.ai_off_unavailable | AI is switched on but not available, so the description was analysed without AI. | Η τεχνητή νοημοσύνη είναι ενεργή αλλά δεν είναι διαθέσιμη, οπότε η περιγραφή αναλύθηκε χωρίς αυτήν. | yes |
| review.fallback_unavailable | The AI model could not be reached, so the description was analysed without AI. | Δεν ήταν δυνατή η σύνδεση με το μοντέλο τεχνητής νοημοσύνης, οπότε η περιγραφή αναλύθηκε χωρίς αυτό. | yes |
| review.fallback_invalid | The AI model gave an unusable answer, so the description was analysed without AI. | Η απάντηση του μοντέλου τεχνητής νοημοσύνης δεν ήταν αξιοποιήσιμη, οπότε η περιγραφή αναλύθηκε χωρίς αυτό. | yes |
| review.fallback_no_translation | The AI model gave no translation, so the translation is by Opus-MT. | Το μοντέλο τεχνητής νοημοσύνης δεν παρείχε μετάφραση, οπότε χρησιμοποιήθηκε το Opus-MT. | yes |
| review.no_llm_fields | Without AI, only age, sex, region and what the patient does not have are filled in. Add conditions yourself for better results. | Χωρίς τεχνητή νοημοσύνη συμπληρώνονται μόνο η ηλικία, το φύλο, η περιφέρεια και όσα ο ασθενής δεν έχει. Προσθέστε εσείς τις παθήσεις για καλύτερα αποτελέσματα. | yes |
| source.text | from the text | από το κείμενο | yes |
| source.ai | AI | ΤΝ | yes |
| source.rule | rule | κανόνας | yes |
| source.mt | machine translation | αυτόματη μετάφραση | yes |
| chips.add | Add and press Enter | Πληκτρολογήστε και πατήστε Enter | yes |
| chips.add_to | Add to {field} | Προσθήκη σε: {field} | yes |
| chips.remove | Remove {item} | Αφαίρεση: {item} | yes |
| sex.unknown | Not stated | Δεν αναφέρεται | yes |
| sex.female | Female | Γυναίκα | yes |
| sex.male | Male | Άνδρας | yes |
| results.title | Trials found | Μελέτες που βρέθηκαν | yes |
| results.count | Top {n} of {total} trials that pass the filters | Οι πρώτες {n} από τις {total} μελέτες που πληρούν τα κριτήρια των φίλτρων | yes |
| results.none | No trials pass these filters. Try a wider region or fewer filters. | Δεν βρέθηκαν μελέτες με αυτά τα φίλτρα. Δοκιμάστε ευρύτερη γεωγραφική περιοχή ή λιγότερα φίλτρα. | yes |
| results.queries | Queries used | Ερωτήματα αναζήτησης που χρησιμοποιήθηκαν | yes |
| why.matches | Matches: {terms} | Όροι που αντιστοιχούν στην αναζήτηση: {terms} | yes |
| why.region | site in {region} | κέντρο στην περιοχή: {region} | yes |
| why.ranks | BM25 #{bm25} · vectors #{dense} ({field}) · RRF {score} | BM25 #{bm25} · διανύσματα #{dense} ({field}) · RRF {score} | yes |
| trial.english_only | Available in English only | Διαθέσιμο μόνο στα αγγλικά | yes |
| trial.region_unknown | Region not stated | Η περιφέρεια δεν αναφέρεται | yes |
| trial_sex.all | All sexes | Όλα τα φύλα | yes |
| trial_sex.female | Women only | Μόνο γυναίκες | yes |
| trial_sex.male | Men only | Μόνο άνδρες | yes |
| age.range | ages {lo}–{hi} | ηλικίες {lo}–{hi} ετών | yes |
| age.min | ages {lo} and over | ηλικίες {lo} ετών και άνω | yes |
| age.max | ages up to {hi} | ηλικίες έως {hi} ετών | yes |
| age.any | any age | χωρίς όριο ηλικίας | yes |
| status.recruiting | Recruiting | Δέχεται συμμετέχοντες | yes |
| status.not_yet_recruiting | Not yet recruiting | Δεν δέχεται ακόμη συμμετέχοντες | yes |
| status.closed | Closed | Δεν δέχεται πλέον συμμετέχοντες | yes |
| phase.p_early_1 | Early phase 1 | Πρώιμη φάση 1 | yes |
| phase.p_1 | Phase 1 | Φάση 1 | yes |
| phase.p_2 | Phase 2 | Φάση 2 | yes |
| phase.p_3 | Phase 3 | Φάση 3 | yes |
| phase.p_4 | Phase 4 | Φάση 4 | yes |
| phase.na | Phase not applicable | Δεν εφαρμόζεται φάση | yes |
| phase.observational | Observational study | Μελέτη παρατήρησης | yes |
| phase.explain_early_1 | Early phase 1: a first, very small study in people, usually with low doses. | Πρώιμη φάση 1: μια πρώτη μελέτη με πολύ λίγους συμμετέχοντες, συνήθως με χαμηλές δόσεις. | yes |
| phase.explain_1 | Phase 1: tests safety and dose in a small group of people. | Φάση 1: εξετάζεται η ασφάλεια της θεραπείας και η δοσολογία σε μικρή ομάδα συμμετεχόντων. | yes |
| phase.explain_2 | Phase 2: tests whether the treatment works and how safe it is, in a larger group. | Φάση 2: εξετάζεται αν η θεραπεία είναι αποτελεσματική και πόσο ασφαλής είναι, σε μεγαλύτερη ομάδα συμμετεχόντων. | yes |
| phase.explain_3 | Phase 3: compares the treatment with the standard treatment or placebo in many people. | Φάση 3: η θεραπεία συγκρίνεται με την καθιερωμένη θεραπεία ή με εικονικό φάρμακο (placebo) σε μεγάλο αριθμό συμμετεχόντων. | yes |
| phase.explain_4 | Phase 4: studies an already approved treatment in everyday use. | Φάση 4: μελετάται μια ήδη εγκεκριμένη θεραπεία κατά τη χρήση της στην καθημερινή κλινική πράξη. | yes |
| phase.explain_observational | Observational study: participants are followed and no treatment is assigned by the study. | Μελέτη παρατήρησης: οι συμμετέχοντες παρακολουθούνται, χωρίς να καθορίζεται η θεραπεία τους από το πρωτόκολλο της μελέτης. | yes |
| flag.status_conflict | The two registries show a different status | Τα δύο μητρώα αναφέρουν διαφορετική κατάσταση της μελέτης | yes |
| flag.age_unspecified | Age limits not stated | Δεν αναφέρονται όρια ηλικίας | yes |
| flag.age_approximate | age limits approximate | ενδεικτικά όρια ηλικίας | yes |
| flag.region_unknown | Site region not stated | Δεν αναφέρεται η περιφέρεια του κέντρου | yes |
| flag.phase_unspecified | Phase not stated | Δεν αναφέρεται η φάση | yes |
| flag.healthy_volunteers_unspecified | Not stated whether healthy volunteers can take part | Δεν αναφέρεται αν η μελέτη δέχεται υγιείς εθελοντές | yes |
| detail.loading | Loading … | Φόρτωση … | yes |
| detail.not_found | This trial is not in the local data. | Η μελέτη δεν βρέθηκε στα τοπικά αποθηκευμένα δεδομένα. | yes |
| detail.last_updated | registry update {date} | ενημέρωση του μητρώου: {date} | yes |
| detail.official_greek | Official Greek text from the EU registry (CTIS). | Επίσημο ελληνικό κείμενο από το ευρωπαϊκό μητρώο (CTIS). | yes |
| detail.showing_english | Showing the English registry text. | Εμφανίζεται το αγγλικό κείμενο του μητρώου. | yes |
| detail.english_only | This trial is available in English only. | Το κείμενο της μελέτης είναι διαθέσιμο μόνο στα αγγλικά. | yes |
| detail.show_english | Show English text | Εμφάνιση αγγλικού κειμένου | yes |
| detail.show_greek | Show Greek text | Εμφάνιση ελληνικού κειμένου | yes |
| detail.summary | Summary | Περίληψη | yes |
| detail.simplify | Simplify with AI | Απλοποίηση με τεχνητή νοημοσύνη | yes |
| detail.simplifying | Simplifying with AI (about 20 seconds) … | Απλοποίηση με τεχνητή νοημοσύνη (περίπου 20 δευτερόλεπτα) … | yes |
| detail.simplify_needs_ai | A simplified summary needs the AI model (see the AI button at the top). | Για την απλοποίηση της περίληψης απαιτείται το μοντέλο τεχνητής νοημοσύνης (βλ. το κουμπί ΤΝ στο επάνω μέρος της οθόνης). | yes |
| detail.ai_what | What is being studied | Τι μελετάται | yes |
| detail.ai_who | Who the study is looking for | Ποιοι συμμετέχοντες αναζητούνται | yes |
| detail.ai_involves | What taking part involves | Τι περιλαμβάνει η συμμετοχή | yes |
| detail.about | About the trial | Σχετικά με τη μελέτη | yes |
| detail.conditions | Conditions | Παθήσεις | yes |
| detail.interventions | Treatments studied | Θεραπείες που μελετώνται | yes |
| detail.ages | Ages | Ηλικίες | yes |
| detail.sex | Sex | Φύλο | yes |
| detail.sponsor | Sponsor | Χορηγός | yes |
| detail.study_type | Study type | Τύπος μελέτης | yes |
| detail.healthy | Healthy volunteers | Υγιείς εθελοντές | yes |
| detail.criteria | Eligibility criteria (from the registry) | Κριτήρια επιλεξιμότητας (από το μητρώο) | yes |
| detail.inclusion | Inclusion criteria | Κριτήρια ένταξης | yes |
| detail.exclusion | Exclusion criteria | Κριτήρια αποκλεισμού | yes |
| detail.all_criteria | Show all criteria (word for word) | Εμφάνιση όλων των κριτηρίων (αυτούσια) | yes |
| detail.criteria_unsplit | The registry text could not be split cleanly into inclusion and exclusion criteria; check the original. | Δεν ήταν δυνατός ο σαφής διαχωρισμός του κειμένου του μητρώου σε κριτήρια ένταξης και αποκλεισμού. Ελέγξτε το πρωτότυπο κείμενο. | yes |
| detail.sites | Sites in Greece | Κέντρα στην Ελλάδα | yes |
| detail.contacts | Contacts | Στοιχεία επικοινωνίας | yes |
| detail.no_contacts | No contacts listed in the registry. | Δεν αναφέρονται στοιχεία επικοινωνίας στο μητρώο. | yes |
| detail.contacts_registry | The contact details of each site, including the doctors running the trial, are in the official registry (link below). | Τα στοιχεία επικοινωνίας κάθε κέντρου, μαζί με τους γιατρούς που διεξάγουν τη μελέτη, βρίσκονται στο επίσημο μητρώο (σύνδεσμος παρακάτω). | yes |
| detail.registry | Official registry | Επίσημο μητρώο | yes |
| detail.open_ctgov | Open on ClinicalTrials.gov | Προβολή στο ClinicalTrials.gov | yes |
| detail.open_ctis | Open on EU CTIS (euclinicaltrials.eu) | Προβολή στο ευρωπαϊκό μητρώο CTIS (euclinicaltrials.eu) | yes |
| llm.title | AI model | Μοντέλο τεχνητής νοημοσύνης | yes |
| llm.intro | The app works with or without an AI model. Both run on this computer. | Η εφαρμογή λειτουργεί με ή χωρίς μοντέλο τεχνητής νοημοσύνης. Και στις δύο περιπτώσεις, η επεξεργασία γίνεται σε αυτόν τον υπολογιστή. | yes |
| llm.with_ai_title | With AI (Qwen 3.5 4B): | Με τεχνητή νοημοσύνη (Qwen 3.5 4B): | yes |
| llm.with_ai | better translation, the fields are filled in for you, simplified trial summaries. {gb} GB download, about 15 seconds per description. | καλύτερη μετάφραση, αυτόματη συμπλήρωση πεδίων και απλοποιημένες περιλήψεις μελετών. Λήψη {gb} GB, περίπου 15 δευτερόλεπτα ανά περιγραφή. | yes |
| llm.without_ai_title | Without AI: | Χωρίς τεχνητή νοημοσύνη: | yes |
| llm.without_ai | a smaller translation model ({gb} GB) with the medical abbreviation glossary; you fill in conditions yourself. | μικρότερο μοντέλο μετάφρασης ({gb} GB) με γλωσσάριο ιατρικών συντομογραφιών. Συμπληρώνετε εσείς τις παθήσεις. | yes |
| llm.use_ai | Use the AI model | Χρήση του μοντέλου τεχνητής νοημοσύνης | yes |
| llm.button_on | AI: on | ΤΝ: ενεργή | yes |
| llm.button_off | AI: off | ΤΝ: ανενεργή | yes |
| llm.button_unavailable | AI: not available | ΤΝ: μη διαθέσιμη | yes |
| llm.ollama_missing | The AI model runs in Ollama, which is not running on this computer. Install or start Ollama, then check again. | Το μοντέλο εκτελείται μέσω του Ollama, το οποίο δεν εκτελείται αυτή τη στιγμή στον υπολογιστή σας. Εγκαταστήστε ή εκκινήστε το Ollama και ελέγξτε ξανά. | yes |
| llm.ollama_link | Download Ollama (ollama.com) | Λήψη του Ollama (ollama.com) | yes |
| llm.check_again | Check again | Επανέλεγχος | yes |
| llm.not_installed | Ollama is running, but the model is not downloaded yet ({gb} GB). | Το Ollama εκτελείται, αλλά δεν έχει γίνει ακόμη λήψη του μοντέλου ({gb} GB). | yes |
| llm.download | Download the model ({gb} GB) | Λήψη του μοντέλου ({gb} GB) | yes |
| llm.download_confirm | Download {gb} GB? On mobile data this can be expensive. | Θέλετε να κάνετε λήψη {gb} GB; Η χρήση δεδομένων κινητής τηλεφωνίας ενδέχεται να έχει υψηλό κόστος. | yes |
| llm.downloading | Downloading … {pct}% | Λήψη … {pct}% | yes |
| llm.download_failed | The download did not finish. Check that Ollama is running and try again. | Η λήψη δεν ολοκληρώθηκε. Ελέγξτε ότι εκτελείται το Ollama και δοκιμάστε ξανά. | yes |
| llm.installed | Model {model} is installed and ready. | Το μοντέλο {model} είναι εγκατεστημένο και έτοιμο. | yes |
| llm.remove | Remove the downloaded model | Αφαίρεση του μοντέλου που έχει ληφθεί | yes |
| llm.remove_confirm | Remove the AI model from this computer? You can download it again later. | Θέλετε να αφαιρέσετε το μοντέλο τεχνητής νοημοσύνης από αυτόν τον υπολογιστή; Μπορείτε να το κατεβάσετε ξανά αργότερα. | yes |
| llm.remove_failed | The model could not be removed. | Δεν ήταν δυνατή η αφαίρεση του μοντέλου. | yes |
| data.updated | Data last updated: {date}. | Τελευταία ενημέρωση δεδομένων: {date}. | yes |
| data.per_source | (ClinicalTrials.gov {ctgov}, EU CTIS {ctis}) | (ClinicalTrials.gov {ctgov}, EU CTIS {ctis}) | yes |
| data.stale | The data is more than 30 days old; trial statuses may have changed. | Έχουν περάσει πάνω από 30 ημέρες από την τελευταία ενημέρωση των δεδομένων. Η κατάσταση των μελετών ενδέχεται να έχει αλλάξει. | yes |
| footer.sources | Data: | Δεδομένα: | yes |
| footer.ema | (source: European Medicines Agency) | (πηγή: Ευρωπαϊκός Οργανισμός Φαρμάκων) | yes |
| error.server | The local server is not responding. Is the app still running? | Ο τοπικός διακομιστής δεν ανταποκρίνεται. Είναι ακόμη σε λειτουργία η εφαρμογή; | yes |
| error.parse | The description could not be analysed. Try again. | Δεν ήταν δυνατή η ανάλυση της περιγραφής. Δοκιμάστε ξανά. | yes |
| error.search | The search failed. Try again. | Η αναζήτηση απέτυχε. Δοκιμάστε ξανά. | yes |
| error.empty_search | Nothing to search for: add a translation or at least one condition. | Δεν υπάρχουν στοιχεία για αναζήτηση. Προσθέστε μετάφραση ή τουλάχιστον μία πάθηση. | yes |
| error.llm_unavailable | The AI model is not available right now. | Το μοντέλο τεχνητής νοημοσύνης δεν είναι διαθέσιμο αυτή τη στιγμή. | yes |
| error.simplify | The simplified summary could not be made. Try again. | Δεν ήταν δυνατή η δημιουργία απλοποιημένης περίληψης. Δοκιμάστε ξανά. | yes |
| common.close | Close | Κλείσιμο | yes |
| common.yes | Yes | Ναι | yes |
| common.no | No | Όχι | yes |
| review.search_text_hint | Your description, with the medical abbreviations and terms the glossary recognises written in English. The trial texts are in English, so other Greek words are not matched: for better results, add conditions in English below. | Η περιγραφή σας, με τις ιατρικές συντομογραφίες και τους όρους που αναγνωρίζει το γλωσσάριο γραμμένους στα αγγλικά. Τα κείμενα των μελετών είναι στα αγγλικά, οπότε οι υπόλοιπες ελληνικές λέξεις δεν αντιστοιχίζονται: για καλύτερα αποτελέσματα, προσθέστε παθήσεις στα αγγλικά παρακάτω. | yes |
| review.no_model_fields | Without a model, age, sex, region and what the patient does not have are filled in, and Greek medical abbreviations and common terms are written in English. Add conditions yourself for better results. | Χωρίς μοντέλο συμπληρώνονται η ηλικία, το φύλο, η περιφέρεια και όσα ο ασθενής δεν έχει, ενώ οι ελληνικές ιατρικές συντομογραφίες και οι συχνοί όροι γράφονται στα αγγλικά. Προσθέστε εσείς τις παθήσεις για καλύτερα αποτελέσματα. | yes |
| review.glossary_terms | Medical terms recognised ({n}) | Ιατρικοί όροι που αναγνωρίστηκαν ({n}) | yes |
| source.glossary | glossary | γλωσσάριο | yes |
| error.data | Could not load the trial data. Check your connection and reload the page. | Δεν ήταν δυνατή η φόρτωση των δεδομένων των μελετών. Ελέγξτε τη σύνδεσή σας και φορτώστε ξανά τη σελίδα. | yes |
| describe.optional | (optional) | (προαιρετικά) | yes |
| review.start_hint | Describe the patient above and press Analyse to fill in these fields, or fill them in directly. | Περιγράψτε τον ασθενή στο παραπάνω πεδίο και πατήστε «Ανάλυση περιγραφής» για να συμπληρωθούν αυτά τα πεδία, ή συμπληρώστε τα πεδία απευθείας. | yes |
| suggest.trials | {n} trials | {n} μελέτες | yes |
| pack.note | Greek descriptions are matched much better with the optional AI Natural Language Search Option. Without it, only medical abbreviations and some common terms are understood, so relevant trials can be missed. It translates your description and understands its medical meaning on this device; nothing you type is sent anywhere. It's a 414 MB download (better on Wi-Fi); only the model files are fetched, from Hugging Face. | Οι περιγραφές στα ελληνικά αντιστοιχίζονται πολύ καλύτερα με την προαιρετική Επιλογή αναζήτησης σε φυσική γλώσσα με τεχνητή νοημοσύνη. Χωρίς αυτήν αναγνωρίζονται μόνο ιατρικές συντομογραφίες και ορισμένοι συχνοί όροι, οπότε ενδέχεται να μη βρεθούν σχετικές μελέτες. Μεταφράζει την περιγραφή σας και κατανοεί το ιατρικό της νόημα σε αυτή τη συσκευή· τίποτα από όσα γράφετε δεν αποστέλλεται πουθενά. Πρόκειται για λήψη 414 MB (προτιμήστε Wi-Fi)· λαμβάνονται μόνο τα αρχεία του μοντέλου, από το Hugging Face. | yes |
| pack.use_session | Use for this visit | Χρήση μόνο για αυτή την επίσκεψη | yes |
| pack.save | Save in this browser | Αποθήκευση σε αυτό το πρόγραμμα περιήγησης | yes |
| pack.not_now | Not now | Όχι τώρα | yes |
| pack.delete | Delete the AI models from this browser | Διαγραφή των μοντέλων AI από αυτό το πρόγραμμα περιήγησης | yes |
| pack.title | AI Natural Language Search Option | Επιλογή αναζήτησης σε φυσική γλώσσα με τεχνητή νοημοσύνη (AI) | yes |
| pack.button_none | AI Natural Language Search: not downloaded | Αναζήτηση σε φυσική γλώσσα με ΤΝ: δεν έχει ληφθεί | yes |
| pack.button_on | AI Natural Language Search: on | Αναζήτηση σε φυσική γλώσσα με ΤΝ: ενεργή | yes |
| pack.button_off | AI Natural Language Search: off | Αναζήτηση σε φυσική γλώσσα με ΤΝ: ανενεργή | yes |
| pack.button_loading | AI Natural Language Search: {pct}% | Αναζήτηση σε φυσική γλώσσα με ΤΝ: {pct}% | yes |
| pack.use | Use AI natural language search | Χρήση TN για αναζήτηση σε φυσική γλώσσα με ΤΝ | yes |
| pack.downloading | Downloading the AI models … {done} of {total} MB | Λήψη των μοντέλων ΤΝ … {done} από {total} MB | yes |
| pack.preparing | Preparing the models on this device … | Προετοιμασία των μοντέλων σε αυτή τη συσκευή … | yes |
| pack.loading_saved | Loading the AI models saved in this browser … | Φόρτωση των μοντέλων ΤΝ που είναι αποθηκευμένα σε αυτό το πρόγραμμα περιήγησης … | yes |
| pack.translating | Translating on this device … | Μετάφραση σε αυτή τη συσκευή … | yes |
| pack.cancel | Cancel | Ακύρωση | yes |
| pack.ready_session | Loaded for this visit only: nothing is saved, and the models are gone when you close this tab. | Φορτώθηκε μόνο για αυτή την επίσκεψη: δεν αποθηκεύεται τίποτα και τα μοντέλα διαγράφονται όταν κλείσετε αυτή την καρτέλα. | yes |
| pack.saved | Saved in this browser · {mb} MB | Αποθηκευμένο σε αυτό το πρόγραμμα περιήγησης · {mb} MB | yes |
| pack.delete_confirm | Delete the AI models ({mb} MB) from this browser? You can download them again at any time. | Να διαγραφούν τα μοντέλα ΤΝ ({mb} MB) από αυτό το πρόγραμμα περιήγησης; Μπορείτε να τα κατεβάσετε ξανά οποιαδήποτε στιγμή. | yes |
| pack.models | Models: Opus-MT by Helsinki-NLP (CC BY 4.0) and MedCPT by NCBI (public domain), converted for the browser. | Μοντέλα: Opus-MT της Helsinki-NLP (CC BY 4.0) και MedCPT του NCBI (κοινό κτήμα), προσαρμοσμένα για το πρόγραμμα περιήγησης. | yes |
| pack.error_cancelled | Download cancelled. | Η λήψη ακυρώθηκε. | yes |
| pack.error_network | The download failed. Check your connection and try again. | Η λήψη απέτυχε. Ελέγξτε τη σύνδεσή σας και δοκιμάστε ξανά. | yes |
| pack.error_hash | A downloaded file did not match its checksum, so it was not used. Try again later. | Ένα αρχείο που λήφθηκε δεν αντιστοιχούσε στο άθροισμα ελέγχου του, οπότε δεν χρησιμοποιήθηκε. Δοκιμάστε ξανά αργότερα. | yes |
| pack.error_space | There isn't enough free space in this browser to save the AI models ({mb} MB). You can still use them for this visit. | Δεν υπάρχει αρκετός ελεύθερος χώρος σε αυτό το πρόγραμμα περιήγησης για να αποθηκευτούν τα μοντέλα ΤΝ ({mb} MB). Μπορείτε όμως να τα χρησιμοποιήσετε για αυτή την επίσκεψη. | yes |
| pack.error_storage | This browser doesn't allow saving the AI models (for example in a private window). You can still use them for this visit. | Αυτό το πρόγραμμα περιήγησης δεν επιτρέπει την αποθήκευση των μοντέλων ΤΝ (π.χ. σε ιδιωτικό παράθυρο). Μπορείτε όμως να τα χρησιμοποιήσετε για αυτή την επίσκεψη. | yes |
| pack.error_missing | The saved AI models are incomplete. Download them again. | Τα αποθηκευμένα μοντέλα ΤΝ δεν είναι πλήρη. Κατεβάστε τα ξανά. | yes |
| pack.error_load | AI natural language search could not run on this device (it needs about 1 GB of memory). The search works without it. | Η αναζήτηση σε φυσική γλώσσα με ΤΝ δεν μπόρεσε να εκτελεστεί σε αυτή τη συσκευή (χρειάζεται περίπου 1 GB μνήμης). Η αναζήτηση λειτουργεί και χωρίς αυτήν. | yes |
| pack.memory_reloaded | The page was reloaded while the AI models were in use: this device probably doesn't have enough memory for them. The search works without them. | Η σελίδα φορτώθηκε ξανά ενώ χρησιμοποιούνταν τα μοντέλα ΤΝ: αυτή η συσκευή μάλλον δεν έχει αρκετή μνήμη για αυτά. Η αναζήτηση λειτουργεί και χωρίς αυτά. | yes |
| pack.memory_low | On this device the page was reloaded while the AI models were in use, so they no longer start by themselves. You can try again, but the page may reload. | Σε αυτή τη συσκευή η σελίδα φορτώθηκε ξανά ενώ χρησιμοποιούνταν τα μοντέλα ΤΝ, γι' αυτό δεν ξεκινούν πλέον αυτόματα. Μπορείτε να δοκιμάσετε ξανά, αλλά η σελίδα ίσως ξαναφορτωθεί. | yes |
| pack.ios | On iPhone and iPad the browser may not have enough memory for the AI models. If the page reloads, search without them. | Σε iPhone και iPad το πρόγραμμα περιήγησης ίσως να μην έχει αρκετή μνήμη για τα μοντέλα ΤΝ. Αν η σελίδα ξαναφορτωθεί, κάντε την αναζήτηση χωρίς αυτά. | yes |
