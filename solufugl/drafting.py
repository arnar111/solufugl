"""Grounded Icelandic starting drafts, reply handling and the shared delivery checks."""
import hashlib
import json
import re
from datetime import datetime, timedelta, timezone

from .locale_is import Problem, clean, domain, email, fold, host_of, role_address, words
from .records import CLOSED

UTC = timezone.utc  # Atlantic/Reykjavik observes UTC all year.
LINES = {
    "booking":"Ég sá að þið bjóðið upp á bókanir á netinu.",
    "store":"Ég rakst á vefverslunina ykkar þegar ég skoðaði síðuna.",
    "gift":"Ég sá að þið bjóðið upp á gjafabréf.",
    "hiring":"Ég rakst á starfssíðuna ykkar.",
    "events":"Ég sá að þið kynnið þjónustu fyrir hópa á vefnum.",
    "menu":"Ég skoðaði matseðilinn á vefnum hjá ykkur.",
    "quote":"Ég sá að hægt er að óska eftir tilboði á vefnum hjá ykkur.",
    "newsletter":"Ég rakst á póstlistann ykkar þegar ég skoðaði vefinn.",
    "english":"Ég tók eftir að vefurinn ykkar er líka á ensku.",
    "form":"Ég sá að hægt er að senda fyrirspurn á vefnum hjá ykkur.",
}
INTENTS = {
    "unsubscribe":"Afskráning","bounce":"Óafhent","auto":"Sjálfvirkt svar","interested":"Áhugi",
    "no":"Höfnun","question":"Spurning","review":"Þarf yfirferð","meeting":"Fundarbeiðni"
}
OPTOUT = (
    r"\b(?:afskra\w*|utskra\w*|afpontun|haetta askrift|segja upp askrift|unsubscribe\w*|opt out|"
    r"fjarl[aá]g\w* (?:mig|okkur|netfang\w*|thennan|mitt)|"
    r"(?:taktu|takid|taka|taka ma|taktu endilega) (?:mig|okkur|netfang\w*|thennan|mitt) (?:af|ut)|"
    r"(?:ekki|aldrei) (?:hafa |haffa )?samband|hafid ekki samband|"
    r"(?:ekki|aldrei) (?:meiri |fleiri |fa |senda |senda mer |senda okkur )+(?:tolvu)?post\w*|"
    r"(?:haett\w*|vinsamlega haett\w*) (?:ad )?senda|"
    r"engin[nr]? (?:frekari |meiri )?(?:tolvu)?post\w*|ekki a (?:thessum )?lista|"
    r"nei takk|nei thakka ther|nei thakka ykkur|ekki ahug[ia]\w*|no thanks|not interested|"
    r"remove (?:us|me|my|our)|do not (?:contact|email)|don t (?:email|contact)|stop (?:emailing|sending)|"
    r"take me off|delete my data)\b"
)


def strip_quotes(text):
    out = []
    for line in text.splitlines():
        if re.match(r"^\s*(?:>|On .+ wrote:|Þann .+ skrifaði|Frá:|From:|--+\s*(?:Original Message|Upphafleg skilaboð)|_{5,})",line,re.I):
            break
        if line.strip().startswith(FOOTER):
            break
        out.append(line)
    return "\n".join(out).strip()


def classify(text, auto=False, bounce=False):
    body = words(strip_quotes(text))
    if bounce:
        return "bounce"
    if re.search(OPTOUT,body) or body in {"stop","stopp","haetta","nei","takk nei"}:
        return "unsubscribe"
    if auto or re.search(r"\b(out of office|sjalfvirkt svar|automatic reply|i sumarleyfi|fra vinnu|er i frii|i faedingarorlofi)\b",body):
        return "auto"
    if re.search(r"\b(ekkert fyrir okkur|eigum ekki|hofum ekki thorf|ekki ad thessu sinni|ekki fyrir mig)\b",body):
        return "no"
    if re.search(r"\b(fund(?:ur|i|ar|a)?|hittast|boka tima|eiga spjall|taekif[a-z]* til ad raeda|meeting|schedule a call)\b",body):
        return "meeting"
    if "?" in strip_quotes(text) or re.search(r"\b(hvad kostar|hvad er|hvernig|hvenaer|kostnadur|verdskra)\b",body):
        return "question"
    if re.search(r"\b(ja takk|endilega|ahljomar vel|hljomar vel|sendu|sendid|ahugavert|hofum ahuga|hef ahuga|interested|yes please)\b",body):
        return "interested"
    return "review"


FOOTER = "Ef þið viljið ekki fá fleiri erindi má svara þessum pósti með „Nei takk“."


def signature(config):
    return "\n".join(["Bestu kveðjur,",config["sender"],config["company"],config["address"],
                      config["from_email"],"",FOOTER]).strip()


def fit(row, config):
    """Reasons for prioritising a lead. No fabricated probability of purchase."""
    reasons = []
    target = words(config.get("target"))
    for key in ("cat","region","town"):
        v = words(row.get(key))
        if target and v and (v in target or target in v):
            reasons.append(row[key])
    signals = row.get("research",{}).get("signals",[])
    reasons += [s["label"] for s in signals if s["key"] == "term"]
    return list(dict.fromkeys(reasons))


