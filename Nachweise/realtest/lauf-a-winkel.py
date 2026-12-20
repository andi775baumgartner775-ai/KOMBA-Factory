import sys
from build123d import *

def winkel(B=40.0, T=30.0, H=30.0, s=4.0, r=3.0, d=4.5):
    base = Box(B, T, s, align=(Align.MIN, Align.MIN, Align.MIN))
    steg = Box(B, s, H, align=(Align.MIN, Align.MIN, Align.MIN))
    part = base + steg
    # Innenkante: Linie bei y=s, z=s entlang X
    inner = part.edges().filter_by(Axis.X).filter_by(lambda e: abs(e.center().Y - s) < 1e-6 and abs(e.center().Z - s) < 1e-6)
    part = fillet(inner, r)
    for x in (B / 4, 3 * B / 4):
        part -= Cylinder(d / 2, 3 * s, align=(Align.CENTER, Align.CENTER, Align.CENTER)).locate(Location((x, 17, s / 2)))
        part -= Cylinder(d / 2, 3 * s, rotation=(90, 0, 0)).locate(Location((x, s / 2, 19)))
    return part

if __name__ == "__main__":
    B = float(sys.argv[1]) if len(sys.argv) > 1 else 40
    p = winkel(B)
    bb = p.bounding_box()
    print("Volumen", round(p.volume, 3), "BBox", round(bb.size.X, 3), round(bb.size.Y, 3), round(bb.size.Z, 3), "gueltig", p.is_valid)
    export_stl(p, f"winkel_{int(B)}.stl")
