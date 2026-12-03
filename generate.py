import base64
import csv
import json
import os
import random
import re
import subprocess
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import arabic_reshaper
import requests
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------
# إعدادات القناة
# ---------------------------------------------------------------
CHANNEL_NAME = "TurkoMostafa"
YOUTUBE_URL = "https://www.youtube.com/@Mostafahoca"
LOGO_PATH = "logo.png"  # اللوجو لازم يكون في المستودع بالاسم ده

KEY = os.environ["GEMINI_API_KEY"]
BASE = "https://generativelanguage.googleapis.com/v1beta"

# كلمات شامية ممنوعة: لو ظهرت يتم إعادة التوليد
SHAMI_WORDS = [
    "شو", "هلق", "هلأ", "هيك", "لسا", "بدي", "بدك", "ليش",
    "منيح", "هاد", "هاي", "هدا", "شلون", "إيش", "قديش", "هون", "هناك شي",
]

PROMPT = """أنت مدرس لغة تركية لطلاب مصريين. اكتب بوست فيسبوك لصفحة "{channel}".
النوع: {type} | الموضوع: {topic}

قواعد اللهجة: عربي بلهجة مصرية صافية (إيه، دلوقتي، عشان، كده، ازاي، عايز، حلو، دي، ده).
ممنوع تماما أي كلمة شامية مثل: شو، هلق، هيك، لسا، بدي، ليش، منيح، هاد.
اكتب التركي بحروفه الصحيحة (ğ ş ı ç ö ü İ).
اكتب سطور ar_lines بالعربي فقط بدون كلمات إنجليزية أو تركية جواها.
راجع النص قبل ما تخرجه وتأكد إن مفيش أخطاء إملائية أو نحوية (مثلا: أوافق مش وافق).

أرجع JSON فقط بهذا الشكل:
{{
 "tr": "الكلمة أو المثل التركي (أو السؤال لو النوع quiz)",
 "ar_lines": ["المعنى بالمصري"],
 "emoji": "إيموجي واحد بسيط فقط يعبر عن المعنى (مثلا 😍 أو 🍽️ أو ☀️)",
 "post": "نص البوست كامل (للـ word والـ idiom فقط، والـ quiz اتركه فاضي)",
 "correct": "للـ quiz فقط: رقم الاختيار الصح (1 أو 2 أو 3)",
 "option_emojis": ["للـ quiz فقط: 3 إيموجي، كل واحد يعبّر عن اختياره"],
 "post_intro": "للـ quiz فقط",
 "post_question": "للـ quiz فقط",
 "answer_text": "للـ quiz فقط"
}}
- لو النوع word أو idiom: البوست فيه جملة جذب، المعنى، طريقة الاستخدام، 3 جمل تركية بترجمتها المصرية، ودعوة لمتابعة قناة يوتيوب {channel} في سطر مستقل ومعاه الرابط {youtube} كامل، وبعده 3 هاشتاجات.
- لو النوع word: دي فقرة «كلمة اليوم» لكلمة تركية واحدة فقط ({topic})؛ لازم tr تكون الكلمة الواحدة دي بس من غير أي كلمات إضافية أو جملة أو مثل، والبوست يقدّمها كـ «كلمة اليوم» (ممنوع تماما تقدّمها على إنها مثل أو تعبير). ar_lines فيها سطر واحد فيه معنى واحد بس (كلمة أو كلمتين) هو أشهر معنى للكلمة، وده اللي هيتكتب على الصورة تحت الكلمة. ممنوع تحط معنيين أو مرادفين، وممنوع (أو) أو (/) أو فاصلة. مثلا: Güzel ← جميل، Nefes ← التنفس، Kitap ← كتاب. وبدون كلمة (معناها) أو (يعني). باقي المعاني والشرح يكونوا جوه نص البوست مش في ar_lines.
- لو النوع idiom: ar_lines فيها سطر واحد قصير جدا (من 2 إلى 6 كلمات فقط) هو المعنى المختصر اللي هيتكتب على الصورة مباشرة بدون كلمة (معناها) أو (يعني) ومن غير ما تحط معنيين. الشرح الأطول يكون جوه نص البوست مش في ar_lines.
- لو النوع quiz: الموضوع {topic} هو العبارة أو الفعل التركي اللي السؤال عنه. tr هو السؤال القصير اللي هيتكتب على الصورة (جملة واحدة، مثلا: ما معنى «Göz atmak»؟). ar_lines فيها 3 اختيارات قصيرة بالعربي من غير أرقام أو حروف قبلها: واحد صح واتنين مضلّلين ومنطقيين (مثلا المعنى الحرفي للكلمات). correct هو رقم الاختيار الصح (1 أو 2 أو 3). option_emojis فيها 3 إيموجي، كل واحد يعبّر عن اختياره. post_intro فيه سطر ترحيب حماسي بإيموجي (مثلا: مساء الفل يا أبطال اللغات! 🙋‍♂️✨) وبعده سطر تشويق (جاهزين لتحدي سريع؟ 🤔). post_question فيه «سؤال اليوم:» وبعده السؤال بالعربي والعبارة التركية بين علامتي تنصيص. answer_text هو شرح الإجابة الصح في سطرين أو تلاتة بالمصري مع جملة تركية مثال وترجمتها (هيتنشر تاني يوم في التعليقات)؛ ادخل في شرح معنى العبارة والمثال فوراً من أول كلمة، وممنوع تماما تكتب «الإجابة الصحيحة هي...» أو تذكر أي ترقيم للاختيارات (لا 1 ولا 2 ولا 3 ولا الأول/التاني/التالت) لأن الكود بيخلط الاختيارات وبيكتب سطر الإجابة الصح فوق لوحده. ما تكتبش post للـ quiz، الكود هو اللي بيركّبه. بدون نجوم أو رموز markdown.
- لو النوع idiom: بعد ما تذكر المثل في البوست اكتب سطر «اقرأوا الجملة دي وخمّنوا الموقف 👇» وتحته جملة تركية واحدة بسيطة بتستخدم المثل نفسه (بنصه التركي) في موقف واضح، من غير ترجمتها في السطر ده. وبعدها المعنى وطريقة الاستخدام ومثالين تانيين بترجمتهم المصرية.
- في كل البوستات استخدم إيموجي مناسبة بشكل معتدل، والتحية حسب النوع: word صباح الفل، idiom أهلا بيكم، quiz مساء الفل.
"""

