import math
import numpy as np
from .model import Truss


class JointMethodSolver(object):
    """
    节点法求解器：逐节点列平衡方程，求解所有杆件轴力。
    约定：轴力为正表示拉力，负表示压力。
    """

    def __init__(self, truss):
        self.truss = truss
        self.reactions = {}   # node_id -> (Rx, Ry)
        self.forces = {}      # member_id -> axial force

    def solve(self):
        self._solve_reactions()
        self._solve_joints()
        return self.forces

    def _solve_reactions(self):
        """整体平衡求支座反力。支持一个固定铰支座(pin) + 一个滚动支座(roller)。"""
        t = self.truss
        pin_nodes = [n for n in t.nodes if n.support == "pin"]
        roller_nodes = [n for n in t.nodes if n.support == "roller"]

        if len(pin_nodes) != 1 or len(roller_nodes) != 1:
            raise ValueError("当前仅支持：一个固定铰支座 + 一个滚动支座的静定桁架")

        pin = pin_nodes[0]
        roller = roller_nodes[0]

        sum_fx = sum(lo.Fx for lo in t.loads)
        sum_fy = sum(lo.Fy for lo in t.loads)
        # M_z = (x - xp)*Fy - (y - yp)*Fx  (逆时针为正)
        sum_m_pin = sum(
            (t.node_by_id(lo.node).x - pin.x) * lo.Fy
            - (t.node_by_id(lo.node).y - pin.y) * lo.Fx
            for lo in t.loads
        )

        dx = roller.x - pin.x
        if abs(dx) < 1e-12:
            raise ValueError("固定铰支座与滚动支座的 x 坐标相同，无法求解")

        Ry_roller = -sum_m_pin / dx
        Rx_pin = -sum_fx
        Ry_pin = -sum_fy - Ry_roller

        self.reactions[pin.id] = (Rx_pin, Ry_pin)
        self.reactions[roller.id] = (0.0, Ry_roller)

    def _node_load(self, nid):
        """返回节点上的外力（含支座反力）之和。"""
        fx, fy = self.reactions.get(nid, (0.0, 0.0))
        for lo in self.truss.loads:
            if lo.node == nid:
                fx += lo.Fx
                fy += lo.Fy
        return fx, fy

    def _solve_joints(self):
        """从已知度最低的节点开始，逐节点求解杆件轴力。"""
        t = self.truss
        solved = {}        # member_id -> force

        max_iter = (len(t.members) + 1) * len(t.nodes)
        for _ in range(max_iter):
            if len(solved) == len(t.members):
                break
            progress = False
            for node in t.nodes:
                unknowns = [(m, other) for m, other in t.members_at(node.id)
                            if m.id not in solved]
                if len(unknowns) == 0 or len(unknowns) > 2:
                    continue

                # 已知力（外力 + 已求杆件对该节点的作用）
                fx_known, fy_known = self._node_load(node.id)
                for m, other in t.members_at(node.id):
                    if m.id in solved:
                        n2 = t.node_by_id(other)
                        angle = math.atan2(n2.y - node.y, n2.x - node.x)
                        fx_known += solved[m.id] * math.cos(angle)
                        fy_known += solved[m.id] * math.sin(angle)

                # 构建方向余弦矩阵
                dirs = []
                for m, other in unknowns:
                    n2 = t.node_by_id(other)
                    angle = math.atan2(n2.y - node.y, n2.x - node.x)
                    dirs.append((math.cos(angle), math.sin(angle)))

                if len(unknowns) == 1:
                    cos_a, sin_a = dirs[0]
                    if abs(cos_a) > abs(sin_a):
                        f = -fx_known / cos_a
                    else:
                        f = -fy_known / sin_a
                    solved[unknowns[0][0].id] = f
                    progress = True
                else:
                    A_mat = np.array([[dirs[0][0], dirs[1][0]],
                                      [dirs[0][1], dirs[1][1]]])
                    b_vec = np.array([-fx_known, -fy_known])
                    try:
                        F = np.linalg.solve(A_mat, b_vec)
                        solved[unknowns[0][0].id] = F[0]
                        solved[unknowns[1][0].id] = F[1]
                        progress = True
                    except np.linalg.LinAlgError:
                        continue

            if not progress:
                break

        self.forces = solved
