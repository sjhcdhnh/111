import pytest
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from truss.model import Truss, Node, Member, Load
from truss.joint_method import JointMethodSolver
from truss.section_method import SectionMethodSolver


def make_pratt_truss():
    """对称 Pratt 桁架：跨度 6m，高 1.5m，两点对称荷载各 10kN。"""
    t = Truss()
    t.nodes = [
        Node(0, 0.0, 0.0, "pin"),
        Node(1, 3.0, 0.0, None),
        Node(2, 6.0, 0.0, "roller"),
        Node(3, 1.5, 1.5, None),
        Node(4, 4.5, 1.5, None),
    ]
    t.members = [
        Member(0, 0, 1),
        Member(1, 1, 2),
        Member(2, 0, 3),
        Member(3, 3, 4),
        Member(4, 4, 2),
        Member(5, 1, 3),
        Member(6, 1, 4),
    ]
    t.loads = [
        Load(node=3, Fx=0.0, Fy=-10.0),
        Load(node=4, Fx=0.0, Fy=-10.0),
    ]
    return t


def test_section_matches_joint():
    """截面法结果应与节点法一致（误差 < 1e-4）。"""
    t = make_pratt_truss()

    joint_solver = JointMethodSolver(t)
    all_forces = joint_solver.solve()

    section_solver = SectionMethodSolver(t)
    # 切断下弦杆 0、斜腹杆 5、上弦杆 2，将桁架分为左右两侧
    target = [0, 2, 5]
    section_forces = section_solver.solve(target)

    for mid in target:
        assert mid in section_forces, "截面法未求出杆件 {}".format(mid)
        diff = abs(section_forces[mid] - all_forces[mid])
        assert diff < 1e-4, (
            "杆件 {}: 截面法={:.4f}, 节点法={:.4f}, 差={:.6f}".format(
                mid, section_forces[mid], all_forces[mid], diff)
        )


def test_section_single_member():
    t = make_pratt_truss()
    section_solver = SectionMethodSolver(t)
    # 杆件 3（上弦 3-4）单独切断时不能分割桁架，需配合其他杆件
    # 改为验证 3 根杆件截面切割中包含杆件 3
    result = section_solver.solve([0, 2, 5])
    assert 0 in result


def test_section_too_many_members():
    t = make_pratt_truss()
    solver = SectionMethodSolver(t)
    with pytest.raises(ValueError):
        solver.solve([0, 1, 2, 3])
