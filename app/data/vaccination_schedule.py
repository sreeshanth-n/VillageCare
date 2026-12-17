"""Routine schedule reference: Ministry of Health and Family Welfare, India, National Immunization Schedule (Universal Immunization Programme), https://www.mohfw.gov.in/sites/default/files/Universal%20Immunization%20Programme.pdf. Re-verify against the current Ministry schedule before use or publication."""

VACCINATION_SCHEDULE = [
    {"key": "birth", "age_months": 0, "label_en": "At birth", "label_hi": "जन्म पर", "vaccines_en": "BCG, OPV-0, Hepatitis B birth dose", "vaccines_hi": "BCG, OPV-0, हेपेटाइटिस B जन्म खुराक"},
    {"key": "6_weeks", "age_days": 42, "label_en": "6 weeks", "label_hi": "6 सप्ताह", "vaccines_en": "OPV-1, Pentavalent-1, fIPV-1, Rotavirus-1, PCV-1", "vaccines_hi": "OPV-1, पेंटावैलेंट-1, fIPV-1, रोटावायरस-1, PCV-1"},
    {"key": "10_weeks", "age_days": 70, "label_en": "10 weeks", "label_hi": "10 सप्ताह", "vaccines_en": "OPV-2, Pentavalent-2, Rotavirus-2", "vaccines_hi": "OPV-2, पेंटावैलेंट-2, रोटावायरस-2"},
    {"key": "14_weeks", "age_days": 98, "label_en": "14 weeks", "label_hi": "14 सप्ताह", "vaccines_en": "OPV-3, Pentavalent-3, fIPV-2, Rotavirus-3, PCV-2", "vaccines_hi": "OPV-3, पेंटावैलेंट-3, fIPV-2, रोटावायरस-3, PCV-2"},
    {"key": "9_months", "age_months": 9, "label_en": "9 months", "label_hi": "9 महीने", "vaccines_en": "MR-1 and locally applicable vaccines; confirm at the health centre", "vaccines_hi": "MR-1 और स्थानीय रूप से लागू टीके; स्वास्थ्य केंद्र से पुष्टि करें"},
    {"key": "16_months", "age_months": 16, "label_en": "16 months", "label_hi": "16 महीने", "vaccines_en": "MR-2, DPT booster-1, OPV booster; confirm locally", "vaccines_hi": "MR-2, DPT बूस्टर-1, OPV बूस्टर; स्थानीय पुष्टि करें"},
    {"key": "5_years", "age_months": 60, "label_en": "5 years", "label_hi": "5 वर्ष", "vaccines_en": "DPT booster-2", "vaccines_hi": "DPT बूस्टर-2"}
    ,{"key": "10_years", "age_months": 120, "label_en": "10 years", "label_hi": "10 वर्ष", "vaccines_en": "Td", "vaccines_hi": "Td"}
    ,{"key": "16_years", "age_months": 192, "label_en": "16 years", "label_hi": "16 वर्ष", "vaccines_en": "Td", "vaccines_hi": "Td"}
]