PREFERRED_MODELS = [
    "gemini-flash-latest",
    "gemini-3.5-flash",
    "gemini-3.6-flash",
    "gemini-flash-lite-latest",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
]
BAD_WORDS = (
    "image", "tts", "live", "audio", "embedding", "robotics", "computer", "omni",
    "transcribe", "customtools", "imagen", "veo", "banana", "aqa",
)
SKIP = {}  # موديلات فشلت فشل دايم في التشغيل ده (404 / كوتا / timeout): ما نكررش المحاولة
_MODELS = None
DEADLINE = time.time() + 600  # حد أقصى 10 دقايق لكل محاولات Gemini في التشغيل الواحد


# ---------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------
def model_candidates():
    """كل موديل متاح على المفتاح بترتيب: المفضّلة، بعدها باقي Flash/Lite، بعدها Gemma، بعدها Pro."""
    global _MODELS
    if _MODELS is None:
        r = requests.get(
            f"{BASE}/models",
            headers={"x-goog-api-key": KEY},
            params={"pageSize": 200},
            timeout=60,
        )
        r.raise_for_status()
        names = [
            m["name"].replace("models/", "")
            for m in r.json().get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", [])
        ]
        names = [n for n in names if not any(b in n for b in BAD_WORDS)]
        cands = [m for m in PREFERRED_MODELS if m in names]

        def rank(n):
            group = 0 if ("flash" in n or "lite" in n) else 1 if "gemma" in n else 2
            return (group, "preview" in n, n)

        cands += sorted((n for n in names if n not in cands), key=rank)
        if not cands:
            raise RuntimeError("No suitable Gemini model for this API key")
        print("Models to try:", cands)
        _MODELS = cands
    return [m for m in _MODELS if m not in SKIP]


def extract_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except ValueError:
        a, b = text.find("{"), text.rfind("}")
        if a != -1 and b > a:
            return json.loads(text[a : b + 1])
        raise


def call_gemini(model, prompt):
    """أي فشل يرمي خطأ بسرعة عشان ننتقل للموديل اللي بعده. Gemma بتشتغل من غير JSON mode."""
    use_json = "gemma" not in model
    last_err = None
    for attempt in range(3):
        body = {"contents": [{"parts": [{"text": prompt}]}]}
        if use_json:
            body["generationConfig"] = {"responseMimeType": "application/json"}
        try:
            r = requests.post(
                f"{BASE}/models/{model}:generateContent",
                headers={"x-goog-api-key": KEY},
                json=body,
                timeout=60,
            )
        except requests.exceptions.Timeout:
            print(f"  {model}: timeout")
            SKIP[model] = "timeout"
            raise RuntimeError("timeout")
        except requests.exceptions.RequestException as e:
            raise RuntimeError(type(e).__name__)
        if r.status_code == 404:
            SKIP[model] = "404"
            raise RuntimeError("404 model not found")
        if r.status_code == 429:
            SKIP[model] = "429"
            raise RuntimeError("HTTP 429 (quota / rate limit)")
        if r.status_code == 400 and use_json:
            use_json = False
            last_err = "HTTP 400"
            print(f"  {model}: 400, retrying without JSON mode")
            continue
        if r.status_code in (500, 503):
            last_err = f"HTTP {r.status_code}"
            if attempt == 0:
                print(f"  {model}: {r.status_code}, retrying once in 10s")
                time.sleep(10)
                continue
            raise RuntimeError(last_err)
        r.raise_for_status()
        try:
            parts = r.json()["candidates"][0]["content"]["parts"]
            return extract_json("".join(p.get("text", "") for p in parts))
        except (KeyError, IndexError, ValueError) as e:
            last_err = f"bad response: {e}"
            print(f"  {model}: {last_err}")
    raise RuntimeError(last_err or "unknown error")


def generate_with_fallback(prompt):
    errors = []
    for model in model_candidates():
        if time.time() > DEADLINE:
            errors.append("time budget exceeded")
            break
        print("Trying:", model)
        try:
            data = call_gemini(model, prompt)
            print("Success with:", model)
            return model, data
        except Exception as e:
            print("Failed:", model, "->", e)
            errors.append(f"{model}: {e}")
    raise RuntimeError("All models failed:\n" + "\n".join(errors))


def has_shami(data):
    parts = [data.get("tr"), data.get("post"), data.get("answer_text")] + list(data.get("ar_lines") or [])
    blob = " ".join(str(p) for p in parts if p)
    found = []
    for w in SHAMI_WORDS:
        if re.search(rf"(?<![\u0600-\u06FF]){re.escape(w)}(?![\u0600-\u06FF])", blob):
            found.append(w)
    return found


QUIZ_CTA = (
    "اكتبوا إجاباتكم في الكومنتات وخلينا نشوف مين المركّز النهاردة! 👇🔥\n"
    "والإجابة الصحيحة هتنزل بكرة في التعليقات."
)
QUIZ_HASHTAGS = "#تعلم_التركية #التركية_بالمصري #TurkoMostafa"
KEYCAPS = ["1️⃣", "2️⃣", "3️⃣"]


OPT_NUM_RE = re.compile(r"(رقم|الاختيار|اختيار|الخيار|خيار)\s*\(?\s*([123١٢٣])\s*\)?(?![0-9٠-٩])")
OPT_KEYCAP_RE = re.compile(r"1️⃣|2️⃣|3️⃣")
OPT_ORD_RE = re.compile(
    r"(الاختيار|الخيار|الإجابة|الاجابة)\s+"
    r"(الأول|الاول|الأولى|الاولى|الثاني|التاني|الثانية|التانية|الثالث|التالت|الثالثة|التالتة)"
    r"(?![\u0600-\u06FF])"
)
_DIGIT_IDX = {"1": 0, "2": 1, "3": 2, "١": 0, "٢": 1, "٣": 2}
_ORD_IDX = {
    "الأول": (0, False), "الاول": (0, False), "الأولى": (0, True), "الاولى": (0, True),
    "الثاني": (1, False), "التاني": (1, False), "الثانية": (1, True), "التانية": (1, True),
    "الثالث": (2, False), "التالت": (2, False), "الثالثة": (2, True), "التالتة": (2, True),
}
_ORD_M = ("الأول", "التاني", "التالت")
_ORD_F = ("الأولى", "التانية", "التالتة")

