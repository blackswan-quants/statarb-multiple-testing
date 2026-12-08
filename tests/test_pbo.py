import numpy as np
import pandas as pd

from statarb.pbo import pbo


def test_pbo_noise_and_edge() -> None:
    rng = np.random.default_rng(4)
    # pure noise: the in-sample best is a coin flip out of sample (one panel is noisy, so average 20)
    noise = [pbo(pd.DataFrame(rng.normal(0, 0.01, (1000, 30))), s=10)[0] for _ in range(20)]
    assert abs(np.mean(noise) - 0.5) < 0.1
    # one trial with a true annual Sharpe ratio of about 2.4: selected in sample and good out of sample
    r = rng.normal(0, 0.01, (1250, 30))
    r[:, 0] += 0.0015
    p, logits = pbo(pd.DataFrame(r), s=10)
    assert p < 0.05 and len(logits) == 252  # C(10, 5)
