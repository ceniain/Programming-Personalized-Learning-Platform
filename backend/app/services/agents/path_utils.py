"""路径裁剪常量与拓扑排序工具：独立模块，避免 planner 与 path_service 循环导入。"""

from collections import defaultdict, deque

MASTERED_THRESHOLD = 90
REMEDIAL_THRESHOLD = 30


def topological_sort(kp_ids: list[int], edges: list[tuple[int, int]]) -> list[int]:
    """Kahn 算法拓扑排序；有环时回退为原顺序。"""
    indegree = {k: 0 for k in kp_ids}
    adj: dict[int, list[int]] = defaultdict(list)
    for f, t in edges:
        if f in indegree and t in indegree:
            adj[f].append(t)
            indegree[t] += 1
    q = deque([k for k in kp_ids if indegree[k] == 0])
    order: list[int] = []
    while q:
        node = q.popleft()
        order.append(node)
        for nxt in adj[node]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                q.append(nxt)
    return order if len(order) == len(kp_ids) else list(kp_ids)