LEAD_BECAUSE_RE = re.compile(
    r"^\s*(?:(?:صح|برافو|عاش)[^.\n!؟]*?[.!؟،,\s]+[^\w\n]*)?"
    r"(?:الإجابة|الاجابة|الاختيار|الخيار)(?:\s+(?:الصح(?:يحة)?|الصحيح))?\s*"
    r"(?:هي|هو|[:：])\s*[^.\n!؟]{1,90}?[،,\s]+(?:وده\s+)?(?:لأنّ?|لانّ?|عشان|علشان)\s+",
)
LEAD_COMMA_RE = re.compile(
    r"^\s*(?:(?:صح|برافو|عاش)[^.\n!؟]*?[.!؟،,\s]+[^\w\n]*)?"
    r"(?:الإجابة|الاجابة|الاختيار|الخيار)(?:\s+(?:الصح(?:يحة)?|الصحيح))?\s*"
    r"(?:هي|هو|[:：])\s*[^،,\n.!؟]{1,70}?[،,]\s*و?"
    r"(?=(?:معناها|معناه|يعني|بتعني|بنستخدم|تعبير|العبارة|الكلمة|الفعل)\b)",
)
LEAD_ANSWER_RE = re.compile(
    r"^\s*(?:(?:صح|برافو|عاش)[^.\n!؟]*?[.!؟،,\s]+[^\w\n]*)?"
    r"(?:الإجابة|الاجابة|الاختيار|الخيار)(?:\s+(?:الصح(?:يحة)?|الصحيح))?\s*"
    r"(?:هي|هو|[:：])\s*(?![^.\n!؟]*\b(?:لأنّ?|لانّ?|عشان|علشان|معناها|معناه|يعني|بنستخدم))[^.\n!؟]{1,100}"
    r"(?:[.!؟]+[^\w\n]*\s*|\n+\s*)",
)


def remap_option_nums(text, perm):
    """لو Gemini كتب رقم اختيار جوه الشرح رغم التحذير، نعدّله يطابق مكانه الجديد بعد الخلط."""
    if not text or perm == [0, 1, 2]:
        return text
    text = OPT_NUM_RE.sub(lambda m: f"{m.group(1)} {perm.index(_DIGIT_IDX[m.group(2)]) + 1}", text)
    text = OPT_KEYCAP_RE.sub(lambda m: KEYCAPS[perm.index(KEYCAPS.index(m.group(0)))], text)
    text = OPT_ORD_RE.sub(
        lambda m: f"{m.group(1)} {(_ORD_F if _ORD_IDX[m.group(2)][1] else _ORD_M)[perm.index(_ORD_IDX[m.group(2)][0])]}",
        text,
    )
    return text


def clean_answer_text(text, perm):
    """يمسح جملة «الإجابة الصحيحة هي الاختيار...» المكررة من أول الشرح، ويعدّل أي ترقيم باقي بعد الخلط."""
    text = str(text or "").strip()
    if not text:
        return ""
    for rx in (LEAD_BECAUSE_RE, LEAD_COMMA_RE, LEAD_ANSWER_RE):
        m = rx.match(text)
        if m:
            rest = text[m.end() :].strip()
            if len(rest) >= 15:
                text = rest
                break
    return remap_option_nums(text, perm)


def finalize_quiz(data):
    """يركّب بوست الكويز بنفسه: يخلط الاختيارات عشان الإجابة الصح مكانها يتغير، ويجهّز تعليق الإجابة."""
    opts = [str(o).strip() for o in data["ar_lines"][:3]]
    if len(opts) < 3:
        raise ValueError("Quiz needs 3 options")
    emojis = [str(e).strip() for e in (data.get("option_emojis") or [])][:3]
    emojis += [""] * (3 - len(emojis))
    try:
        correct = int(str(data.get("correct", 1)).strip()) - 1
    except ValueError:
        correct = 0
    if not 0 <= correct < 3:
        correct = 0

    perm = [0, 1, 2]
    random.shuffle(perm)
    opts = [opts[i] for i in perm]
    emojis = [emojis[i] for i in perm]
    correct = perm.index(correct)
    data["ar_lines"] = opts

    intro = str(data.get("post_intro") or "مساء الفل يا أبطال اللغات! 🙋‍♂️✨\n\nجاهزين لتحدي سريع؟ 🤔").strip()
    question = str(data.get("post_question") or f"سؤال اليوم: {data['tr']}").strip()
    lines = [f"{KEYCAPS[i]} {opts[i]} {emojis[i]}".rstrip() for i in range(3)]
    follow = f"ولمتابعة الدروس الكاملة شرفونا على قناة يوتيوب {CHANNEL_NAME}:\n{YOUTUBE_URL}"
    data["post"] = "\n\n".join([intro, question, "\n".join(lines), QUIZ_CTA, follow, QUIZ_HASHTAGS])

    data["answer"] = f"{correct + 1}) {opts[correct]}"
    extra = clean_answer_text(data.get("answer_text"), perm)
    data["answer_text"] = extra
    data["answer_comment"] = (
        f"✅ الإجابة الصحيحة: {KEYCAPS[correct]} {opts[correct]} {emojis[correct]}".rstrip()
        + (f"\n\n{extra}" if extra else "")
        + f"\n\nشكرًا لكل اللي شارك! 👏 تحديات جديدة كل يوم على قناتنا: {YOUTUBE_URL}"
    )


def ensure_youtube(post):
    """يضمن إن رابط اليوتيوب موجود في البوست، ويحطه قبل سطر الهاشتاجات لو ناقص."""
    if YOUTUBE_URL in post:
        return post
    follow = f"ولمتابعة الدروس الكاملة شرفونا على قناة يوتيوب {CHANNEL_NAME}:\n{YOUTUBE_URL}"
    lines = post.rstrip().split("\n")
    if lines and lines[-1].strip().startswith("#"):
        return "\n".join(lines[:-1]).rstrip() + "\n\n" + follow + "\n\n" + lines[-1]
    return post.rstrip() + "\n\n" + follow


MEANING_SPLIT = re.compile(r"\s+(?:أو|او)\s+|\s*[/،,؛;|]\s*|\s+-\s+")
TR_WORD_RE = re.compile(r"^[A-Za-zÇĞİÖŞÜçğıöşüÂÎÛâîû]{2,25}$")
IDIOM_IN_WORD_RE = re.compile(r"مثل\s+تركي|المثل\s+ده|التعبير\s+ده")


def clean_word_topic(raw):
    """يستخرج كلمة تركية واحدة فقط لـ «كلمة اليوم»، أو يرجّع '' لو كانت مثل/تعبير من أكتر من كلمة."""
    s = str(raw or "").strip()
    m = re.search(r"الكلمة\s*[:：]\s*([^|،,\n]+)", s)
    if m:
        s = m.group(1).strip()
    s = re.sub(r"^\s*\d+\s*[.)\-:]\s*", "", s)
    s = re.split(r"\s*(?:[=|/]| - | – | — |\()\s*", s)[0].strip()
    s = s.strip(" \t\"'«»“”‘’.,!?;:؟،")
    return s if TR_WORD_RE.match(s) else ""


