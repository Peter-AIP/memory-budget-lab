"""Paired sweep. Each seed has equal weight, regardless of query count."""
from statistics import mean

from memory_lab import POLICIES, replay, synthetic


def sweep():
    for length in (64, 512):
        for corrections in (0.2, 0.8):
            streams = [list(synthetic(seed, 128, corrections, length))
                       for seed in (7, 17, 27)]
            for budget in (1024, 4096, 16384):
                for policy in POLICIES:
                    runs = [replay(trace, policy, budget) for trace in streams]
                    rates = [mean(r[k] / r["probes"] for r in runs)
                             for k in ("correct", "evidence", "stale", "missing")]
                    yield (length, corrections, budget, policy, *rates)


if __name__ == "__main__":
    print("length,corrections,bytes,policy,correct,evidence,stale,missing")
    for length, corrections, budget, policy, *rates in sweep():
        print(length, corrections, budget, policy, *(f"{r:.6f}" for r in rates), sep=",")
