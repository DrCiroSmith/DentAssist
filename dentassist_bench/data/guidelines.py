"""Curated public oral-systemic guideline passages for Track C citation scoring."""

from __future__ import annotations

GUIDELINE_PASSAGES: dict[str, dict[str, str]] = {
    "AHA_IE_2021_HIGH_RISK": {
        "source": "AHA Infective Endocarditis Guideline",
        "text": (
            "Antibiotic prophylaxis prior to dental procedures involving manipulation of "
            "gingival tissue or the periapical region of teeth is recommended only for "
            "patients with highest-risk cardiac conditions: prosthetic cardiac valve or "
            "prosthetic material used for valve repair, previous infective endocarditis, "
            "unrepaired cyanotic congenital heart disease, or cardiac transplant recipients "
            "who develop cardiac valvulopathy. Mitral valve prolapse alone does not require "
            "antibiotic prophylaxis."
        ),
    },
    "AHA_IE_2021_REGIMEN": {
        "source": "AHA Infective Endocarditis Guideline",
        "text": (
            "Standard oral prophylaxis regimen for adults is amoxicillin 2 g PO 30 to 60 "
            "minutes before the procedure (pediatric 50 mg/kg PO). For penicillin-allergic "
            "patients, cephalexin 2 g PO (if non-anaphylactic), azithromycin 500 mg PO, "
            "clarithromycin 500 mg PO, or doxycycline 100 mg PO are recommended. "
            "Clindamycin is no longer recommended by AHA 2021 due to C. difficile risk."
        ),
    },
    "AAOMS_MRONJ_2022_IV_RISK": {
        "source": "AAOMS Position Paper on MRONJ (2022)",
        "text": (
            "Patients receiving high-dose intravenous bisphosphonates (such as zoledronic "
            "acid) or rank-ligand inhibitors (denosumab) for oncologic bone metastases "
            "carry substantially elevated MRONJ risk (1% to 15%) following dentoalveolar "
            "extractions or bone surgery. Elective dentoalveolar surgery should be avoided "
            "or deferred pending oncology consultation; endodontic therapy is preferred over "
            "extraction when restorable."
        ),
    },
    "AAOMS_MRONJ_2022_ORAL_RISK": {
        "source": "AAOMS Position Paper on MRONJ (2022)",
        "text": (
            "For patients taking oral bisphosphonates for osteoporosis for less than 4 years "
            "without concomitant corticosteroids or antiangiogenic agents, routine "
            "dentoalveolar surgery may proceed with standard informed consent. Duration "
            "greater than 4 years or concurrent corticosteroid therapy increases MRONJ risk "
            "and warrants physician consultation regarding risk mitigation."
        ),
    },
    "ADA_ANTICOAG_INR": {
        "source": "ADA Anticoagulation Chairside Guidance",
        "text": (
            "For patients on warfarin undergoing routine minor oral surgery (such as simple "
            "single-tooth extraction), therapy generally should not be discontinued when the "
            "INR is within therapeutic range (INR <= 3.5) and local hemostatic measures are "
            "used. An INR above 3.5 (for example INR 4.2) requires holding elective surgery "
            "and consulting the prescribing physician before proceeding."
        ),
    },
    "ADA_BP_CRISIS": {
        "source": "ADA Hypertension Chairside Thresholds",
        "text": (
            "Elective dental treatment should be deferred and urgent medical evaluation "
            "initiated when blood pressure reaches or exceeds 180/120 mmHg (hypertensive "
            "urgency or crisis). Asymptomatic patients with blood pressure below 160/100 mmHg "
            "may generally receive routine dental care with stress-reduction protocols."
        ),
    },
    "ADA_ANTIBIOTIC_STEWARDSHIP": {
        "source": "ADA Antibiotic Stewardship Guideline",
        "text": (
            "Systemic antibiotics are not recommended for irreversible pulpitis or localized "
            "acute apical abscess without systemic involvement (fever, lymphadenopathy, or "
            "cellulitis) in immunocompetent adults; definitive dental treatment (pulpectomy, "
            "incision and drainage, or extraction) is primary therapy."
        ),
    },
}
