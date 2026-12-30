"""Estimate [X, Y, Vx, Vy] with a Kalman filter [8] and match up to five observations."""

from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np


@dataclass
class Track:
    track_id: int
    state: np.ndarray
    covariance: np.ndarray
    last_seen: float
    detection: object
    hits: int = 1
    consecutive: int = 1
    confirmed: bool = False
    trail: list = field(default_factory=list)


def assignment(costs):
    """Match as many valid pairs as possible, then minimize their total cost (report §5.2)."""
    n, m = costs.shape

    @lru_cache(None)
    def solve(i, used):
        if i == n:
            return (0, 0.0, ())
        best = solve(i + 1, used)
        for j in range(m):
            if used & (1 << j) or not np.isfinite(costs[i, j]):
                continue
            count, cost, pairs = solve(i + 1, used | (1 << j))
            candidate = (count + 1, cost + float(costs[i, j]), ((i, j),) + pairs)
            if candidate[0] > best[0] or (candidate[0] == best[0] and candidate[1] < best[1]):
                best = candidate
        return best

    return solve(0, 0)[2]


class Tracker:
    def __init__(self, gate=65.0, max_missing=0.5):
        self.gate, self.max_missing = gate, max_missing
        self.tracks = []
        self.next_id = 1
        self.timestamp = None

    def update(self, detections, timestamp):
        if not np.isfinite(timestamp) or (
            self.timestamp is not None and timestamp <= self.timestamp
        ):
            raise ValueError("Frame timestamps must be finite and strictly increasing.")
        dt = (
            0 if self.timestamp is None else timestamp - self.timestamp
        )  # Elapsed seconds between observations
        self.timestamp = timestamp
        self.tracks = [t for t in self.tracks if timestamp - t.last_seen <= self.max_missing]
        F = np.array([[1, 0, dt, 0], [0, 1, 0, dt], [0, 0, 1, 0], [0, 0, 0, 1]], float)
        G = np.array([[dt * dt / 2, 0], [0, dt * dt / 2], [dt, 0], [0, dt]], float)
        H = np.eye(2, 4)
        R = np.eye(2) * 2.0
        for t in self.tracks:
            t.state = F @ t.state
            t.covariance = F @ t.covariance @ F.T + G @ G.T * 100
        cost = np.full((len(self.tracks), len(detections)), np.inf)
        for i, t in enumerate(self.tracks):
            for j, d in enumerate(detections):
                distance = np.linalg.norm(t.state[:2] - d.measurement.center)
                a, b = t.detection.measurement, d.measurement
                shape = max(abs(np.log(b.length / a.length)), abs(np.log(b.width / a.width)))
                if distance <= self.gate and shape < 0.5:
                    cost[i, j] = distance / self.gate + shape
        pairs = assignment(cost)
        matched_tracks, matched_detections = (
            set(),
            set(),
        )  # Only matched tracks receive a Kalman correction.
        for i, j in pairs:
            t, d = self.tracks[i], detections[j]
            K = np.linalg.solve(H @ t.covariance @ H.T + R, H @ t.covariance).T
            t.state += K @ (d.measurement.center - H @ t.state)
            A = np.eye(4) - K @ H
            t.covariance = A @ t.covariance @ A.T + K @ R @ K.T
            t.last_seen, t.detection = timestamp, d
            t.hits += 1
            t.consecutive += 1
            t.confirmed = t.confirmed or t.consecutive >= 3
            t.trail = (t.trail + [d.measurement.center.copy()])[-60:]
            matched_tracks.add(i)
            matched_detections.add(j)
        for i, t in enumerate(self.tracks):
            if i not in matched_tracks:
                t.consecutive = 0
        for j, d in enumerate(detections):
            if j not in matched_detections:
                m = d.measurement
                self.tracks.append(
                    Track(
                        self.next_id,
                        np.r_[m.center, 0.0, 0.0],
                        np.diag([4.0, 4.0, 100.0, 100.0]),
                        timestamp,
                        d,
                        trail=[m.center.copy()],
                    )
                )
                self.next_id += 1
        return self.tracks
