"""Essay and interview coach, rule-based core. Gives feedback and questions; never
writes or rewrites the essay. (The LLM layer may add feedback on top, under the same rule.)"""
import re

CLICHES = ["since childhood", "since i was a child", "ever since i was young", "passion for", "i have always been passionate",
           "make a difference", "change the world", "dream come true", "hard work pays off", "think outside the box",
           "in today's world", "in this fast-paced world", "from a young age", "give back to society", "comfort zone",
           "learnt a lot", "learned a lot", "life-changing", "best version of myself", "according to the dictionary"]
VAGUE = ["very", "really", "many things", "a lot", "things", "stuff", "good", "nice", "interesting", "amazing", "various", "etc"]
PASSIVE = re.compile(r"\b(was|were|is|are|been|being|be)\s+\w+ed\b", re.I)

INTERVIEW_BANK = {
    "general": [
        "Tell me about yourself in two minutes — not your marks, but what you care about.",
        "Why this university, and why now?",
        "Describe a time you failed at something. What did you do next?",
        "What's something you changed your mind about in the last year?",
        "What would you contribute to campus life outside class?",
        "Where do you see yourself after graduation, and what if that plan changes?",
    ],
    "design": [
        "Walk me through one project in your portfolio: the problem, your process and what you'd change.",
        "Pick an everyday object near you. What's badly designed about it?",
        "Which designer or design do you admire, and why?",
        "How do you handle criticism of your work?",
    ],
    "management": [
        "Why management at 17-18 rather than after a degree?",
        "Tell me about a time you led a group without being the official leader.",
        "A local shop's sales fell 20% this year. How would you find out why?",
        "What's a business you admire and what is its biggest risk?",
    ],
    "liberal-arts": [
        "What's a book, film or idea that changed how you see something?",
        "If you could study any question for four years, what would it be?",
        "Make the case for something you personally disagree with.",
        "What does an interdisciplinary education mean to you, concretely?",
    ],
}


def analyse_essay(text, word_limit=None):
    words = re.findall(r"[A-Za-z']+", text)
    n = len(words)
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s]
    paras = [p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    low = text.lower()
    avg = round(n / max(1, len(sentences)), 1)
    cliches = [c for c in CLICHES if c in low]
    vague = sorted({v for v in VAGUE if re.search(rf"\b{re.escape(v)}\b", low)})
    passive = len(PASSIVE.findall(text))
    specifics = len(re.findall(r"\b\d+\b", text)) + len(re.findall(r"\b[A-Z][a-z]+\b", text[1:]))
    i_count = len(re.findall(r"\bI\b", text))
    strengths, fixes, questions = [], [], []

    if word_limit:
        if n > word_limit:
            fixes.append(f"{n} words — {n - word_limit} over the {word_limit}-word limit. Cut repetition and general statements first.")
        elif n < word_limit * 0.7:
            fixes.append(f"{n} words — you have room ({word_limit} allowed). Use it for one more concrete example.")
        else:
            strengths.append(f"Length is good: {n}/{word_limit} words.")
    else:
        strengths.append(f"{n} words, {len(paras)} paragraph(s), average sentence {avg} words.")
    if cliches:
        fixes.append("Clichés admissions readers see thousands of times: " + ", ".join(f"“{c}”" for c in cliches[:5]) +
                     ". Replace each with a specific moment only you could describe.")
    if vague:
        fixes.append("Vague words: " + ", ".join(vague[:8]) + ". Ask: what exactly? how much? who?")
    if avg > 28:
        fixes.append("Sentences are long on average. Break up the longest ones; one idea per sentence.")
    if passive >= 3:
        fixes.append(f"{passive} passive constructions (e.g. 'was organised'). Say who did it — usually you.")
    if specifics >= max(4, n // 60):
        strengths.append("Good use of specific names and numbers — keep that.")
    else:
        fixes.append("Few specifics (names, places, numbers, what was said). Specific details make an essay believable and memorable.")
    if len(paras) == 1 and n > 200:
        fixes.append("It's one block of text. Split it into paragraphs: the moment, what you did, what changed in you.")
    first = sentences[0].lower() if sentences else ""
    if re.match(r"(my name is|i am a student|hello|since|ever since|in today's)", first):
        fixes.append("The opening sentence is generic. Start inside a real moment instead of with an introduction.")
    else:
        strengths.append("The opening doesn't start with a generic introduction.")
    if sentences and re.search(r"\b(in conclusion|to conclude|to sum up|in summary)\b", sentences[-1].lower()):
        fixes.append("Ending with 'In conclusion' restates; end with what you'll do next or a reflection the reader didn't expect.")
    if i_count == 0 and n > 100:
        fixes.append("You barely appear in it. The reader wants to know you: your choices, doubts and actions.")
    questions += ["What exactly did you do, step by step, in the moment you describe?",
                  "What did you believe before this happened that you don't believe now?",
                  "Who else was there, and what did they say?",
                  "Why does this matter for what you want to study next?"]
    return {"words": n, "sentences": len(sentences), "paragraphs": len(paras), "avg_sentence": avg,
            "strengths": strengths, "fixes": fixes, "questions": questions[:4]}


def interview_feedback(answer):
    n = len(answer.split())
    notes = []
    if n < 25:
        notes.append("Short answer — add one concrete example (what happened, what you did, the result).")
    elif n > 220:
        notes.append("Long answer — in a real interview aim for about 1–2 minutes. Lead with your main point.")
    else:
        notes.append("Good length.")
    if not re.search(r"\b(when|once|last year|in class|for example|for instance)\b", answer.lower()):
        notes.append("Try the STAR shape: Situation, Task, Action, Result — with a real example.")
    if re.search(r"\b(passion|hard ?working|dedicated)\b", answer.lower()):
        notes.append("Show qualities through a story rather than naming them ('passionate', 'hard-working').")
    return notes
