"""Map supported work activities to field audiences without inferring legal applicability."""
import re

RULES = (
    (r"\b(?:excavation|excavating|earthwork|trench(?:ing|es)?|trench cave-in)\b",
     "Civil / Excavation and Trenching", "Excavation and trenching",
     ("Superintendent", "General Foreman", "Foreman", "Equipment Operator", "Laborer"),
     "The work involves excavation hazards that crews can address in utility coordination, trench protection and access planning."),
    (r"\b(?:work[- ]zones?|lane closures?|temporary traffic control|flagging operations)\b",
     "Civil / Work Zone Traffic Control", "Work zone traffic control",
     ("Superintendent", "Foreman", "Traffic Control Crew"),
     "Traffic control crews can use the information to brief workers on traffic exposure, access and changing roadway conditions."),
    (r"\b(?:earthmoving equipment|excavator(?:s)?|bulldozer(?:s)?|skid steer(?:s)?|heavy equipment (?:operation|incident|safety))\b",
     "Civil / Heavy Equipment", "Heavy equipment operation",
     ("Foreman", "Equipment Operator", "Laborer"),
     "Operators and nearby workers can review how the equipment and surrounding work areas affect their exposure."),
    (r"\b(?:crane operators?|mobile crane|tower crane|crane lift(?:ing)?|rigging operations)\b",
     "Civil / Crane and Lifting Operations", "Crane and lifting operations",
     ("Superintendent", "Crane Operator", "Rigger"),
     "Lift teams can use the information when reviewing lift planning, crew coordination and nearby hazards."),
    (r"\b(?:underground (?:electrical|electric|power)(?:\s+(?:lines?|cables?|utilities|work|infrastructure))?|(?:buried|subsurface) (?:electrical|electric|power) (?:lines?|cables?))\b",
     "Electrical / Underground Utilities", "Work near underground electric utilities",
     ("Electrical Foreman", "Electrical Utility Crew"),
     "Electrical crews may need to confirm line locations and coordinate with excavation crews before digging near existing electric utilities."),
    (r"\b(?:operat\w* (?:cranes?|equipment) near (?:live )?overhead|(?:cranes?|excavators?|dump trucks?).{0,60}(?:near|contact|struck).{0,30}overhead power|equipment contact with overhead)\b",
     "Civil / Equipment Near Power Lines", "Equipment operation near overhead utilities",
     ("General Foreman", "Foreman", "Equipment Operator", "Laborer"),
     "Civil crews can use this material to address equipment movement and proximity to overhead electric lines."),
    (r"\b(?:overhead (?:electrical |electric |power )?(?:lines?|linework|conductors?)|overhead powerlines?|transmission line work)\b",
     "Electrical / Overhead Linework", "Work near overhead electric lines",
     ("Electrical Foreman", "Lineworker"),
     "Line crews can use the information when coordinating with nearby operations that may encroach on overhead line clearances."),
    (r"\b(?:electric power (?:work|generation|transmission|distribution)|electrical protective equipment|energized electrical work|arc[- ]flash|substation construction)\b",
     "Electrical / Electrical Safety", "Electrical work and worker protection",
     ("Electrical Foreman", "Electrician"),
     "Electrical crews can use this information to understand how the publication relates to their work and protective equipment."),
    (r"\b(?:crane barge|barge crane|marine lift|barge tow)\b",
     "Marine / Crane and Barge Operations", "Marine lifting and barge transit",
     ("Marine Superintendent", "Crane Operator", "Barge Crew"),
     "Marine crews can use the information when reviewing vessel movements, lift equipment and transit clearances."),
)


def field_applicability(article, source_context=""):
    headline = article["title"]
    evidence = " ".join((headline, article.get("summary") or "", source_context))
    # Financial reporting can mention field operations without describing a field task.
    if re.search(r"\b(?:insurance outlook|insurance marketplace|insurance capacity|insurance facility|insurance coverage|insurance premiums?)\b",
                 headline, re.I):
        return []
    return [
        dict(crew=crew, activity=activity, roles=list(roles), relevance=relevance)
        for pattern, crew, activity, roles, relevance in RULES
        if re.search(pattern, evidence, re.I)
    ]