def single_meaning(text):
    """'نفس أو هواء للتنفس' -> 'نفس'  /  'جميل / حلو' -> 'جميل'"""
    parts = [p.strip() for p in MEANING_SPLIT.split(str(text).strip()) if p.strip()]
    return parts[0] if parts else str(text).strip()


def normalize(kind, data):
    # Gemini ساعات بيرجّع null في الحقول اللي مش للنوع ده (زي answer_text في المثل)
    for k, v in list(data.items()):
        if v is None:
            data[k] = ""
    if isinstance(data.get("ar_lines"), str):
        data["ar_lines"] = [data["ar_lines"]]
    for k in ("tr", "ar_lines"):
        if not data.get(k):
            raise ValueError(f"Missing key in response: {k}")
    data["ar_lines"] = [str(x) for x in data["ar_lines"] if x]
    if kind == "word":
        w = clean_word_topic(data["tr"])
        if w:
            data["tr"] = w
        if data["ar_lines"]:
            # الصورة تعرض معنى واحد بس تحت الكلمة
            data["ar_lines"] = [single_meaning(data["ar_lines"][0])]
    if kind == "quiz":
        finalize_quiz(data)
    elif not data.get("post"):
        raise ValueError("Missing key in response: post")
    else:
        data["post"] = ensure_youtube(data["post"])
    return data


def word_issue(row, data):
    if row["type"] != "word":
        return ""
    if not clean_word_topic(data.get("tr", "")):
        return f"الحقل tr لازم يكون الكلمة الواحدة «{row['topic']}» فقط من غير أي جمل أو أمثال."
    if IDIOM_IN_WORD_RE.search(data.get("post") or ""):
        return f"البوست لازم يقدّم «{row['topic']}» كـ «كلمة اليوم» وممنوع وصفها بمثل أو تعبير."
    return ""


def ask_gemini(row):
    prompt = PROMPT.format(channel=CHANNEL_NAME, youtube=YOUTUBE_URL, **row)
    _, data = generate_with_fallback(prompt)
    data = normalize(row["type"], data)
    for attempt in range(2):
        bad = has_shami(data)
        w_err = word_issue(row, data)
        if not bad and not w_err:
            return data
        notes = []
        if bad:
            print("Shami words found, regenerating:", bad)
            notes.append(f"النص السابق فيه كلمات شامية ({', '.join(bad)}). أعد الكتابة بمصري صافي بدونها.")
        if w_err:
            print("Word validation failed, regenerating:", w_err)
            notes.append(w_err)
        retry = prompt + "\nتحذير: " + " ".join(notes)
        try:
            _, fresh = generate_with_fallback(retry)
            data = normalize(row["type"], fresh)
        except Exception as e:
            print("Regeneration failed:", e)
            break
    bad = has_shami(data)
    w_err = word_issue(row, data)
    if bad or w_err:
        # مش هننشر على الفيس لوحده: يوصلك على تليجرام للمراجعة بس
        print("WARNING: Post needs manual review:", bad or w_err)
        if row["type"] == "word" and not clean_word_topic(data.get("tr", "")):
            data["tr"] = clean_word_topic(row["topic"]) or data["tr"]
        data["needs_review"] = True
    return data


# ---------------------------------------------------------------
# الصورة: أدوات النص (عربي + تركي في نفس السطر)
# ---------------------------------------------------------------
W, H = 1080, 1350
AR_RE = re.compile(r"[\u0600-\u06FF]")


def is_ar(tok):
    return bool(AR_RE.search(tok))


@lru_cache(maxsize=None)
def font(arabic, size):
    q = "Noto Sans Arabic:bold" if arabic else "Noto Sans:bold"
    path = subprocess.check_output(["fc-match", "-f", "%{file}", q]).decode()
    if arabic:
        # BASIC يمنع Pillow من عمل ترتيب RTL تاني (الكود بيعمله بـ bidi)
        return ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.BASIC)
    return ImageFont.truetype(path, size)


ARABIC_CHARS = re.compile(r"[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")


def ar(text):
    return get_display(arabic_reshaper.reshape(text))


def visual_runs(text):
    """
    يحوّل سطر (عربي/تركي مختلط) للترتيب البصري من الشمال لليمين، ويقسمه لقطع:
    القطع العربي بالخط العربي وأي حاجة تانية (تركي، أقواس، أرقام، علامات) بالخط اللاتيني.
    الترتيب بتتولاه مكتبة bidi على السطر كله، فعبارة زي Göz atmak تفضل بترتيبها الصح.
    """
    if AR_RE.search(text):
        shaped = arabic_reshaper.reshape(text)
        try:
            vis = get_display(shaped, base_dir="R")
        except TypeError:
            vis = get_display(shaped)
    else:
        vis = text
    runs = []
    for ch in vis:
        if ch.isspace() and runs:
            runs[-1][0] += ch
            continue
        a = bool(ARABIC_CHARS.match(ch))
        if runs and runs[-1][1] == a:
            runs[-1][0] += ch
        else:
            runs.append([ch, a])
    return [(s, a) for s, a in runs]


def line_w(d, toks, size):
    return sum(d.textlength(s, font=font(a, size)) for s, a in visual_runs(" ".join(toks)))


def wrap_mixed(d, text, size, maxw):
    """يقسم النص لأسطر. كل سطر قايمة كلمات بالترتيب المنطقي."""
    lines, cur = [], []
    for w in text.split():
        trial = cur + [w]
        if cur and line_w(d, trial, size) > maxw:
            lines.append(cur)
            cur = [w]
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def draw_line(d, toks, size, cx, baseline, fill):
    """يرسم سطر متوسّط بالترتيب البصري الصح (عربي من اليمين لليسار، والتركي من الشمال لليمين)."""
    runs = visual_runs(" ".join(toks))
    x = cx - sum(d.textlength(s, font=font(a, size)) for s, a in runs) / 2
    for s, a in runs:
        f = font(a, size)
        d.text((x, baseline), s, font=f, fill=fill, anchor="ls")
        x += d.textlength(s, font=f)


LETTERS = ["1", "2", "3", "4"]
OPT_RE = re.compile(r"^\s*([^\s()\-.:]{1,2})\s*[)\-.:]\s*(.+)$")


def parse_options(items):
    """'أ) شكر' -> ('أ', 'شكر'). لو مفيش حرف بيحط أ ب ج تلقائي."""
    out = []
    for i, o in enumerate(items):
        m = OPT_RE.match(o)
        out.append((m.group(1), m.group(2).strip()) if m else (LETTERS[i], o.strip()))
    return out


