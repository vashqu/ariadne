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
| notice.not_advice_title | Not medical advice. | Δεν αποτελεί ιατρική συμβουλή. | no |
| notice.not_advice | This tool searches public trial registries. It does not decide whether anyone can take part in a trial. Always check the official registry and talk to a doctor. | Το εργαλείο αναζητά σε δημόσια μητρώα κλινικών μελετών. Δεν κρίνει αν κάποιος μπορεί να συμμετάσχει σε μια μελέτη. Ελέγχετε πάντα το επίσημο μητρώο και συζητήστε το με γιατρό. | no |
| privacy.local | Your description stays on this computer: it is processed here and not sent anywhere. | Η περιγραφή σας μένει σε αυτόν τον υπολογιστή: η επεξεργασία της γίνεται εδώ και δεν αποστέλλεται πουθενά. | no |
| footer.ai | Search, analysis of the description, translation and simplified summaries use AI and can contain errors. Check every result against the official registry, together with a doctor. | Η αναζήτηση, η ανάλυση της περιγραφής, η μετάφραση και οι απλοποιημένες περιλήψεις χρησιμοποιούν τεχνητή νοημοσύνη και μπορεί να περιέχουν λάθη. Ελέγξτε κάθε αποτέλεσμα στο επίσημο μητρώο, μαζί με γιατρό. | no |
| results.not_verdict | Results are trials whose registry text matches your search. They are not a judgement on whether the person can take part. | Τα αποτελέσματα είναι μελέτες των οποίων το κείμενο στο μητρώο ταιριάζει με την αναζήτησή σας. Δεν αποτελούν κρίση για το αν το άτομο μπορεί να συμμετάσχει. | no |
| detail.verify | Found with AI-assisted search. Check the details in the official registry and with a doctor. | Βρέθηκε με αναζήτηση που χρησιμοποιεί τεχνητή νοημοσύνη. Ελέγξτε τα στοιχεία στο επίσημο μητρώο και με γιατρό. | no |
| detail.requirements | Key trial requirements (from the registry) | Βασικές προϋποθέσεις της μελέτης (από το μητρώο) | no |
| detail.requirements_hint | The first criteria as the registry lists them, word for word. Only the study team decides who can take part. | Τα πρώτα κριτήρια όπως τα αναφέρει το μητρώο, αυτούσια. Μόνο η ερευνητική ομάδα αποφασίζει ποιος μπορεί να συμμετάσχει. | no |
| notice.exclusion_mention | Mentioned in the exclusion criteria: "{term}". Check the trial text. | Αναφέρεται στα κριτήρια αποκλεισμού: «{term}». Ελέγξτε το κείμενο της μελέτης. | no |
| notice.inclusion_negated | "{term}" (marked as not present) is mentioned in the inclusion criteria. Check the trial text. | Το «{term}» (σημειώθηκε ότι δεν υπάρχει) αναφέρεται στα κριτήρια ένταξης. Ελέγξτε το κείμενο της μελέτης. | no |
| detail.simplify_label | Simplified by AI (Qwen, on this computer). It may contain errors or leave things out; the registry text below is the reference. | Απλοποίηση από τεχνητή νοημοσύνη (Qwen, σε αυτόν τον υπολογιστή). Μπορεί να έχει λάθη ή παραλείψεις· το κείμενο του μητρώου παρακάτω είναι αυτό που ισχύει. | no |
| review.hint | These fields were filled in from your description, partly by AI, and can be wrong. Correct them before searching: only what is shown here is searched. | Τα πεδία συμπληρώθηκαν από την περιγραφή σας, εν μέρει με τεχνητή νοημοσύνη, και μπορεί να είναι λάθος. Διορθώστε τα πριν την αναζήτηση: αναζητείται μόνο ό,τι φαίνεται εδώ. | no |
| review.translation_hint | Machine translation into English, used for the search (most trial texts are in English). Check that it says what you meant. | Αυτόματη μετάφραση στα αγγλικά, που χρησιμοποιείται για την αναζήτηση (τα περισσότερα κείμενα μελετών είναι στα αγγλικά). Ελέγξτε ότι λέει αυτό που εννοείτε. | no |
| llm.no_text_sent | Downloading or removing the model never sends your description anywhere. The model runs on this computer. | Η λήψη ή η αφαίρεση του μοντέλου δεν στέλνει ποτέ την περιγραφή σας πουθενά. Το μοντέλο τρέχει σε αυτόν τον υπολογιστή. | no |
| detail.share | Link to this trial: {link}. It does not contain your description. | Σύνδεσμος για αυτή τη μελέτη: {link}. Δεν περιέχει την περιγραφή σας. | no |

