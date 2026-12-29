"""First-order labelled wiring estimates, independent of transistor bias."""

from .recognize import recognize

# OpenROAD-flow-scripts sky130hd/setRC.tcl. pF/um and kohm/um.
C = (1.499e-4, 1.72375e-4, 1.36233e-4, 2.14962e-4, 1.48128e-4, 1.54087e-4)
R = (7.176e-2, 1.20565e-3, 1.22132e-3, 1.66281e-4, 1.68093e-4, 1.83558e-5)


def estimate(path, driver_ohm=1000):
    result = {}
    lengths = recognize(path, wire_metrics=True)["lengths_um"]
    for name in ("Vp", "Vn", "Vout"):
        values = lengths[name]
        c = sum(x * y for x, y in zip(values, C)) * 1000
        r = sum(x * y for x, y in zip(values, R)) * 1000
        result[name] = dict(
            length_um=values, c_ff=c, series_ohm=r, tau_ps=(driver_ohm + r) * c / 1000
        )
    return result


if __name__ == "__main__":
    import json, sys

    print(json.dumps(estimate(sys.argv[1]), indent=2))
