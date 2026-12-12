"""Fifty guided reflection prompts for the Guidance Services system.

Content, not code: every prompt is a single, answerable question a student can
sit with for five minutes. Counsellors use the same library during intake, and
students can save a private reflection or share it with the office.

Structure
---------
``PROMPT_CATEGORIES``  the eight buckets shown as chips in the UI
``PROMPTS``            fifty dicts, each with a stable ``id``

The ids are part of the API contract (``/api/prompts/<id>``), so never renumber
them; add new prompts with the next free number instead.
"""

from __future__ import annotations

from typing import Dict, List, Optional

PROMPT_CATEGORIES: List[Dict[str, str]] = [
    {
        "key": "academic",
        "label": "Academic",
        "blurb": "Deadlines, grades, study habits, and asking for help in class.",
    },
    {
        "key": "career",
        "label": "Career",
        "blurb": "Internships, first jobs, skills, and choosing a direction.",
    },
    {
        "key": "wellbeing",
        "label": "Emotional Wellbeing",
        "blurb": "Naming feelings, pressure, rest, and the thoughts that arrive at night.",
    },
    {
        "key": "relationships",
        "label": "Relationships",
        "blurb": "Friendship, boundaries, conflict, and what you need from people.",
    },
    {
        "key": "family",
        "label": "Family",
        "blurb": "Expectations at home, money talk, and being the first to go this far.",
    },
    {
        "key": "financial",
        "label": "Financial",
        "blurb": "Real budgets, scholarships, and asking for help without shame.",
    },
    {
        "key": "growth",
        "label": "Personal Growth",
        "blurb": "Habits, identity, confidence, and your own definition of enough.",
    },
    {
        "key": "health",
        "label": "Health & Self-care",
        "blurb": "Sleep, food, movement, screens, and knowing when to seek help.",
    },
]

#: Which guidance service a reflection can be turned into, per category.
CATEGORY_SERVICE = {
    "academic": "Counseling Appointment",
    "career": "Counseling Appointment",
    "wellbeing": "Counseling Appointment",
    "relationships": "Counseling Appointment",
    "family": "Counseling Appointment",
    "financial": "Scholarship Endorsement",
    "growth": "Counseling Appointment",
    "health": "Referral to Specialist",
}


def _prompt(
    prompt_id: str,
    category: str,
    title: str,
    question: str,
    deeper: str,
    tags: List[str],
) -> Dict[str, object]:
    return {
        "id": prompt_id,
        "category": category,
        "title": title,
        "question": question,
        "deeper": deeper,
        "tags": tags,
        "service": CATEGORY_SERVICE.get(category, "Counseling Appointment"),
    }