## 2. Everything else

| Key | English | Greek | Reviewed |
|---|---|---|---|
| app.title | Clinical trials in Greece | Κλινικές μελέτες στην Ελλάδα | no |
| app.tagline | Search recruiting trials with sites in Greece, in Greek or English | Αναζήτηση μελετών που δέχονται συμμετέχοντες σε κέντρα στην Ελλάδα, στα ελληνικά ή στα αγγλικά | no |
| mode.label | View | Προβολή | no |
| mode.patient | Patient | Ασθενής | no |
| mode.clinician | Clinician | Γιατρός | no |
| describe.title | Describe the patient | Περιγράψτε τον ασθενή | no |
| describe.hint | In your own words or in clinical shorthand: age, sex, diagnosis, important results, treatments so far, where they live. | Με δικά σας λόγια ή με ιατρικές συντομογραφίες: ηλικία, φύλο, διάγνωση, σημαντικά αποτελέσματα, θεραπείες μέχρι τώρα, πού μένει. | no |
| describe.placeholder | e.g. My mother is 68 and has breast cancer that has spread to the bones. HER2 negative. We live in Thessaloniki. | π.χ. Η μητέρα μου είναι 68 χρονών και έχει καρκίνο του μαστού με μεταστάσεις στα οστά. HER2 αρνητικός. Μένουμε στη Θεσσαλονίκη. | no |
| describe.analyse | Analyse description | Ανάλυση περιγραφής | no |
| describe.analysing_llm | Analysing with AI (about 15 seconds) … | Ανάλυση με τεχνητή νοημοσύνη (περίπου 15 δευτερόλεπτα) … | no |
| describe.analysing | Analysing … | Ανάλυση … | no |
| describe.analysing_download | Analysing … The first time, the translation model ({gb} GB) is downloaded; this can take a few minutes. | Ανάλυση … Την πρώτη φορά κατεβαίνει το μοντέλο μετάφρασης ({gb} GB)· μπορεί να πάρει μερικά λεπτά. | no |
| describe.empty | Write a description first. | Γράψτε πρώτα μια περιγραφή. | no |
| review.title | Check what will be searched | Ελέγξτε τι θα αναζητηθεί | no |
| review.translation | Translation | Μετάφραση | no |
| review.text | Text used for the search | Κείμενο για την αναζήτηση | no |
| review.glossary | Abbreviations recognised ({n}) | Συντομογραφίες που αναγνωρίστηκαν ({n}) | no |
| review.age | Age | Ηλικία | no |
| review.sex | Sex | Φύλο | no |
| review.region | Region | Περιφέρεια | no |
| review.region_all | All of Greece | Όλη η Ελλάδα | no |
| review.conditions | Conditions | Παθήσεις | no |
| review.negated | Not present | Δεν υπάρχει | no |
| review.negated_hint | Findings the description says are absent. They are left out of the search and never treated as a reason to exclude a trial. | Ευρήματα που η περιγραφή λέει ότι δεν υπάρχουν. Δεν μπαίνουν στην αναζήτηση και δεν θεωρούνται ποτέ λόγος αποκλεισμού μιας μελέτης. | no |
| review.biomarkers | Biomarkers and key results | Βιοδείκτες και βασικά αποτελέσματα | no |
| review.prior_treatments | Treatments so far | Θεραπείες μέχρι τώρα | no |
| review.stage | Stage or class | Στάδιο ή κατηγορία | no |
| review.prior_lines | Prior lines of therapy | Προηγούμενες γραμμές θεραπείας | no |
| review.not_filters | Stage, ECOG and prior lines don't filter results, because the registries don't record them in a structured way. They are highlighted in the trial criteria. | Το στάδιο, το ECOG και οι προηγούμενες γραμμές δεν φιλτράρουν τα αποτελέσματα, γιατί τα μητρώα δεν τα καταγράφουν με δομημένο τρόπο. Επισημαίνονται στα κριτήρια της μελέτης. | no |
| review.also_used | Also searched for: {items}. Switch to the clinician view to edit. | Αναζητούνται επίσης: {items}. Για αλλαγές, περάστε στην προβολή γιατρού. | no |
| review.more_filters | More filters | Περισσότερα φίλτρα | no |
| review.phase | Phase | Φάση | no |
| review.include_closed | Include trials that are no longer recruiting | Να περιλαμβάνονται μελέτες που δεν δέχονται πλέον συμμετέχοντες | no |
| review.search | Search trials | Αναζήτηση μελετών | no |
| review.searching | Searching … | Αναζήτηση … | no |
| review.ai_off_unavailable | AI is switched on but not available, so the description was analysed without AI. | Η τεχνητή νοημοσύνη είναι ενεργή αλλά δεν είναι διαθέσιμη, οπότε η περιγραφή αναλύθηκε χωρίς αυτήν. | no |
| review.fallback_unavailable | The AI model could not be reached, so the description was analysed without AI. | Δεν ήταν δυνατή η σύνδεση με το μοντέλο τεχνητής νοημοσύνης, οπότε η περιγραφή αναλύθηκε χωρίς αυτό. | no |
| review.fallback_invalid | The AI model gave an unusable answer, so the description was analysed without AI. | Το μοντέλο τεχνητής νοημοσύνης έδωσε μη αξιοποιήσιμη απάντηση, οπότε η περιγραφή αναλύθηκε χωρίς αυτό. | no |
| review.fallback_no_translation | The AI model gave no translation, so the translation is by Opus-MT. | Το μοντέλο τεχνητής νοημοσύνης δεν έδωσε μετάφραση, οπότε η μετάφραση έγινε με το Opus-MT. | no |
| review.no_llm_fields | Without AI, only age, sex, region and findings marked as absent are filled in. Add conditions yourself for better results. | Χωρίς τεχνητή νοημοσύνη συμπληρώνονται μόνο η ηλικία, το φύλο, η περιφέρεια και τα ευρήματα που δεν υπάρχουν. Προσθέστε μόνοι σας τις παθήσεις για καλύτερα αποτελέσματα. | no |
| source.text | from the text | από το κείμενο | no |
| source.ai | AI | ΤΝ | no |
| source.rule | rule | κανόνας | no |
| source.mt | machine translation | αυτόματη μετάφραση | no |
| chips.add | Add and press Enter | Προσθήκη και Enter | no |
| chips.add_to | Add to {field} | Προσθήκη σε: {field} | no |
| chips.remove | Remove {item} | Αφαίρεση: {item} | no |
| sex.unknown | Not stated | Δεν αναφέρεται | no |
| sex.female | Female | Γυναίκα | no |
| sex.male | Male | Άνδρας | no |
| results.title | Trials found | Μελέτες που βρέθηκαν | no |
| results.count | Top {n} of {total} trials that pass the filters | Οι πρώτες {n} από {total} μελέτες που περνούν τα φίλτρα | no |
| results.none | No trials pass these filters. Try a wider region or fewer filters. | Καμία μελέτη δεν περνά αυτά τα φίλτρα. Δοκιμάστε μεγαλύτερη περιοχή ή λιγότερα φίλτρα. | no |
| results.queries | Queries used | Ερωτήματα που χρησιμοποιήθηκαν | no |
| why.matches | Matches: {terms} | Ταιριάζει: {terms} | no |
| why.region | site in {region} | κέντρο σε: {region} | no |
| why.ranks | BM25 #{bm25} · vectors #{dense} ({field}) · RRF {score} | BM25 #{bm25} · διανύσματα #{dense} ({field}) · RRF {score} | no |
| trial.english_only | Available in English only | Διαθέσιμο μόνο στα αγγλικά | no |
| trial.region_unknown | Region not stated | Η περιφέρεια δεν αναφέρεται | no |
| trial_sex.all | All sexes | Όλα τα φύλα | no |
| trial_sex.female | Women only | Μόνο γυναίκες | no |
| trial_sex.male | Men only | Μόνο άνδρες | no |
| age.range | ages {lo}–{hi} | ηλικίες {lo}–{hi} | no |
| age.min | ages {lo} and over | ηλικίες {lo} και άνω | no |
| age.max | ages up to {hi} | ηλικίες έως {hi} | no |
| age.any | any age | χωρίς όριο ηλικίας | no |
| status.recruiting | Recruiting | Δέχεται συμμετέχοντες | no |
| status.not_yet_recruiting | Not yet recruiting | Δεν δέχεται ακόμη συμμετέχοντες | no |
| status.closed | Closed | Έκλεισε | no |
| phase.p_early_1 | Early phase 1 | Πρώιμη φάση 1 | no |
| phase.p_1 | Phase 1 | Φάση 1 | no |
| phase.p_2 | Phase 2 | Φάση 2 | no |
| phase.p_3 | Phase 3 | Φάση 3 | no |
| phase.p_4 | Phase 4 | Φάση 4 | no |
| phase.na | Phase not applicable | Η φάση δεν εφαρμόζεται | no |
| phase.observational | Observational study | Μελέτη παρατήρησης | no |
| phase.explain_early_1 | Early phase 1: a first, very small study in people, usually with low doses. | Πρώιμη φάση 1: μια πρώτη, πολύ μικρή μελέτη σε ανθρώπους, συνήθως με χαμηλές δόσεις. | no |
| phase.explain_1 | Phase 1: tests safety and dose in a small group of people. | Φάση 1: ελέγχει την ασφάλεια και τη δόση σε μικρή ομάδα ανθρώπων. | no |
| phase.explain_2 | Phase 2: tests whether the treatment works and how safe it is, in a larger group. | Φάση 2: ελέγχει αν η θεραπεία δουλεύει και πόσο ασφαλής είναι, σε μεγαλύτερη ομάδα. | no |
| phase.explain_3 | Phase 3: compares the treatment with the standard treatment or placebo in many people. | Φάση 3: συγκρίνει τη θεραπεία με τη συνήθη θεραπεία ή με εικονικό φάρμακο σε πολλούς ανθρώπους. | no |
| phase.explain_4 | Phase 4: studies an already approved treatment in everyday use. | Φάση 4: μελετά μια ήδη εγκεκριμένη θεραπεία στην καθημερινή χρήση. | no |
| phase.explain_observational | Observational study: participants are followed and no treatment is assigned by the study. | Μελέτη παρατήρησης: οι συμμετέχοντες παρακολουθούνται και η μελέτη δεν τους αναθέτει θεραπεία. | no |
| flag.status_conflict | The two registries show a different status | Τα δύο μητρώα δείχνουν διαφορετική κατάσταση | no |
| flag.age_unspecified | Age limits not stated | Δεν αναφέρονται όρια ηλικίας | no |
| flag.age_approximate | age limits approximate | κατά προσέγγιση όρια ηλικίας | no |
| flag.region_unknown | Site region not stated | Δεν αναφέρεται η περιφέρεια του κέντρου | no |
| flag.phase_unspecified | Phase not stated | Δεν αναφέρεται η φάση | no |
| flag.healthy_volunteers_unspecified | Not stated whether healthy volunteers can take part | Δεν αναφέρεται αν δέχεται υγιείς εθελοντές | no |
| detail.loading | Loading … | Φόρτωση … | no |
| detail.not_found | This trial is not in the local data. | Η μελέτη δεν υπάρχει στα τοπικά δεδομένα. | no |
| detail.last_updated | registry update {date} | ενημέρωση μητρώου {date} | no |
| detail.official_greek | Official Greek text from the EU registry (CTIS). | Επίσημο ελληνικό κείμενο από το ευρωπαϊκό μητρώο (CTIS). | no |
| detail.showing_english | Showing the English registry text. | Εμφανίζεται το αγγλικό κείμενο του μητρώου. | no |
| detail.english_only | This trial is available in English only. | Η μελέτη είναι διαθέσιμη μόνο στα αγγλικά. | no |
| detail.show_english | Show English text | Εμφάνιση αγγλικού κειμένου | no |
| detail.show_greek | Show Greek text | Εμφάνιση ελληνικού κειμένου | no |
| detail.summary | Summary | Περίληψη | no |
| detail.simplify | Simplify with AI | Απλοποίηση με τεχνητή νοημοσύνη | no |
| detail.simplifying | Simplifying with AI (about 20 seconds) … | Απλοποίηση με τεχνητή νοημοσύνη (περίπου 20 δευτερόλεπτα) … | no |
| detail.simplify_needs_ai | A simplified summary needs the AI model (see the AI button at the top). | Η απλοποιημένη περίληψη χρειάζεται το μοντέλο τεχνητής νοημοσύνης (δείτε το κουμπί ΤΝ επάνω). | no |
| detail.ai_what | What is being studied | Τι μελετάται | no |
| detail.ai_who | Who the study is looking for | Ποιους αναζητά η μελέτη | no |
| detail.ai_involves | What taking part involves | Τι περιλαμβάνει η συμμετοχή | no |
| detail.about | About the trial | Σχετικά με τη μελέτη | no |
| detail.conditions | Conditions | Παθήσεις | no |
| detail.interventions | Treatments studied | Θεραπείες που μελετώνται | no |
| detail.ages | Ages | Ηλικίες | no |
| detail.sex | Sex | Φύλο | no |
| detail.sponsor | Sponsor | Χορηγός | no |
| detail.study_type | Study type | Τύπος μελέτης | no |
| detail.healthy | Healthy volunteers | Υγιείς εθελοντές | no |
| detail.criteria | Eligibility criteria (from the registry) | Κριτήρια επιλεξιμότητας (από το μητρώο) | no |
| detail.inclusion | Inclusion criteria | Κριτήρια ένταξης | no |
| detail.exclusion | Exclusion criteria | Κριτήρια αποκλεισμού | no |
| detail.all_criteria | Show all criteria (word for word) | Εμφάνιση όλων των κριτηρίων (αυτούσια) | no |
| detail.criteria_unsplit | The registry text could not be split cleanly into inclusion and exclusion criteria; check the original. | Το κείμενο του μητρώου δεν χωρίστηκε καθαρά σε κριτήρια ένταξης και αποκλεισμού· ελέγξτε το πρωτότυπο. | no |
| detail.sites | Sites in Greece | Κέντρα στην Ελλάδα | no |
| detail.contacts | Contacts | Επικοινωνία | no |
| detail.no_contacts | No contacts listed in the registry. | Δεν αναφέρονται στοιχεία επικοινωνίας στο μητρώο. | no |
| detail.registry | Official registry | Επίσημο μητρώο | no |
| detail.open_ctgov | Open on ClinicalTrials.gov | Άνοιγμα στο ClinicalTrials.gov | no |
| detail.open_ctis | Open on EU CTIS (euclinicaltrials.eu) | Άνοιγμα στο EU CTIS (euclinicaltrials.eu) | no |
| llm.title | AI model | Μοντέλο τεχνητής νοημοσύνης | no |
| llm.intro | The app works with or without an AI model. Both run on this computer. | Η εφαρμογή λειτουργεί με ή χωρίς μοντέλο τεχνητής νοημοσύνης. Και τα δύο τρέχουν σε αυτόν τον υπολογιστή. | no |
| llm.with_ai_title | With AI (Qwen 3.5 4B): | Με τεχνητή νοημοσύνη (Qwen 3.5 4B): | no |
| llm.with_ai | better translation, the fields are filled in for you, simplified trial summaries. {gb} GB download, about 15 seconds per description. | καλύτερη μετάφραση, τα πεδία συμπληρώνονται αυτόματα, απλοποιημένες περιλήψεις μελετών. Λήψη {gb} GB, περίπου 15 δευτερόλεπτα ανά περιγραφή. | no |
| llm.without_ai_title | Without AI: | Χωρίς τεχνητή νοημοσύνη: | no |
| llm.without_ai | a smaller translation model ({gb} GB) with the medical abbreviation glossary; you fill in conditions yourself. | ένα μικρότερο μοντέλο μετάφρασης ({gb} GB) με το γλωσσάριο ιατρικών συντομογραφιών· τις παθήσεις τις συμπληρώνετε εσείς. | no |
| llm.use_ai | Use the AI model | Χρήση του μοντέλου τεχνητής νοημοσύνης | no |
| llm.button_on | AI: on | ΤΝ: ενεργή | no |
| llm.button_off | AI: off | ΤΝ: ανενεργή | no |
| llm.button_unavailable | AI: not available | ΤΝ: μη διαθέσιμη | no |
| llm.ollama_missing | The AI model runs in Ollama, which is not running on this computer. Install or start Ollama, then check again. | Το μοντέλο τρέχει στο Ollama, που δεν εκτελείται σε αυτόν τον υπολογιστή. Εγκαταστήστε ή ξεκινήστε το Ollama και ελέγξτε ξανά. | no |
| llm.ollama_link | Download Ollama (ollama.com) | Λήψη του Ollama (ollama.com) | no |
| llm.check_again | Check again | Έλεγχος ξανά | no |
| llm.not_installed | Ollama is running, but the model is not downloaded yet ({gb} GB). | Το Ollama εκτελείται, αλλά το μοντέλο δεν έχει κατέβει ακόμη ({gb} GB). | no |
| llm.download | Download the model ({gb} GB) | Λήψη του μοντέλου ({gb} GB) | no |
| llm.download_confirm | Download {gb} GB? On mobile data this can be expensive. | Λήψη {gb} GB; Με δεδομένα κινητής μπορεί να κοστίσει. | no |
| llm.downloading | Downloading … {pct}% | Λήψη … {pct}% | no |
| llm.download_failed | The download did not finish. Check that Ollama is running and try again. | Η λήψη δεν ολοκληρώθηκε. Ελέγξτε ότι εκτελείται το Ollama και δοκιμάστε ξανά. | no |
| llm.installed | Model {model} is installed and ready. | Το μοντέλο {model} είναι εγκατεστημένο και έτοιμο. | no |
| llm.remove | Remove the downloaded model | Αφαίρεση του μοντέλου | no |
| llm.remove_confirm | Remove the AI model from this computer? You can download it again later. | Αφαίρεση του μοντέλου από αυτόν τον υπολογιστή; Μπορείτε να το κατεβάσετε ξανά αργότερα. | no |
| llm.remove_failed | The model could not be removed. | Δεν ήταν δυνατή η αφαίρεση του μοντέλου. | no |
| data.updated | Data last updated: {date}. | Τελευταία ενημέρωση δεδομένων: {date}. | no |
| data.per_source | (ClinicalTrials.gov {ctgov}, EU CTIS {ctis}) | (ClinicalTrials.gov {ctgov}, EU CTIS {ctis}) | no |
| data.stale | The data is more than 30 days old; trial statuses may have changed. | Τα δεδομένα είναι παλαιότερα από 30 ημέρες· η κατάσταση των μελετών μπορεί να έχει αλλάξει. | no |
| footer.sources | Data: | Δεδομένα: | no |
| footer.ema | (source: European Medicines Agency) | (πηγή: Ευρωπαϊκός Οργανισμός Φαρμάκων) | no |
| error.server | The local server is not responding. Is the app still running? | Ο τοπικός διακομιστής δεν αποκρίνεται. Εκτελείται ακόμη η εφαρμογή; | no |
| error.parse | The description could not be analysed. Try again. | Δεν ήταν δυνατή η ανάλυση της περιγραφής. Δοκιμάστε ξανά. | no |
| error.search | The search failed. Try again. | Η αναζήτηση απέτυχε. Δοκιμάστε ξανά. | no |
| error.empty_search | Nothing to search for: add a translation or at least one condition. | Δεν υπάρχει τίποτα για αναζήτηση: προσθέστε κείμενο ή τουλάχιστον μία πάθηση. | no |
| error.llm_unavailable | The AI model is not available right now. | Το μοντέλο τεχνητής νοημοσύνης δεν είναι διαθέσιμο αυτή τη στιγμή. | no |
| error.simplify | The simplified summary could not be made. Try again. | Δεν ήταν δυνατή η απλοποιημένη περίληψη. Δοκιμάστε ξανά. | no |
| common.close | Close | Κλείσιμο | no |
| common.yes | Yes | Ναι | no |
| common.no | No | Όχι | no |