def suggest(row,config,kind,context=None):
    if not config["pitch"] or not config["product"]:
        raise Problem("Lýstu vörunni og ávinningi hennar í Stillingum áður en þú býrð til drög.")
    subject = f"{config['product']} · {row['name']}"[:90]
    why = "Byggt á nafni fyrirtækis og lýsingu seljanda. Skoðaðu vefinn og bættu við samhengi."
    close = config["cta"] or "Má ég senda ykkur stutt dæmi?"
    if kind == "initial":
        signals = row.get("research",{}).get("signals",[])
        hit = next((s for s in signals if s["key"] in LINES),None)
        intro = ""
        if hit:
            intro = LINES[hit["key"]] + " "
            why = f'{hit["label"]} · {hit["url"]}'
        elif row.get("town"):
            why = "Fyrirtæki á sölulista · " + row["town"] + ". Engin fullyrðing um vef eða þörf."
        body = "Góðan dag,\n\n" + intro + config["pitch"] + "\n\n" + close
    elif kind == "followup":
        body = f"Góðan dag,\n\nÉg vildi fylgja eftir erindinu mínu um „{config['product']}“. {close}\n\nEf þetta hentar ekki læt ég hér við sitja."
        subject = "Re: " + context["subject"].removeprefix("Re: ")[:86]
        why = "Ein eftirfylgni. Athugaðu fyrst hvort svar hafi borist í pósthólfið."
    else:
        subject = "Re: " + (context.get("subject") or subject).removeprefix("Re: ")[:86]
        intent = context["intent"]
        if intent == "meeting":
            body = f"Góðan dag,\n\nTakk fyrir svarið. Hvenær myndi henta ykkur að taka stutt spjall um „{config['product']}“?"
        elif intent == "interested":
            body = f"Góðan dag,\n\nTakk fyrir áhugann. {config['pitch']}\n\nHvað skiptir mestu máli fyrir ykkur í þessu sambandi?"
        elif intent == "question":
            body = "Góðan dag,\n\nTakk fyrir spurninguna. Ég ætla að kanna þetta nánar og svara ykkur að því loknu."
        else:
            body = "Góðan dag,\n\nTakk fyrir að svara erindinu."
        why = "Svar við innkomnu erindi. Yfirfarðu spurningar, verð og loforð sérstaklega."
    return {"subject":subject,"body":body,"why":why}


def copy_fields(subject, body):
    if not isinstance(subject,str) or re.search(r"[\r\n]",subject):
        raise Problem("Efnislína á að vera ein lína.")
    out = clean(subject, 90), clean(body, 3000, lines=True)
    if not all(out):
        raise Problem("Bæði efni og meginmál þurfa að fylgja.")
    return out


def fingerprint(draft,row,config):
    parts = [draft[k] for k in ("id","kind","subject","body","lead_id","reply_to")]
    parts.extend(row.get(k) for k in ("name","email","site","proof","kt"))
    parts.extend([signature(config),config["from_email"],config["site"],config["product"],config["pitch"]])
    return hashlib.sha256(json.dumps(parts,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def fresh(iso,days,at):
    try:
        return timedelta(0) <= at - datetime.fromisoformat(iso) <= timedelta(days=days)
    except (ValueError,TypeError):
        return False


def problems(draft,row,config,blocked,at=None):
    at = at or datetime.now(UTC)
    reasons = []
    if blocked or row["stage"] == "blocked":
        reasons.append("Viðtakandi er á bannlista.")
    elif row["stage"] in CLOSED:
        reasons.append("Sölumálinu er lokið eða fundur bókaður.")
    if not all(config[k] for k in ("sender","company","address","from_email","product","pitch")):
        reasons.append("Skráðu nafn sendanda, fyrirtæki, póstfang, netfang, vöru og lýsingu í Stillingum.")
    addr = row.get("email","")
    if not addr:
        reasons.append("Netfang viðtakanda vantar.")
    else:
        if addr == config["from_email"]:
            reasons.append("Viðtakandi og sendandi eru með sama netfang.")
        proof = row.get("proof",{})
        if (proof.get("email") != addr or proof.get("basis") not in {"general","consent","customer"}
                or not fresh(proof.get("at"),90,at)):
            reasons.append("Staðfestu heimild og netfang viðtakanda á fyrirtækjaspjaldinu.")
        elif proof["basis"] == "general" and (not proof.get("url") or not role_address(addr,proof["url"])):
            reasons.append("Staðfestingu á almennu fyrirtækjanetfangi vantar.")
        elif proof["basis"] == "customer" and not proof.get("customer_terms"):
            reasons.append("Staðfestingu á skilyrðum viðskiptasambands vantar.")
        mx = row.get("mx",{})
        if mx.get("email") != addr or mx.get("status") != "mx" or not fresh(mx.get("at"),7,at):
            reasons.append("Athugaðu póstþjón lénsins (MX). Niðurstaða gildir í sjö daga.")
    full = draft["subject"] + "\n" + draft["body"] + "\n" + signature(config)
    if re.search(r"\{.+?\}|\[[^\]\n]*\]|<[^>]+>|\$\w+|(?:^|\s)(?:TODO|XXX)\b",full):
        reasons.append("Fjarlægðu staðgengla og HTML-kóða úr textanum.")
    if len(draft["body"].split()) > 180:
        reasons.append("Styttu meginmálið í mest 180 orð.")
    if re.search(r"(?i)\b(?:click here|smelltu hér|100% tryggt|sem gervigreind|as an ai|guaranteed results|ábyrgjumst árangur)\b",full):
        reasons.append("Breyttu villandi eða óviðeigandi orðalagi.")
    links = re.findall(r"(?:https?://|www\.)[^\s]+",draft["body"],re.I)
    if len(links)>1:
        reasons.append("Hafðu mest einn tengil í meginmáli.")
    if draft["status"] == "approved" and (draft.get("approval") != fingerprint(draft,row,config)
            or not fresh(draft.get("approved_at"),2,at)):
        reasons.append("Samþykki rann út eða forsendur breyttust. Vistaðu drögin og samþykktu aftur.")
    return reasons


def local_hours(at):
    reykjavik = at.astimezone(UTC)
    return reykjavik.weekday() < 5 and 9 <= reykjavik.hour < 16

