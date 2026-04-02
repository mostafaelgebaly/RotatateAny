import clr
import math

clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *

clr.AddReference('RevitServices')
from RevitServices.Persistence import DocumentManager
from RevitServices.Transactions import TransactionManager

doc = DocumentManager.Instance.CurrentDBDocument
view = doc.ActiveView

elements = UnwrapElement(IN[0])

# SETTINGS
ANGLE_TOL = 0.02  # ~1 degree tolerance (CRITICAL)
target_dir = view.UpDirection  # readable orientation


# ---------- HELPERS ----------

def get_center(el):
    loc = el.Location
    if hasattr(loc, "Point"):
        return loc.Point
    elif hasattr(loc, "Curve"):
        return loc.Curve.Evaluate(0.5, True)
    else:
        bbox = el.get_BoundingBox(None)
        if bbox:
            return bbox.Min.Add(bbox.Max).Multiply(0.5)
    return None


def signed_angle(v1, v2, axis):
    angle = v1.AngleTo(v2)
    cross = v1.CrossProduct(v2)
    if cross.DotProduct(axis) < 0:
        angle = -angle
    return angle


def is_aligned(v1, v2):
    return v1.AngleTo(v2) < ANGLE_TOL


# ---------- MAIN ----------

TransactionManager.Instance.EnsureInTransaction(doc)

rotated = []
skipped = []
debug = []

for el in elements:
    try:
        if not isinstance(el, FamilyInstance):
            skipped.append("Not family")
            continue

        pt = get_center(el)
        if not pt:
            skipped.append("No center")
            continue

        facing = el.FacingOrientation
        hand = el.HandOrientation

        # Stable rotation axis (IMPORTANT)
        axis = facing.CrossProduct(hand)

        if axis.GetLength() < 1e-6:
            skipped.append("Bad axis")
            continue

        axis = axis.Normalize()

        # ✅ HARD STOP if already aligned
        if is_aligned(facing, target_dir):
            continue

        # Signed angle → prevents oscillation
        angle = signed_angle(facing, target_dir, axis)

        # Clamp tiny angles (anti-drift)
        if abs(angle) < ANGLE_TOL:
            continue

        # Upside-down case → clean 180
        if facing.DotProduct(target_dir) < 0:
            angle = math.pi

        axis_line = Line.CreateBound(pt, pt.Add(axis))

        ElementTransformUtils.RotateElement(doc, el.Id, axis_line, angle)

        rotated.append(el)

    except Exception as e:
        debug.append(str(e))

TransactionManager.Instance.TransactionTaskDone()

OUT = {
    "rotated": rotated,
    "skipped": skipped,
    "debug": debug
}
