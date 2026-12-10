"""The hashtags of a post, its Threads thread and its video, in one order for every series.

    1. what the post is about (the AI's tags: the person, central bank, asset, index or event, up to 3 Thai):
       what people search and follow, so these lead;
    2. broad investing tags with a large audience (config.BROAD_TAGS: #หุ้น #การลงทุน, up to 2);
    3. the series' own (the first 2 of its *_TAGS setting), so the series stays findable;
    4. the AI's English tags (up to 2), e.g. #Fed #WarrenBuffett.
At most 9 in all (Facebook, Reels, TikTok and YouTube look at the first few; a long tail reads as spam).

Threads makes only the first hashtag of each post its topic, the rest are plain text: the main post gets the
post's subject (the AI's first Thai tag; the series topic when there is none) and the last reply the series
topic, so the thread is found both ways.
"""
import re
from typing import Iterable, List, Optional

from . import config

MOST = 9


def _add(items: Optional[Iterable], most: int, tags: List[str]) -> None:
    n = 0
    for t in items or []:
        t = "#" + re.sub(r"[\s#]+", "", str(t))
        if n < most and len(t) > 1 and t.lower() not in [x.lower() for x in tags]:
            tags.append(t)
            n += 1


def pick(series: str, ai_th: Optional[Iterable] = None, ai_en: Optional[Iterable] = None,
         most: int = MOST) -> List[str]:
    """The hashtags in order: the subject (Thai), broad, the series' own (its first 2), the subject (English)."""
    tags: List[str] = []
    _add(ai_th, 3, tags)
    _add(str(config.BROAD_TAGS or "").split(), 2, tags)
    _add(str(series or "").split(), 2, tags)
    _add(ai_en, 2, tags)
    return tags[:most]


def lead(ai_th: Optional[Iterable], topic: str, tags: Optional[List[str]] = None) -> List[str]:
    """The Threads main post's topic, as a list of 0 or 1 tag: the post's subject (the AI's first Thai tag),
    else the series topic, else the post's first hashtag."""
    got: List[str] = []
    _add(ai_th, 1, got)
    return got[:1] or ([topic] if topic else (tags or [])[:1])
