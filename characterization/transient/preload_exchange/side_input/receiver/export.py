"""Export signed timing differences in femtoseconds. Round only for presentation."""

import csv
import io
from fractions import Fraction as F

from . import effects, verify
from . import experiment as ex


def table(data, result):
    out = io.StringIO()
    rows = csv.writer(out, lineterminator="\n")
    rows.writerow(
        [
            "case",
            "step_ps",
            "target_fs",
            *(
                name + "_" + kind + "_fs"
                for name in effects.MODELS
                for kind in ("estimate", "error", "absolute")
            ),
            "shape_at_slew_0_fs",
            "shape_at_slew_1_fs",
            "slew_at_shape_0_fs",
            "slew_at_shape_1_fs",
            "shape_fs",
            "slew_fs",
            "interaction_fs",
            *("delay_" + kind + "_fs" for kind in ex.SHAPES),
        ]
    )
    for name, row in sorted(result["pairs"].items()):
        for grid, (step, _) in ex.SETTINGS.items():
            block = row[grid]
            values = [row["target_fs"]]
            for method in effects.MODELS:
                item = block["predictions"][method]
                for field in ("estimate_fs", "error_fs", "absolute_fs"):
                    values.append(item[field] if item is not None else None)
            fx = block["contrasts_fs"]
            values.extend(fx["shape_at_slew"] + fx["slew_at_shape"])
            values.extend(fx[k] for k in ("shape", "slew", "interaction"))
            values.extend(
                data["intervals"][f"shape-{name}-{key}-{grid}"]["interval_fs"]
                for key in ex.SHAPES
            )
            rows.writerow(
                [
                    name,
                    step,
                    *["" if n is None else f"{float(F(n)):.3f}" for n in values],
                ]
            )
    return out.getvalue()


if __name__ == "__main__":
    print(table(*verify.check()), end="")
