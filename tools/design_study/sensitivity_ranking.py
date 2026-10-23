from itertools import combinations
from typing import assert_never

from .schema import Direction
from .sensitivity_types import LevelRelation, PairStability, RankingStability, SensitivitySample


def rank_families(samples: tuple[SensitivitySample, ...], levels: tuple[str, ...], direction: Direction | None) -> RankingStability:
    families = sorted({sample.family_id for sample in samples})
    if direction is None:
        return RankingStability(None, "undetermined", "no frozen objective direction for this metric", ())
    if len(families) < 2:
        return RankingStability(direction, "undetermined", "at least two matched design families required", ())
    complete = all(sample.valid and sample.feasibility.feasible for sample in samples)
    compatible = len({sample.identity for sample in samples}) == 1
    indexed = {(sample.family_id, sample.level): sample for sample in samples}
    matched = all((family, level) in indexed for family in families for level in levels)
    pairs: list[PairStability] = []
    for a, b in combinations(families, 2):
        relations: list[LevelRelation] = []
        for level in levels:
            if not complete or not compatible or not matched:
                relation = "undetermined"
            else:
                left, right = indexed[(a, level)].evidence, indexed[(b, level)].evidence
                assert left is not None and right is not None and left.value is not None and right.value is not None
                if left.value == right.value:
                    relation = "tie"
                else:
                    match direction:
                        case Direction.MAXIMIZE:
                            a_better = left.value > right.value
                        case Direction.MINIMIZE:
                            a_better = left.value < right.value
                        case unreachable:
                            assert_never(unreachable)
                    relation = "a_better" if a_better else "b_better"
            relations.append(LevelRelation(level, relation))
        signs = {relation.relation for relation in relations}
        state = ("undetermined" if "undetermined" in signs else "reversal" if {"a_better", "b_better"} <= signs
                 else "tied" if signs == {"tie"} else "tie_changed" if "tie" in signs else "unchanged")
        pairs.append(PairStability(a, b, tuple(relations), state))
    states = {pair.state for pair in pairs}
    state = ("undetermined" if "undetermined" in states else "reversal" if "reversal" in states
             else "tie_changed" if "tie_changed" in states else "tied" if states == {"tied"} else "unchanged")
    reason = ("incomplete, nonfeasible, unmatched or incompatible metric/endpoint evidence" if state == "undetermined" else
              "exact recorded order across the declared levels only; ties are explicit, numerical robustness is not resolved")
    return RankingStability(direction, state, reason, tuple(pairs))
