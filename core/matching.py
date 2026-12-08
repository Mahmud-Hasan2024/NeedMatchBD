from django.db.models import Q
from .models import NeedRequest

def recommended_needs_for(user, limit=8):
    """Rank verified needs using transparent, explainable matching signals."""
    profile = getattr(user, "profile", None)
    if profile is None:
        return NeedRequest.objects.none()

    preferred = set(profile.preferred_categories or [])
    district = (profile.district or "").strip().casefold()
    candidates = NeedRequest.objects.filter(status="VERIFIED").exclude(
        created_by=user
    ).select_related("created_by")

    ranked = []
    for need in candidates:
        score = 0
        reasons = []
        if district and need.district.strip().casefold() == district:
            score += 35
            reasons.append("Same district")
        if need.category in preferred:
            score += 30
            reasons.append("Preferred category")
        if need.is_emergency:
            score += 25
            reasons.append("Emergency priority")
        elif need.urgency == "HIGH":
            score += 15
            reasons.append("High priority")
        if need.money_goal and need.money_raised < need.money_goal:
            score += 10
            reasons.append("Funding still needed")
        if not need.money_goal:
            score += 5
            reasons.append("Resource support needed")
        need.match_score = score
        need.match_reasons = reasons or ["Verified community request"]
        ranked.append(need)

    ranked.sort(key=lambda item: (item.match_score, item.is_emergency, item.created_at), reverse=True)
    return ranked[:limit]