def tr_cap(s):
    """أول حرف كبير بقواعد التركي: i -> İ و ı -> I."""
    s = s.strip()
    if not s:
        return s
    first = {"i": "İ", "ı": "I"}.get(s[0], s[0].upper())
    return first + s[1:]


def fit_lines(d, text, sizes, maxw, maxlines):
    for s in sizes:
        lines = wrap_mixed(d, text, s, maxw)
        if len(lines) <= maxlines:
            return s, lines
    s = sizes[-1]
    return s, wrap_mixed(d, text, s, maxw)


# ---------------------------------------------------------------
# الصورة: عناصر التصميم
# ---------------------------------------------------------------
THEMES = {
    "word": {
        "bg": ((236, 32, 52), (140, 6, 38)),
        "accent": (214, 25, 55),
        "tint": (255, 236, 238),
        "label": "كلمة اليوم",
    },
    "idiom": {
        "bg": ((12, 128, 128), (6, 52, 72)),
        "accent": (8, 122, 120),
        "tint": (228, 247, 246),
        "label": "مثل تركي",
    },
    "quiz": {
        "bg": ((118, 66, 236), (46, 20, 128)),
        "accent": (110, 58, 220),
        "tint": (241, 236, 255),
        "label": "سؤال اليوم",
    },
}
INK = (26, 30, 62)
GOLD = (255, 196, 40)


def gradient(top, bot):
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * k) for i in range(3)) + (255,))
    return img


def soft_shadow(base, box, radius, blur=26, offset=(0, 22), alpha=110):
    sh = Image.new("RGBA", base.size, (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(sh).rounded_rectangle(
        (x0 + offset[0], y0 + offset[1], x1 + offset[0], y1 + offset[1]),
        radius=radius,
        fill=(0, 0, 0, alpha),
    )
    base.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))


