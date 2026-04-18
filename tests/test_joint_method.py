import pytest
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from truss.model import Truss, Node, Member, Load
from truss.joint_method import JointMethodSolver


def make_simple_truss():
    """最简三角形桁架：节点 0(pin), 1(roller), 2(自由)，上部集中力。"""
    t = Truss()
    t.nodes = [
        Node(0, 0.0, 0.0, "pin"),
        Node(1, 4.0, 0.0, "roller"),
        Node(2, 2.0, 2.0, None),
    ]
    t.members = [
        Member(0, 0, 1),
        Member(1, 0, 2),
        Member(2, 1, 2),
    ]
    t.loads = [Load(node=2, Fx=0.0, Fy=-10.0)]
    return t


def test_reactions_equilibrium():
    t = make_simple_truss()
    solver = JointMethodSolver(t)
    solver._solve_reactions()
    r = solver.reactions

    sum_rx = sum(v[0] for v in r.values())
    sum_ry = sum(v[1] for v in r.values())
    assert abs(sum_rx + 0.0) < 1e-6, "ΣFx != 0: {}".format(sum_rx)
    assert abs(sum_ry + (-10.0)) < 1e-6, "ΣFy != 0: {}".format(sum_ry + (-10.0))


def test_joint_method_all_members_solved():
    t = make_simple_truss()
    solver = JointMethodSolver(t)
    forces = solver.solve()
    assert set(forces.keys()) == set(m.id for m in t.members)


def test_joint_method_force_sign():
    t = make_simple_truss()
    solver = JointMethodSolver(t)
    forces = solver.solve()

    assert forces[0] > 0, "下弦杆应为拉力"
    assert forces[1] < 0, "左斜杆应为压力"
    assert forces[2] < 0, "右斜杆应为压力"


def test_joint_method_node_equilibrium():
    import math
    t = make_simple_truss()
    solver = JointMethodSolver(t)
    forces = solver.solve()

    for node in t.nodes:
        fx, fy = solver._node_load(node.id)
        for m, other in t.members_at(node.id):
            n2 = t.node_by_id(other)
            angle = math.atan2(n2.y - node.y, n2.x - node.x)
            fx += forces[m.id] * math.cos(angle)
            fy += forces[m.id] * math.sin(angle)
        assert abs(fx) < 1e-6, "节点 {} Fx 不平衡: {}".format(node.id, fx)
        assert abs(fy) < 1e-6, "节点 {} Fy 不平衡: {}".format(node.id, fy)


def test_from_json(tmpdir):
    import json
    data = {
        "nodes": [
            {"id": 0, "x": 0.0, "y": 0.0, "support": "pin"},
            {"id": 1, "x": 4.0, "y": 0.0, "support": "roller"},
            {"id": 2, "x": 2.0, "y": 2.0, "support": None},
        ],
        "members": [
            {"id": 0, "start": 0, "end": 1},
            {"id": 1, "start": 0, "end": 2},
            {"id": 2, "start": 1, "end": 2},
        ],
        "loads": [{"node": 2, "Fx": 0.0, "Fy": -10.0}],
    }
    p = str(tmpdir.join("test.json"))
    with open(p, "w") as f:
        json.dump(data, f)
    t = Truss.from_json(p)
    assert len(t.nodes) == 3
    assert len(t.members) == 3
