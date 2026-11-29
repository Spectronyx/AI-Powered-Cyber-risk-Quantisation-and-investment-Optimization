"""Map observed posture metrics into bounded modifiers on control effectiveness."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from app.schemas.action import RemediationAction
from app.schemas.common import PostureMetricName, ThreatType
from app.schemas.finding import PostureMetricCreate
from app.schemas.priors import Priors

COUNT_METRICS = frozenset(
    {
        PostureMetricName.PRIVILEGED_ACCOUNTS_WITHOUT_MFA,
        PostureMetricName.PUBLIC_BUCKETS,
    }
)

METRIC_THREATS: dict[PostureMetricName, frozenset[ThreatType]] = {
    PostureMetricName.MFA_COVERAGE: frozenset(
        {ThreatType.ACCOUNT_TAKEOVER, ThreatType.INSIDER_MISUSE}
    ),
    PostureMetricName.EDR_COVERAGE: frozenset(
        {
            ThreatType.RANSOMWARE,
            ThreatType.DATA_EXFILTRATION,
            ThreatType.THIRD_PARTY_COMPROMISE,
        }
    ),
    PostureMetricName.PATCH_SLA_COMPLIANCE: frozenset(
        {ThreatType.RANSOMWARE, ThreatType.DATA_EXFILTRATION}
    ),
    PostureMetricName.BACKUP_TESTED: frozenset({ThreatType.RANSOMWARE}),
    PostureMetricName.LOG_COVERAGE: frozenset(
        {ThreatType.INSIDER_MISUSE, ThreatType.DATA_EXFILTRATION}
    ),
    PostureMetricName.PRIVILEGED_ACCOUNTS_WITHOUT_MFA: frozenset(
        {ThreatType.ACCOUNT_TAKEOVER, ThreatType.INSIDER_MISUSE}
    ),
    PostureMetricName.PUBLIC_BUCKETS: frozenset({ThreatType.DATA_EXFILTRATION}),
}


@dataclass(frozen=True, slots=True)
class PostureEffect:
    """Multiplier in [0, 1] for one action/threat_pair, derived from observations."""

    action_id: str
    threat_type: ThreatType
    modifier: float


def metric_factor(metric: PostureMetricName, observed: float, priors: Priors) -> float:
    """Normalise one observed metric to [0, 1] against its YAML-backed target."""
    params = priors.posture_effectiveness[metric]
    target = params.mode
    if target <= 0.0:
        return 1.0
    if metric in COUNT_METRICS:
        if observed <= target:
            return 1.0
        span = params.max - target
        return 0.0 if span <= 0.0 else max(0.0, 1.0 - (observed - target) / span)
    return min(1.0, max(0.0, observed / target))


def posture_to_effectiveness(
    metrics: Sequence[PostureMetricCreate],
    actions: Sequence[RemediationAction],
    priors: Priors,
) -> tuple[PostureEffect, ...]:
    """Apply the weakest relevant observed-control factor to each modelled action effect."""
    observations: dict[PostureMetricName, list[float]] = defaultdict(list)
    for metric in metrics:
        observations[metric.metric].append(metric_factor(metric.metric, metric.value, priors))

    factors = {
        name: sum(values) / len(values)
        for name, values in observations.items()
        if values
    }

    effects: list[PostureEffect] = []
    for action in actions:
        for effect in action.scenario_effects:
            if effect.threat_type is None:
                continue
            relevant = [
                factors[name]
                for name in METRIC_THREATS
                if effect.threat_type in METRIC_THREATS[name] and name in factors
            ]
            modifier = min(relevant) if relevant else 1.0
            effects.append(
                PostureEffect(
                    action_id=action.id,
                    threat_type=effect.threat_type,
                    modifier=modifier,
                )
            )
    return tuple(effects)