PROMPTS: List[Dict[str, object]] = [
    # -- Academic (8) -------------------------------------------------------
    _prompt(
        "AC-01",
        "academic",
        "The subject I keep avoiding",
        "Which subject do you keep postponing, and what exactly happens in the moment you decide not to open it?",
        "What is the smallest study action you could finish in fifteen minutes tomorrow?",
        ["procrastination", "study", "avoidance"],
    ),
    _prompt(
        "AC-02",
        "academic",
        "Feedback or verdict?",
        "Which recent grade felt like a verdict about who you are, rather than information about a skill?",
        "What would you tell a classmate who got the same grade?",
        ["grades", "self-worth", "failure"],
    ),
    _prompt(
        "AC-03",
        "academic",
        "My week in honest hours",
        "How many hours did you actually study last week, and where did the rest of the time go?",
        "Which single block of time is realistically yours to protect next week?",
        ["time-management", "honesty", "planning"],
    ),
    _prompt(
        "AC-04",
        "academic",
        "The deadline I am pretending not to see",
        "Which deadline have you not written down anywhere, and what makes writing it down uncomfortable?",
        "What is the very first physical step for that requirement?",
        ["deadlines", "requirements", "stress"],
    ),
    _prompt(
        "AC-05",
        "academic",
        "One class, one question",
        "What is the one question you have been too shy to ask in class?",
        "Who could you send that question to today, in one sentence?",
        ["participation", "shyness", "asking"],
    ),
    _prompt(
        "AC-06",
        "academic",
        "Catching up without collapsing",
        "Which three missed requirements would change the most if you finished them this week?",
        "What order makes the first one easiest to start?",
        ["backlog", "recovery", "priorities"],
    ),
    _prompt(
        "AC-07",
        "academic",
        "When grades and worth get tangled",
        "Finish this honestly: 'If my grades dropped, I would be…'",
        "Where did you first learn that your performance equals your value?",
        ["identity", "grades", "pressure"],
    ),
    _prompt(
        "AC-08",
        "academic",
        "Asking for an extension",
        "What exactly stops you from emailing your professor about the deadline today?",
        "What is the most respectful, shortest version of that email?",
        ["extension", "communication", "fear"],
    ),
    # -- Career (6) --------------------------------------------------------
    _prompt(
        "CA-01",
        "career",
        "An ordinary Tuesday at 25",
        "Describe an ordinary Tuesday in the job you imagine having after graduation — what are you doing before lunch?",
        "Which part of that Tuesday can you practise this semester?",
        ["career", "future", "visualisation"],
    ),
    _prompt(
        "CA-02",
        "career",
        "Skills I already have",
        "Which three things do you do better than most classmates, even if they feel ordinary to you?",
        "Who could confirm each one with a real example?",
        ["strengths", "skills", "confidence"],
    ),
    _prompt(
        "CA-03",
        "career",
        "Internship fear inventory",
        "What is the worst realistic thing that could happen during your internship, and what would you do the next day?",
        "Which of those fears is about the work, and which is about being judged?",
        ["internship", "fear", "anxiety"],
    ),
    _prompt(
        "CA-04",
        "career",
        "Two paths, one honest answer",
        "If both options were equally safe and equally approved of, which path would you choose?",
        "What are you protecting by not choosing it?",
        ["decision", "direction", "values"],
    ),
    _prompt(
        "CA-05",
        "career",
        "My first resume line",
        "What is one concrete thing you have done that a stranger could understand in one sentence?",
        "Rewrite it with a number, a result, or a duration.",
        ["resume", "achievement", "evidence"],
    ),
    _prompt(
        "CA-06",
        "career",
        "Work I would do for free",
        "What kind of task makes you lose track of time while doing it?",
        "Which job pays for that task at least half of the day?",
        ["interest", "flow", "vocation"],
    ),
    # -- Emotional wellbeing (10) -----------------------------------------
    _prompt(
        "EM-01",
        "wellbeing",
        "Naming what is here",
        "What are you feeling at this exact moment, and where do you feel it in your body?",
        "If that feeling could speak one sentence, what would it say?",
        ["mood", "body", "awareness"],
    ),
    _prompt(
        "EM-02",
        "wellbeing",
        "The conversation I keep rehearsing",
        "What conversation are you replaying in your head, and what do you wish you had said?",
        "What would it take to say one honest line of it out loud?",
        ["rumination", "conflict", "regret"],
    ),
    _prompt(
        "EM-03",
        "wellbeing",
        "Pressure I inherited",
        "Whose voice do you hear when you tell yourself you are not doing enough?",
        "Is that voice still accurate for your life today?",
        ["pressure", "perfectionism", "inner-critic"],
    ),
    _prompt(
        "EM-04",
        "wellbeing",
        "One week from now",
        "If nothing changes for a week, what gets harder? If one small thing changes, what gets easier?",
        "Which of those two futures can you influence today?",
        ["change", "hope", "agency"],
    ),
    _prompt(
        "EM-05",
        "wellbeing",
        "What rest actually looks like for me",
        "Which activity genuinely restores you, and when did you last do it without feeling guilty?",
        "What guilt shows up when you rest, and where did it come from?",
        ["rest", "guilt", "burnout"],
    ),
    _prompt(
        "EM-06",
        "wellbeing",
        "The 3 a.m. thought",
        "What thought tends to arrive when the room is quiet and everyone else is asleep?",
        "What is the kindest true thing you can answer it with?",
        ["night", "anxiety", "sleep"],
    ),
    _prompt(
        "EM-07",
        "wellbeing",
        "My early warning signs",
        "How does your body warn you that you are near your limit, before you break down?",
        "What is one thing you could do in the first ten minutes of that warning?",
        ["burnout", "signals", "prevention"],
    ),
    _prompt(
        "EM-08",
        "wellbeing",
        "Something I am proud of",
        "What did you do in the last thirty days that you have not given yourself credit for?",
        "Who would understand why that was hard for you?",
        ["pride", "self-compassion", "achievement"],
    ),
    _prompt(
        "EM-09",
        "wellbeing",
        "Telling someone vs. carrying it",
        "What would it cost you to tell one trusted person what is really going on right now?",
        "What is the smallest version of that disclosure you could manage?",
        ["disclosure", "support", "isolation"],
    ),
    _prompt(
        "EM-10",
        "wellbeing",
        "A note to my overwhelmed self",
        "Write three sentences to yourself for a day when everything feels like too much.",
        "Re-read them out loud. Which sentence do you actually believe?",
        ["self-talk", "coping", "kindness"],
    ),
    # -- Relationships (6) -------------------------------------------------
    _prompt(
        "RE-01",
        "relationships",
        "The friendship that changed",
        "Which relationship feels different now, and what exactly changed — the time, the trust, or the effort?",
        "Do you want to repair it, rename it, or release it?",
        ["friendship", "change", "loss"],
    ),
    _prompt(
        "RE-02",
        "relationships",
        "The promises I break for people",
        "Which promise to yourself do you break most often because someone else needed you?",
        "What would a fair boundary sound like in one sentence?",
        ["boundaries", "people-pleasing", "balance"],
    ),
    _prompt(
        "RE-03",
        "relationships",
        "How I handle conflict",
        "What do you usually do the moment a disagreement starts — fix, fight, freeze, or leave?",
        "Where does it come from?",
        ["conflict", "patterns", "communication"],
    ),
    _prompt(
        "RE-04",
        "relationships",
        "What I need from a friend",
        "If a friend could give you one thing this week, what would it be — advice, company, or stillness?",
        "Have you ever asked for it directly?",
        ["needs", "support", "asking"],
    ),
    _prompt(
        "RE-05",
        "relationships",
        "The apology I owe",
        "Who deserves an apology from you, and what is stopping you from giving it?",
        "What would you say if you were sure they would forgive you?",
        ["accountability", "repair", "pride"],
    ),
    _prompt(
        "RE-06",
        "relationships",
        "Chosen or just useful",
        "Do you feel chosen in your close relationships, or mostly useful?",
        "Which relationship would you name as proof?",
        ["belonging", "value", "loneliness"],
    ),
    # -- Family (5) --------------------------------------------------------
    _prompt(
        "FA-01",
        "family",
        "Expectations nobody says out loud",
        "What does your family expect from you that has never been said directly?",
        "If you said it out loud first, how would the conversation start?",
        ["family", "expectations", "roles"],
    ),
    _prompt(
        "FA-02",
        "family",
        "The money conversation",
        "What is the hardest thing about money in your household right now?",
        "Who, outside your family, could give you practical help with it?",
        ["family", "money", "stress"],
    ),
    _prompt(
        "FA-03",
        "family",
        "Being the first",
        "If you are the first in your family to reach this level, what pressure comes with being the example?",
        "Who is the first person you could tell that it feels heavy?",
        ["first-generation", "pressure", "pride"],
    ),
    _prompt(
        "FA-04",
        "family",
        "A parent's fear",
        "What fear might be behind the advice your parents keep repeating?",
        "What would reassure them in one honest sentence?",
        ["parents", "fear", "communication"],
    ),
    _prompt(
        "FA-05",
        "family",
        "Leaving vs. loyalty",
        "What would pursuing your own plan cost the people at home, and how do you feel about that cost?",
        "What would make the choice sustainable for you both?",
        ["independence", "loyalty", "guilt"],
    ),
    # -- Financial (4) -----------------------------------------------------
    _prompt(
        "FI-01",
        "financial",
        "My real monthly number",
        "List the amounts you actually spend in a month, and mark which ones you would defend.",
        "Which two amounts could change without touching anything essential?",
        ["budget", "spending", "reality"],
    ),
    _prompt(
        "FI-02",
        "financial",
        "The scholarship I am afraid to apply for",
        "What is the story you tell yourself about why you would not qualify?",
        "What evidence exists against that story?",
        ["scholarship", "self-doubt", "opportunity"],
    ),
    _prompt(
        "FI-03",
        "financial",
        "Asking for help with money",
        "Which expense feels shameful to ask for help with, and why?",
        "What would you tell a classmate in the same situation?",
        ["shame", "support", "needs"],
    ),
    _prompt(
        "FI-04",
        "financial",
        "One small income idea",
        "What could you do for two hours a week that someone would actually pay for?",
        "Who is the first person who would pay you for it?",
        ["income", "side-work", "practical"],
    ),
    # -- Personal growth (6) ----------------------------------------------
    _prompt(
        "PG-01",
        "growth",
        "The version of me I am avoiding",
        "Describe the person you would be if you stopped waiting to feel ready.",
        "What is the first action that person would take this week?",
        ["identity", "readiness", "fear"],
    ),
    _prompt(
        "PG-02",
        "growth",
        "Habits that cost me",
        "Which daily habit gives you ten minutes of comfort and takes two hours of your day?",
        "What would replace ten minutes of it this week?",
        ["habits", "distraction", "time"],
    ),
    _prompt(
        "PG-03",
        "growth",
        "If nobody was watching",
        "What would you try if no classmate could see you fail?",
        "Who, if anyone, do you actually need to impress?",
        ["risk", "shame", "curiosity"],
    ),
    _prompt(
        "PG-04",
        "growth",
        "My definition of enough",
        "What would 'enough' look like this semester, in numbers you can check?",
        "Who decided those numbers?",
        ["enough", "standards", "acceptance"],
    ),
    _prompt(
        "PG-05",
        "growth",
        "The compliment I cannot accept",
        "What nice thing do people say about you that you quietly dismiss?",
        "What evidence makes it true?",
        ["self-image", "praise", "confidence"],
    ),
    _prompt(
        "PG-06",
        "growth",
        "Ten years, one sentence",
        "Write one sentence you want to be true about you ten years from now.",
        "What is one decision this year that points toward it?",
        ["vision", "direction", "values"],
    ),
    # -- Health and self-care (5) -----------------------------------------
    _prompt(
        "HS-01",
        "health",
        "Sleep debt check",
        "What time did you sleep and wake up for the last three nights, and how does that feel in your body?",
        "What is one change that would give you thirty more minutes tonight?",
        ["sleep", "tiredness", "energy"],
    ),
    _prompt(
        "HS-02",
        "health",
        "Food and mood",
        "What did you eat today, and when did you last drink water?",
        "Which meal is easiest to make reliable this week?",
        ["food", "hydration", "routine"],
    ),
    _prompt(
        "HS-03",
        "health",
        "Movement I do not hate",
        "What kind of movement feels good rather than punishing?",
        "When did you last do it for ten minutes without tracking it?",
        ["movement", "body", "enjoyment"],
    ),
    _prompt(
        "HS-04",
        "health",
        "Screen time honesty",
        "How many hours a day do you spend scrolling, and what is it replacing?",
        "What would you do with one reclaimed hour?",
        ["screens", "attention", "time"],
    ),
    _prompt(
        "HS-05",
        "health",
        "When to ask for professional help",
        "Which symptom would make you consider talking to a professional, and what stops you?",
        "What would you say if you booked the first appointment today?",
        ["help-seeking", "referral", "stigma"],
    ),
]

