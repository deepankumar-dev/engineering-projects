"""#93 Digital wellbeing coach: analyses phone usage by app category and
suggests specific changes rather than a generic "use your phone less"."""
from __future__ import annotations

CATEGORY_HEALTHY_LIMITS_MIN = {
    "social_media": 60, "entertainment": 90, "games": 60, "productivity": 240, "communication": 120,
}

SUGGESTIONS = {
    "social_media": "Try moving social apps off your home screen, or set an app timer at {limit} minutes.",
    "entertainment": "Consider a 'watch later' habit instead of autoplay — decide before you open the app.",
    "games": "Set a hard app-timer limit; games are designed to extend sessions past your intention.",
    "communication": "If most of this is messaging, batch-check it 3x a day instead of leaving notifications on.",
}


def analyze_usage(usage_minutes_by_category: dict[str, float]) -> dict:
    total = sum(usage_minutes_by_category.values())
    over_limit = {}
    suggestions = []
    for category, minutes in usage_minutes_by_category.items():
        limit = CATEGORY_HEALTHY_LIMITS_MIN.get(category)
        if limit and minutes > limit:
            over_limit[category] = {"minutes": minutes, "limit": limit, "over_by": round(minutes - limit, 1)}
            template = SUGGESTIONS.get(category)
            if template:
                suggestions.append(template.format(limit=limit))

    return {
        "total_minutes": round(total, 1),
        "total_hours": round(total / 60, 1),
        "categories_over_limit": over_limit,
        "suggestions": suggestions,
    }