def paste_shape(base, mask, xy, alpha):
    m = mask.point(lambda v: v * alpha // 255)
    tile = Image.new("RGBA", mask.size, (255, 255, 255, 0))
    tile.putalpha(m)
    base.alpha_composite(tile, xy)


def crescent_star(base, x, y, alpha=70):
    import math

    s = 200
    m = Image.new("L", (s * 2, s), 0)
    md = ImageDraw.Draw(m)
    md.ellipse((0, 0, s, s), fill=255)
    md.ellipse((s * 0.26, -s * 0.04, s * 1.12, s * 0.96), fill=0)
    cx, cy, ro = s * 1.22, s * 0.5, s * 0.17
    pts = []
    for i in range(10):
        r = ro if i % 2 == 0 else ro * 0.4
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    md.polygon(pts, fill=255)
    paste_shape(base, m, (x, y), alpha)


def decorate(base):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.ellipse((-260, -260, 420, 420), fill=(255, 255, 255, 26))
    ld.ellipse((700, 560, 1400, 1260), fill=(255, 255, 255, 22))
    for i in range(6):
        for j in range(4):
            x, y = 850 + i * 36, 70 + j * 36
            ld.ellipse((x, y, x + 9, y + 9), fill=(255, 255, 255, 90))
    base.alpha_composite(layer)
    crescent_star(base, 60, 60, alpha=70)


def render_emoji(ch, target):
    """يرسم الإيموجي كصورة ملونة. لو مفيش خط إيموجي يتخطى بهدوء."""
    try:
        path = subprocess.check_output(["fc-match", "-f", "%{file}", "Noto Color Emoji"]).decode()
        if "Emoji" not in path or not ch.strip():
            return None
        f = ImageFont.truetype(path, 109)
        tile = Image.new("RGBA", (220, 220), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((20, 20), ch.strip(), font=f, embedded_color=True)
        bb = tile.getbbox()
        if not bb:
            return None
        tile = tile.crop(bb)
        k = target / max(tile.size)
        return tile.resize((max(1, int(tile.width * k)), max(1, int(tile.height * k))), Image.LANCZOS)
    except Exception as e:
        print("emoji skipped:", e)
        return None


def load_logo():
    if not os.path.exists(LOGO_PATH):
        print("WARNING: logo.png not found in repo root")
        return None
    lg = Image.open(LOGO_PATH).convert("RGBA")
    bb = lg.getchannel("A").point(lambda v: 255 if v > 90 else 0).getbbox()
    return lg.crop(bb) if bb else lg


def footer(base, d):
    top = 1015
    soft_shadow(base, (0, top, W, H + 80), 70, blur=22, offset=(0, -8), alpha=70)
    d.rounded_rectangle((0, top, W, H + 80), radius=70, fill=(255, 255, 255, 255))
    lg = load_logo()
    if lg is None:
        d.text((W / 2, top + 150), CHANNEL_NAME, font=font(False, 70), fill=INK, anchor="mm")
        return
    k = min(285 / lg.height, (W - 200) / lg.width)
    lg = lg.resize((int(lg.width * k), int(lg.height * k)), Image.LANCZOS)
    base.alpha_composite(lg, ((W - lg.width) // 2, top + (H - top - lg.height) // 2 - 4))


# ---------------------------------------------------------------
# الصورة: التصميم الكامل
# ---------------------------------------------------------------
def make_image(row_type, data, path):
    th = THEMES.get(row_type, THEMES["word"])
    base = gradient(*th["bg"])
    decorate(base)
    d = ImageDraw.Draw(base)

    # شارة النوع
    lbl = th["label"].split()
    lw = line_w(d, lbl, 44)
    box = ((W - lw) / 2 - 50, 62, (W + lw) / 2 + 50, 148)
    soft_shadow(base, box, 43, blur=14, offset=(0, 8), alpha=80)
    d.rounded_rectangle(box, radius=43, fill=(255, 255, 255, 255))
    draw_line(d, lbl, 44, W / 2, 118, th["accent"])

    is_quiz = row_type == "quiz"
    emoji_img = None if is_quiz else render_emoji(data.get("emoji", ""), 150)

    # الكارت الأبيض
    card_top = 330 if emoji_img else 210
    card = (70, card_top, W - 70, 960)
    soft_shadow(base, card, 60, blur=30, offset=(0, 26), alpha=115)
    d.rounded_rectangle(card, radius=60, fill=(255, 255, 255, 255))

    if emoji_img:
        cx, cy, r = W // 2, 290, 125
        soft_shadow(base, (cx - r, cy - r, cx + r, cy + r), r, blur=16, offset=(0, 12), alpha=90)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=th["tint"], outline=(255, 255, 255, 255), width=10)
        base.alpha_composite(emoji_img, (cx - emoji_img.width // 2, cy - emoji_img.height // 2))
        y0 = card_top + 150
    else:
        y0 = card_top + 40
    y1 = card[3] - 40
    cx = W / 2

    if not is_quiz:
        # كلمة / مثل: نصغّر الخط لحد ما كله يدخل جوه الكارت
        max_tr_lines = 3 if row_type == "idiom" else 2
        tr_text = data["tr"] if is_ar(data["tr"]) else tr_cap(data["tr"])
        ar_text = " ".join(data["ar_lines"])
        avail = y1 - y0
        for tr_size in range(130, 47, -6):
            tr_lines = wrap_mixed(d, tr_text, tr_size, 820)
            if len(tr_lines) > max_tr_lines:
                continue
            ar_size, ar_lines = fit_lines(d, ar_text, list(range(76, 39, -4)), 820, 3)
            tr_h = len(tr_lines) * tr_size * 1.25
            ar_h = len(ar_lines) * ar_size * 1.55
            total = tr_h + 30 + 8 + 38 + ar_h
            if total <= avail:
                break
        y = y0 + (avail - total) / 2
        for ln in tr_lines:
            draw_line(d, ln, tr_size, cx, y + tr_size * 0.95, INK)
            y += tr_size * 1.25
        y += 30
        d.rounded_rectangle((cx - 70, y, cx + 70, y + 8), radius=4, fill=GOLD)
        y += 8 + 38
        for ln in ar_lines:
            draw_line(d, ln, ar_size, cx, y + ar_size * 1.05, th["accent"])
            y += ar_size * 1.55
    else:
        # سؤال تفاعلي
        q_size, q_lines = fit_lines(d, data["tr"], list(range(72, 51, -4)), 820, 1)
        if len(q_lines) > 1:
            q_size, q_lines = fit_lines(d, data["tr"], list(range(72, 43, -4)), 820, 3)
        q_h = len(q_lines) * q_size * 1.45
        row_h, gap = 120, 22
        opts = parse_options(data["ar_lines"][:3])
        total = q_h + 40 + len(opts) * row_h + (len(opts) - 1) * gap
        y = y0 + (y1 - y0 - total) / 2
        for ln in q_lines:
            draw_line(d, ln, q_size, cx, y + q_size * 1.0, INK)
            y += q_size * 1.45
        y += 40
        for letter, text in opts:
            d.rounded_rectangle((110, y, W - 110, y + row_h), radius=36, fill=th["tint"], outline=th["accent"], width=3)
            bx, by = W - 110 - 70, y + row_h / 2
            d.ellipse((bx - 44, by - 44, bx + 44, by + 44), fill=th["accent"])
            draw_line(d, [letter], 48, bx, by + 17, (255, 255, 255))
            left, right = 150, W - 110 - 130
            size = 54
            toks = text.split()
            while line_w(d, toks, size) > (right - left) and size > 32:
                size -= 4
            draw_line(d, toks, size, (left + right) / 2, y + row_h / 2 + size * 0.34, INK)
            y += row_h + gap

    footer(base, d)
    base.convert("RGB").save(path, quality=95)


# ---------------------------------------------------------------
# تليجرام (اختياري: لو مفيش Token بيتخطى بهدوء)
# ---------------------------------------------------------------
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TG_CHAT = os.environ.get("TELEGRAM_CHAT_ID", "")


def send_telegram(row, data, image_path):
    if not TG_TOKEN:
        print("Telegram: no token, skipped")
        return
    try:
        api = f"https://api.telegram.org/bot{TG_TOKEN}"
        chat = TG_CHAT
        discovered = False
        if not chat:
            r = requests.get(f"{api}/getUpdates", timeout=30)
            r.raise_for_status()
            chats = [u["message"]["chat"]["id"] for u in r.json().get("result", []) if "message" in u]
            if not chats:
                print("Telegram: no chat found. Send any message to the bot, then run again.")
                return
            chat = chats[-1]
            discovered = True
        with open(image_path, "rb") as f:
            requests.post(
                f"{api}/sendPhoto",
                data={"chat_id": chat, "caption": f"✅ جاهز للنشر\nالنوع: {row['type']} | {row['topic']}" + (f"\n🔑 الإجابة (لك فقط): {data['answer']}" if data.get("answer") else "") + (
                    "\n⚠️ محتاج مراجعة: كلمات شامية محتملة، ما اتنشرش على الفيس." if data.get("needs_review") else ""
                )},
                files={"photo": f},
                timeout=60,
            ).raise_for_status()
        requests.post(
            f"{api}/sendMessage",
            data={"chat_id": chat, "text": data["post"][:4000]},
            timeout=30,
        ).raise_for_status()
        if discovered:
            hint = f"🔧 رقم المحادثة: {chat}\nضيفه في GitHub Secret باسم TELEGRAM_CHAT_ID عشان التشغيل التلقائي يشتغل من غير ما تبعت hi."
            requests.post(f"{api}/sendMessage", data={"chat_id": chat, "text": hint}, timeout=30).raise_for_status()
        print("Telegram: sent")
    except Exception as e:
        print("Telegram failed:", type(e).__name__)


def tg_chat_id():
    """رقم المحادثة: من الـ Secret، ولو مش موجود من آخر رسالة اتبعتت للبوت."""
    if TG_CHAT:
        return TG_CHAT
    r = requests.get(f"https://api.telegram.org/bot{TG_TOKEN}/getUpdates", timeout=30)
    r.raise_for_status()
    ids = [u["message"]["chat"]["id"] for u in r.json().get("result", []) if "message" in u]
    return ids[-1] if ids else None


# ---------------------------------------------------------------
# حزمة إنستجرام على تليجرام (من غير ما إنستجرام يتربط بالصفحة)
# ---------------------------------------------------------------
IG_PACK = os.environ.get("IG_PACK", "1") != "0"
URL_RE = re.compile(r"https?://\S+")


def ig_clean(text):
    """كابشن إنستجرام: الروابط مش بتشتغل فيه، فبنشيلها ونكتب «الرابط في البايو» بدالها من غير ما نخسر الكلام."""
    bio = "، الرابط في البايو 👆"
    out = []
    for ln in text.split("\n"):
        if URL_RE.search(ln):
            rest = URL_RE.sub("", ln).strip()
            if not rest:  # الرابط كان لوحده في سطر: نكمّل بيه السطر اللي قبله لو كان بينتهي بنقطتين
                if out and out[-1].rstrip().endswith((":", "：")):
                    out[-1] = out[-1].rstrip().rstrip(":：").rstrip() + bio
                continue
            ln = rest.rstrip(":：").rstrip() + bio if rest.endswith((":", "：")) else rest
        out.append(ln)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()[:2200]


def send_ig_pack(row, data, image_path):
    """بيبعتلك على تليجرام صورة JPEG وكابشن جاهزين لإنستجرام، عشان تنزلهم بإيدك أو تجدولهم من التطبيق."""
    if not TG_TOKEN or not IG_PACK:
        return
    try:
        api = f"https://api.telegram.org/bot{TG_TOKEN}"
        chat = tg_chat_id()
        if not chat:
            return
        jpg = os.path.join(os.path.dirname(image_path) or ".", "post_ig.jpg")
        Image.open(image_path).convert("RGB").save(jpg, "JPEG", quality=95)
        caption = ig_clean(data["post"])
        head = "📸 إنستجرام (انسخ الكابشن واحفظ الصورة):\n\n"
        with open(jpg, "rb") as f:
            if len(head + caption) <= 1000:
                requests.post(f"{api}/sendPhoto", data={"chat_id": chat, "caption": head + caption},
                              files={"photo": f}, timeout=60).raise_for_status()
            else:
                requests.post(f"{api}/sendPhoto", data={"chat_id": chat, "caption": "📸 صورة إنستجرام"},
                              files={"photo": f}, timeout=60).raise_for_status()
                requests.post(f"{api}/sendMessage", data={"chat_id": chat, "text": (head + caption)[:4000]},
                              timeout=30).raise_for_status()
        if data.get("answer_comment"):
            requests.post(
                f"{api}/sendMessage",
                data={"chat_id": chat, "text": "✅ تعليق الإجابة لإنستجرام (انزله تاني يوم):\n\n" + ig_clean(data["answer_comment"])},
                timeout=30,
            ).raise_for_status()
        print("IG pack: sent")
    except Exception as e:
        print("IG pack failed:", type(e).__name__)


# ---------------------------------------------------------------
# Make.com: النشر على صفحة الفيس (اختياري: لو مفيش رابط بيتخطى بهدوء)
# ---------------------------------------------------------------
MAKE_URL = os.environ.get("MAKE_WEBHOOK_URL", "")


def send_to_make(row, data, image_path):
    if not MAKE_URL:
        print("Make: no webhook URL, skipped")
        return
    try:
        with open(image_path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        payload = {
            "type": row["type"],
            "topic": row["topic"],
            "message": data["post"],
            "answer": data.get("answer", ""),
            "answer_comment": data.get("answer_comment", ""),
            "image_base64": b64,
            "filename": f"{row['type']}.png",
        }
        r = requests.post(MAKE_URL, json=payload, timeout=60)
        r.raise_for_status()
        print("Make: sent", r.status_code)
    except Exception as e:
        print("Make failed:", type(e).__name__)


# ---------------------------------------------------------------
# التشغيل
# ---------------------------------------------------------------
TYPES = ("word", "idiom", "quiz")
STATE_FILE = "state.json"
IS_SCHEDULED = os.environ.get("IS_SCHEDULED", "").strip().lower() == "true"


def type_from_schedule(s):
    """نوع البوست من توقيت الـ cron (UTC): الصبح كلمة، العصر مثل، بالليل سؤال."""
    try:
        hour = int(s.split()[1])
    except (IndexError, ValueError):
        return ""
    return "word" if hour < 12 else "idiom" if hour < 18 else "quiz"


WANTED = (
    type_from_schedule(os.environ.get("SCHEDULE", "")) or os.environ.get("POST_TYPE", "")
).strip().lower()


MAX_LATE_MIN = 90  # تشغيل مجدول من GitHub اتأخر أكتر من كده يتخطى نفسه


def lateness_minutes(schedule):
    """كام دقيقة اتأخر التشغيل المجدول عن ميعاد الـ cron بتاعه (UTC). التشغيل اليدوي/الخارجي = 0."""
    try:
        parts = schedule.split()
        minute, hour = int(parts[0]), int(parts[1])
    except (IndexError, ValueError):
        return 0
    now = datetime.now(timezone.utc)
    slot = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if slot > now:
        slot -= timedelta(days=1)
    return (now - slot).total_seconds() / 60


def today_cairo():
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("Africa/Cairo")).strftime("%Y-%m-%d")
    except Exception:
        return datetime.now(timezone(timedelta(hours=2))).strftime("%Y-%m-%d")


def load_state():
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

TOPIC_SPECS = {
    "word": (
        "كلمة تركية واحدة فقط شائعة ومفيدة في الحياة اليومية (اسم أو صفة أو ظرف أو فعل بسيط من كلمة واحدة "
        "بحروفها التركية الصحيحة، مثل: Sabır، Huzur، Fırsat، Özlemek، Kesinlikle). "
        "ممنوع تماما الأمثال أو التعبيرات أو الأفعال المركبة أو أي حاجة فيها أكتر من كلمة (ممنوع المسافات)."
    ),
    "idiom": "مثل شعبي (Atasözü) أو تعبير اصطلاحي تركي مشهور (Deyim) مكوّن من كلمتين أو أكتر بنصه التركي الصحيح.",
    "quiz": (
        "فعل مركب أو عبارة تركية شائعة (كلمتين أو أكتر) معناها الحقيقي مختلف عن ترجمتها الحرفية أو بتتلخبط مع غيرها "
        "(مثل Göz atmak، Yola çıkmak). اكتب العبارة التركية فقط بدون ترجمة."
    ),
}

TOPIC_PROMPT = """أنت مدرس تركي لطلاب مصريين. اقترح 15 موضوع جديد ومختلف عن بعض.
المطلوب ({kind}): {spec}
المستوى: {level}. المجال المفضل: {theme}.
المواضيع المستخدمة قبل كده (ممنوع تكرار أي منها أو أي كلمة منها): {used}
أرجع JSON فقط: {{"topics": ["...", "..."]}}"""

TOPIC_THEMES = [
    "الأكل والمطاعم", "السفر والمواصلات", "المشاعر والأحاسيس", "الشغل والدراسة", "العيلة والبيت",
    "التسوق والفلوس", "الصحة والجسم", "التكنولوجيا والموبايل", "الطقس والطبيعة", "الصداقة والعلاقات",
    "الروتين اليومي", "المجاملات والكلام المهذب", "الحاجات اللي بتتقال في المسلسلات التركية",
    "الوقت والمواعيد", "الهوايات والرياضة", "الشارع والأماكن العامة",
]
TOPIC_LEVELS = ["مبتدئ (A1)", "مبتدئ متقدم (A2)", "متوسط (B1)"]


def clean_topic(kind, raw):
    """ينضّف الموضوع المقترح ويتأكد إنه كلمة واحدة لو word، أو عبارة من كلمتين فأكتر لو idiom/quiz."""
    if kind == "word":
        return clean_word_topic(raw)
    s = str(raw or "").strip()
    s = re.sub(r"^\s*\d+\s*[.)\-:]\s*", "", s)
    s = re.split(r"\s*=\s*", s)[0].strip().strip(" \t\"'«»“”‘’")
    if len(s.split()) < 2 or AR_RE.search(s) or not re.search(r"[A-Za-zÇĞİÖŞÜçğıöşü]{2}", s):
        return ""
    return s


def norm_topic(s):
    """مفتاح موحّد للموضوع: يتجاهل الحروف الكبيرة والصغيرة والتشكيل (ç/c، ı/i) والمسافات وكلمة 'معنى كلمة'."""
    s = str(s).strip()
    s = re.sub(r"^(ما\s+)?معنى\s+(كلمة|عبارة|التعبير|الفعل)?\s*", "", s)
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c)).replace("ı", "i")
    return re.sub(r"[^a-z0-9\u0600-\u06FF]+", "", s)


def is_duplicate(key, used_keys):
    """نفس الموضوع بالظبط، أو واحد جوه التاني (لو الأقصر 6 حروف أو أكتر)."""
    for k in used_keys:
        if key == k:
            return True
        short, long_ = (key, k) if len(key) <= len(k) else (k, key)
        if len(short) >= 6 and short in long_:
            return True
    return False


def suggest_topics(kind, used, want=6):
    """
    توليد مواضيع جديدة بلا نهاية ومن غير تكرار. بنطلب 15 مرشح ونحتفظ بحد أقصى `want` منهم
    (من غير تكرار للسجل كله ولا بينهم وبين بعض)، فكل نداء واحد لـ Gemini بيكفّي كذا يوم.
    """
    used_keys = [k for k in (norm_topic(u) for u in used if u) if k]
    spec = TOPIC_SPECS.get(kind, TOPIC_SPECS["word"])
    found, rejected = [], []
    for attempt in range(4):
        theme, level = random.choice(TOPIC_THEMES), random.choice(TOPIC_LEVELS)
        recent = [u for u in used if u][-80:] + found + rejected[-40:]
        prompt = TOPIC_PROMPT.format(kind=kind, spec=spec, theme=theme, level=level, used=" | ".join(recent) or "لا يوجد")
        _, data = generate_with_fallback(prompt)
        cands = data.get("topics") or ([data["topic"]] if data.get("topic") else [])
        for raw in cands:
            t = clean_topic(kind, raw)
            if not t:
                rejected.append(str(raw).strip())
                continue
            key = norm_topic(t)
            if not key:
                continue
            if is_duplicate(key, used_keys):
                rejected.append(t)
                continue
            found.append(t)
            used_keys.append(key)
            if len(found) >= want:
                return found
        if found:
            return found
        print(f"No fresh topic in attempt {attempt + 1} ({theme}), trying again")
    raise RuntimeError("Could not get a fresh topic from Gemini")


def save_rows(rows):
    with open("content.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["type", "topic", "status"])
        w.writeheader()
        w.writerows(rows)


def tg_alert(text):
    """تنبيه على تليجرام لو التشغيل فشل (بيحاول بس، وما بيكسرش حاجة لو فشل هو كمان)."""
    if not TG_TOKEN:
        return
    try:
        chat = tg_chat_id()
        if chat:
            requests.post(f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
                          data={"chat_id": chat, "text": text[:3500]}, timeout=30)
    except Exception:
        pass


def main():
    try:
        _main()
    except Exception as e:
        first = (str(e).strip().splitlines() or [type(e).__name__])[0]
        reason = "كل موديلات Gemini فشلت (زحمة أو حد الاستخدام)" if first.startswith("All models failed") else first[:200]
        tg_alert(
            f"⚠️ فشل توليد بوست ({WANTED or 'أي نوع'}): {reason}\n"
            "لو فيه محاولة احتياطية هتتعاد لوحدها، وإلا شغّله بإيدك من GitHub ← Actions."
        )
        raise


def _main():
    late = lateness_minutes(os.environ.get("SCHEDULE", ""))
    if late > MAX_LATE_MIN:
        print(
            f"Scheduled run is {late:.0f} min late (limit {MAX_LATE_MIN}), skipping: "
            "it would post at the wrong time and take over the next slot"
        )
        return
    with open("content.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    wanted = WANTED if WANTED in TYPES else ""
    # التشغيلات المجدولة بتتكرر كاحتياط: لو نوع النهاردة اتنفّذ قبل كده نتخطى
    if IS_SCHEDULED and wanted and load_state().get(wanted) == today_cairo():
        print(f"Already posted a {wanted} today, skipping")
        return
    # لو فيه صفوف word معلّقة جواها مثل أو تعبير من أكتر من كلمة، نتخطاها فوراً عشان ما تنزلش كـ «كلمة اليوم»
    dirty_csv = False
    for r in rows:
        if r["status"] == "pending" and r["type"] == "word":
            cleaned = clean_word_topic(r["topic"])
            if cleaned:
                if cleaned != r["topic"]:
                    r["topic"] = cleaned
                    dirty_csv = True
            else:
                print("Skipping non-word topic in word row:", r["topic"])
                r["status"] = "skipped"
                dirty_csv = True
    if dirty_csv:
        save_rows(rows)
    pool = [r for r in rows if r["status"] == "pending" and (not wanted or r["type"] == wanted)]
    if pool:
        row = pool[0]
    else:
        kind = wanted or "word"
        print(f"No pending {kind} rows, asking Gemini for a new topic")
        used_topics = [r["topic"] for r in rows if r["status"] != "skipped" or r["type"] == kind]
        fresh = suggest_topics(kind, used_topics)
        rows.extend({"type": kind, "topic": t, "status": "pending"} for t in fresh)
        save_rows(rows)  # نحفظ المواضيع الجديدة حتى لو التوليد بعد كده فشل
        row = rows[-len(fresh)]
    print("Topic:", row["type"], "|", row["topic"])

    data = ask_gemini(row)

    os.makedirs("out", exist_ok=True)
    with open("out/post.txt", "w", encoding="utf-8") as f:
        f.write(data["post"])
    with open("out/post.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    make_image(row["type"], data, "out/post.png")
    send_telegram(row, data, "out/post.png")
    send_ig_pack(row, data, "out/post.png")
    if data.get("needs_review"):
        print("Make skipped: post needs manual review")
    else:
        send_to_make(row, data, "out/post.png")

    row["status"] = "done"
    save_rows(rows)
    if wanted:
        state = load_state()
        state[wanted] = today_cairo()
        save_state(state)
    print("Done:", row["topic"])


main()