PROMPTS_BY_ID: Dict[str, Dict[str, object]] = {str(item["id"]): item for item in PROMPTS}


def get_prompt(prompt_id: str) -> Optional[Dict[str, object]]:
    """Look up one prompt by id (case-insensitive, trimmed)."""
    return PROMPTS_BY_ID.get(str(prompt_id).strip().upper())


def category_counts() -> Dict[str, int]:
    """How many prompts each category holds, for the UI chips."""
    counts: Dict[str, int] = {category["key"]: 0 for category in PROMPT_CATEGORIES}
    for prompt in PROMPTS:
        key = str(prompt["category"])
        counts[key] = counts.get(key, 0) + 1
    return counts


def search_prompts(query: str = "", category: str = "") -> List[Dict[str, object]]:
    """Filter by category and by a case-insensitive word match."""
    query = query.strip().lower()
    category = category.strip().lower()
    results = []
    for prompt in PROMPTS:
        if category and category != "all" and prompt["category"] != category:
            continue
        if query:
            haystack = " ".join(
                [
                    str(prompt["title"]),
                    str(prompt["question"]),
                    str(prompt["deeper"]),
                    " ".join(str(tag) for tag in prompt["tags"]),  # type: ignore[union-attr]
                ]
            ).lower()
            if query not in haystack:
                continue
        results.append(prompt)
    return results
