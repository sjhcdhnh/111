import json


class Node(object):
    def __init__(self, id, x, y, support=None):
        self.id = id
        self.x = x
        self.y = y
        self.support = support  # "pin", "roller", None


class Member(object):
    def __init__(self, id, start, end):
        self.id = id
        self.start = start
        self.end = end


class Load(object):
    def __init__(self, node, Fx=0.0, Fy=0.0):
        self.node = node
        self.Fx = Fx
        self.Fy = Fy


class Truss(object):
    def __init__(self):
        self.nodes = []
        self.members = []
        self.loads = []

    def node_by_id(self, nid):
        for n in self.nodes:
            if n.id == nid:
                return n
        raise ValueError("Node {} not found".format(nid))

    def members_at(self, nid):
        """Return (member, other_node_id) for all members connected to node nid."""
        result = []
        for m in self.members:
            if m.start == nid:
                result.append((m, m.end))
            elif m.end == nid:
                result.append((m, m.start))
        return result

    @classmethod
    def from_json(cls, path):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        truss = cls()
        for n in data["nodes"]:
            truss.nodes.append(Node(**n))
        for m in data["members"]:
            truss.members.append(Member(**m))
        for lo in data.get("loads", []):
            truss.loads.append(Load(**lo))
        return truss

    def to_json(self, path):
        data = {
            "nodes": [{"id": n.id, "x": n.x, "y": n.y, "support": n.support} for n in self.nodes],
            "members": [{"id": m.id, "start": m.start, "end": m.end} for m in self.members],
            "loads": [{"node": lo.node, "Fx": lo.Fx, "Fy": lo.Fy} for lo in self.loads],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
