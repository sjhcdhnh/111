import math
import numpy as np
from .model import Truss
from .joint_method import JointMethodSolver


class SectionMethodSolver(object):
    """
    截面法求解器：用截面切断目标杆件，对子结构建立平衡方程直接求解。
    适合只需求少数指定杆件内力的情况。
    """

    def __init__(self, truss):
        self.truss = truss
        self._reactions = {}

    def _ensure_reactions(self):
        if not self._reactions:
            solver = JointMethodSolver(self.truss)
            solver._solve_reactions()
            self._reactions = solver.reactions

    def solve(self, member_ids):
        self._ensure_reactions()
        t = self.truss

        cut_members = [m for m in t.members if m.id in member_ids]
        if not cut_members:
            raise ValueError("未找到杆件 {}".format(member_ids))
        if len(cut_members) > 3:
            raise ValueError("截面法一次最多切断 3 根杆件")

        cut_member_ids = set(member_ids)
        all_nids = set(n.id for n in t.nodes)

        # BFS 从每个节点出发，不穿越被切断的杆件，找到各个连通子图
        visited = set()
        components = []
        for start_node in t.nodes:
            if start_node.id in visited:
                continue
            comp = set()
            queue = [start_node.id]
            while queue:
                cur = queue.pop()
                if cur in comp:
                    continue
                comp.add(cur)
                for m, other in t.members_at(cur):
                    if m.id in cut_member_ids:
                        continue
                    if other not in comp:
                        queue.append(other)
            visited |= comp
            components.append(comp)

        if len(components) < 2:
            raise ValueError("截断杆件未将桁架分为两个子结构，请检查截面选取")

        # 选节点数最少的子结构
        side = min(components, key=lambda c: len(c))

        def ext_force(nid):
            rx, ry = self._reactions.get(nid, (0.0, 0.0))
            for lo in t.loads:
                if lo.node == nid:
                    rx += lo.Fx
                    ry += lo.Fy
            return rx, ry

        sum_fx = sum(ext_force(n)[0] for n in side)
        sum_fy = sum(ext_force(n)[1] for n in side)

        ref_nid = next(iter(side))
        ref = t.node_by_id(ref_nid)
        # M_z = (x - xref)*Fy - (y - yref)*Fx
        sum_m = sum(
            (t.node_by_id(n).x - ref.x) * ext_force(n)[1]
            - (t.node_by_id(n).y - ref.y) * ext_force(n)[0]
            for n in side
        )

        # 对每根被切断的杆件，确定方向（从子结构节点指向外部节点）
        A_rows = []
        for m in cut_members:
            if m.start in side:
                inner, outer = m.start, m.end
            else:
                inner, outer = m.end, m.start
            n_in = t.node_by_id(inner)
            n_out = t.node_by_id(outer)
            angle = math.atan2(n_out.y - n_in.y, n_out.x - n_in.x)
            cos_a, sin_a = math.cos(angle), math.sin(angle)
            # M_z = (x-xref)*Fy - (y-yref)*Fx
            mx = (n_in.x - ref.x) * sin_a - (n_in.y - ref.y) * cos_a
            A_rows.append([cos_a, sin_a, mx])

        n = len(cut_members)
        # 构建 3×n 系数矩阵（行: ΣFx, ΣFy, ΣM; 列: 各未知力）
        A = np.array([[A_rows[j][i] for j in range(n)] for i in range(3)])
        b = np.array([-sum_fx, -sum_fy, -sum_m])

        if n == 1:
            idx = int(np.argmax(np.abs(A[:, 0])))
            if abs(A[idx, 0]) < 1e-12:
                raise ValueError("方程系数为零，无法用此截面求解")
            F = np.array([b[idx] / A[idx, 0]])
        elif n == 2:
            rows = sorted(range(3), key=lambda i: float(np.linalg.norm(A[i, :])), reverse=True)[:2]
            A2 = A[rows, :]
            b2 = b[rows]
            F = np.linalg.solve(A2, b2)
        else:
            F = np.linalg.solve(A, b)

        return {m.id: float(F[i]) for i, m in enumerate(cut_members)}
