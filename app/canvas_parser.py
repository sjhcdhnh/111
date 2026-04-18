import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from truss.model import Node, Member, Load, Truss

SNAP_THRESHOLD_PX = 15


def truss_from_dict(data: dict) -> Truss:
    truss = Truss()
    for n in data["nodes"]:
        truss.nodes.append(Node(n["id"], n["x"], n["y"], n.get("support")))
    for m in data["members"]:
        truss.members.append(Member(m["id"], m["start"], m["end"]))
    for lo in data.get("loads", []):
        truss.loads.append(Load(lo["node"], lo.get("Fx", 0.0), lo.get("Fy", 0.0)))
    return truss


def snap_to_grid(cx: float, cy: float, scale_px: float,
                 origin_x: float, origin_y: float, threshold: float = None):
    """Snap canvas pixel (cx, cy) to nearest grid point. Returns (snapped_x, snapped_y)."""
    if threshold is None:
        threshold = scale_px * 0.4
    gx = round((cx - origin_x) / scale_px) * scale_px + origin_x
    gy = round((cy - origin_y) / scale_px) * scale_px + origin_y
    if math.hypot(cx - gx, cy - gy) <= threshold:
        return gx, gy
    return cx, cy


def parse_canvas_to_truss(objects: list, scale: float, canvas_height: float,
                           node_properties: dict,
                           origin_x: float = None, origin_y: float = None) -> Truss:
    """Convert st_canvas json_data objects into a Truss instance."""
    if not objects:
        return Truss()

    scale_px = scale  # alias for clarity

    # Default origin: bottom-left corner with one-cell margin
    if origin_x is None:
        origin_x = scale_px
    if origin_y is None:
        origin_y = canvas_height - scale_px

    # Collect nodes from circle objects, snapping to grid
    node_centers = []  # list of (snapped_cx, snapped_cy, obj_idx)
    for idx, obj in enumerate(objects):
        if obj.get("type") != "circle":
            continue
        cx = obj.get("left", 0) + obj.get("radius", 8)
        cy = obj.get("top", 0) + obj.get("radius", 8)
        # Snap node position to nearest grid point
        cx, cy = snap_to_grid(cx, cy, scale_px, origin_x, origin_y)
        node_centers.append((cx, cy, idx))

    if not node_centers:
        return Truss()

    truss = Truss()
    obj_idx_to_node_id = {}
    for node_id, (cx, cy, obj_idx) in enumerate(node_centers):
        x_model = (cx - origin_x) / scale_px
        y_model = (origin_y - cy) / scale_px
        props = node_properties.get(node_id, {})
        support = props.get("support", None)
        if support in ("None", "", "无"):
            support = None
        elif support == "固定铰":
            support = "pin"
        elif support == "滚动":
            support = "roller"
        node = Node(node_id, round(x_model, 4), round(y_model, 4), support)
        truss.nodes.append(node)
        obj_idx_to_node_id[obj_idx] = node_id

    # Build snap list for member end-point snapping (prefer nodes, fall back to grid)
    snap_list = [(cx, cy, i) for i, (cx, cy, _) in enumerate(node_centers)]

    # Apply loads from node_properties
    for node_id, props in node_properties.items():
        fx = props.get("Fx", 0.0)
        fy = props.get("Fy", 0.0)
        if abs(fx) > 1e-12 or abs(fy) > 1e-12:
            truss.loads.append(Load(node_id, fx, fy))

    # Collect members from line objects
    node_snap_threshold = max(SNAP_THRESHOLD_PX, scale_px * 0.35)
    existing_pairs = set()
    member_id = 0
    for obj in objects:
        if obj.get("type") != "line":
            continue
        x1 = obj.get("x1", obj.get("left", 0))
        y1 = obj.get("y1", obj.get("top", 0))
        x2 = obj.get("x2", x1)
        y2 = obj.get("y2", y1)

        # Snap endpoints: first try existing nodes, then grid
        start = _snap_to_node(x1, y1, snap_list, node_snap_threshold)
        if start is None:
            x1s, y1s = snap_to_grid(x1, y1, scale_px, origin_x, origin_y)
            start = _snap_to_node(x1s, y1s, snap_list, node_snap_threshold)

        end = _snap_to_node(x2, y2, snap_list, node_snap_threshold)
        if end is None:
            x2s, y2s = snap_to_grid(x2, y2, scale_px, origin_x, origin_y)
            end = _snap_to_node(x2s, y2s, snap_list, node_snap_threshold)

        if start is None or end is None or start == end:
            continue

        pair = (min(start, end), max(start, end))
        if pair in existing_pairs:
            continue
        existing_pairs.add(pair)

        truss.members.append(Member(member_id, start, end))
        member_id += 1

    return truss


def _snap_to_node(px: float, py: float, snap_list: list, threshold: float):
    best_dist = threshold
    best_id = None
    for cx, cy, nid in snap_list:
        dist = math.hypot(px - cx, py - cy)
        if dist < best_dist:
            best_dist = dist
            best_id = nid
    return best_id
