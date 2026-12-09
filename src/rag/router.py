import re
import unicodedata

INTENTS = ("trend", "groups_for_topic", "group_topics", "org", "out_of_scope")
DIRECTIONS = {
    "emerging": r"mới nổi|emerging",
    "gap": r"khác nhau|khác biệt|so sánh|so với|differ|compar|\bvs\b|versus",
    "up": r"\btăng\b|nổi lên|\bincreas|\bris(e|ing)\b|\bgrow",
    "down": r"\bgiảm\b|\bdeclin|\bdecreas|\bdrop|\bfall",
    "popular": r"phổ biến|nhiều nhất|\bpopular|\bmost common",
    "change": r"thay đổi|xu hướng|\bchang|\btrend",
}
FORECAST = r"dự đoán|dự báo|\bsẽ\b|\bpredict|\bforecast|\bwill\b"
CITATION = r"trích dẫn|\bcitation|\bcited\b|best paper"
OTHER_VENUE = r"\b(neurips|nips|eccv|icml|iclr|aaai|wacv|ijcai|siggraph)\b"
GROUP = r"\bnhóm\b|\bgroups?\b|\bteams?\b"
THAT_GROUP = r"nhóm (đó|này|trên)|(that|this) (group|team)"
GROUP_OF = r"nhóm của|group of|'s (group|team)"
COUNTRY = r"quốc gia|nước nào|các nước|\bcountr"
INSTITUTION = r"tổ chức|\btrường\b|đại học|\bviện\b|công ty|\binstitution|\borgani[sz]ation|\buniversit|\bcompan"
REFERS = r"(?<!\w)(đó|này|trên|that|this|those|these|it)(?!\w)"
KINDS = {"Method": r"phương pháp|kỹ thuật|\bmethods?\b", "Task": r"bài toán|nhiệm vụ|\btasks?\b",
         "Dataset": r"tập dữ liệu|bộ dữ liệu|\bdatasets?\b"}
VIETNAMESE = r"[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]"
ENGLISH = r"\b(which|what|who|how|the|is|are|at|in|of|topics?|groups?)\b"
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["intent", "topic"],
          "properties": {"intent": {"type": "string", "enum": list(INTENTS)}, "topic": {"type": "string"}}}
PROMPT = """Classify a question about a sample of CVPR and ICCV papers.
Intents:
- trend: which research topics rise, fall, emerge or are popular.
- groups_for_topic: which co-author groups work on a topic.
- group_topics: what a given group or person's group studies.
- org: who works on a topic: which institutions, universities, companies or countries.
- out_of_scope: anything else, including forecasts, citations, opinions.
"topic" is the research topic named in the question, copied exactly, or an empty string.
Question: {question}
JSON:"""


def fold(text):
    return unicodedata.normalize("NFC", text).casefold().strip()


def find_topics(text, topics):
    aliases = sorted(((fold(alias), topic_id) for topic_id, entry in topics.items() for alias in entry["aliases"]),
                     key=lambda pair: (-len(pair[0]), pair))
    found = []
    for alias, topic_id in aliases:
        pattern = rf"(?<![\w-]){re.escape(alias)}s?(?![\w-])"
        if re.search(pattern, text):
            text = re.sub(pattern, " ", text)
            if topic_id not in found:
                found.append(topic_id)
    return found, text


def slots(question, lexicon):
    text = fold(question)
    topic_ids, rest = find_topics(text, lexicon["topics"])
    names = [name for name in lexicon["authors"] if " " in name and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text)]
    venue = re.search(r"\b(cvpr|iccv)", text)
    group = re.search(r"\b([lcs]\d{3})\b", text)
    return rest, {
        "lang": "en" if not re.search(VIETNAMESE, text) and re.search(ENGLISH, text) else "vi",
        "conference": venue.group(1).upper() if venue else None,
        "years": sorted({int(year) for year in re.findall(r"(?<!\d)20[12]\d(?!\d)", rest)}),
        "topic_ids": topic_ids,
        "topic_id": topic_ids[0] if len(topic_ids) == 1 else None,
        "refers": bool(re.search(REFERS, rest)),
        "topic_type": next((kind for kind, pattern in KINDS.items() if re.search(pattern, rest)), None),
        "direction": next((kind for kind, pattern in DIRECTIONS.items() if re.search(pattern, rest)), None),
        "author_names": names,
        "group_id": group.group(1).upper() if group else None,
        "by": "country" if re.search(COUNTRY, rest) else "institution",
        "reason": None,
    }


def rule_intent(text, found, context):
    for pattern, reason in ((FORECAST, "dự báo tương lai"), (CITATION, "trích dẫn và giải thưởng"),
                            (OTHER_VENUE, "hội nghị ngoài CVPR và ICCV")):
        if re.search(pattern, text):
            found["reason"] = reason
            return "out_of_scope"
    if found["group_id"] or re.search(THAT_GROUP, text) or re.search(GROUP_OF, text):
        return "group_topics"
    if re.search(GROUP, text):
        return "group_topics" if found["author_names"] else "groups_for_topic"
    if re.search(COUNTRY, text) or re.search(INSTITUTION, text):
        return "org"
    if found["direction"]:
        return "trend"
    if found["conference"] and context.get("intent") == "trend":
        found["direction"] = context.get("direction")
        return "trend"
    return None


def route(question, context, lexicon, slm=None, config=None):
    text, found = slots(question, lexicon)
    intent = rule_intent(text, found, context)
    route_by = "rules"
    if intent is None:
        intent = "out_of_scope"
        if slm is not None:
            try:
                reply = slm.generate_json(PROMPT.format(question=question), SCHEMA, question,
                                          **({"config": config} if config else {}))
                intent, route_by = reply["intent"] if reply["intent"] in INTENTS else intent, "slm"
                if not found["topic_ids"]:
                    found["topic_ids"], _ = find_topics(fold(reply.get("topic", "")), lexicon["topics"])
                    found["topic_id"] = found["topic_ids"][0] if len(found["topic_ids"]) == 1 else None
            except (OSError, ValueError, RuntimeError, KeyError):
                route_by = "rules"
    return {"intent": intent, "route_by": route_by, **found}
