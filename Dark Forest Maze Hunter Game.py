import math
import os
import random
import csv
from collections import deque
from dataclasses import dataclass

import pygame

# =============================
# GLOBAL SETTINGS
# =============================
ROOM_N = 10
CELL_SIZE_TARGET = 26
HUD_H = 120

GRID_W = 3 * ROOM_N + 1
GRID_H = 3 * ROOM_N + 1

DEFAULT_VISION = 5
KILLS_INIT = 3

MIN_SEP_MANHATTAN = 5
MIN_DIST_FRIEND = 8
MIN_DIST_STATIC_ENEMY = 8
MIN_DIST_MAIN = 12

GRACE_SECONDS = 5.0
KILL_STUN_SECONDS = 1.0
REVEAL_SECONDS = 1.0

# Friend AI (play mode only)
FRIEND_MOVE_DELAY = 0.55
FRIEND_DANGER_DIST = 5
FRIEND_FREEZE_NEAR_PLAYER_DIST = 2

# Easy enemy AI
EASY_CHASE_RANGE = 7
EASY_MISTAKE_PROB = 0.30
EASY_PATROL_TURN_PROB = 0.15

# Maze modification: DFS + Loops
LOOP_RATE = 0.12

# Experiment
N_TRIALS = 5
BASE_SEED = 1337
MAX_TRIAL_TIME = 180.0
CSV_PATH = "experiment_results.csv"
PLOT_PATH = "experiment_plot.png"

# =============================
# COLORS
# =============================
WHITE = (240, 245, 255)
SOFT_WHITE = (220, 230, 255)
BLACK = (0, 0, 0)
HUD_BG = (8, 12, 28)
PANEL_BG = (6, 10, 26)
PANEL_EDGE = (170, 220, 255)
TEXT_MAIN = (235, 245, 255)
TEXT_SOFT = (190, 215, 255)
WALL_NEBULA_A = (100, 40, 140)
WALL_NEBULA_B = (40, 90, 180)
FLOOR_STAR = (12, 18, 40)
PLAYER_CORE = (225, 245, 255)
PLAYER_WING = (120, 200, 255)
PLANET_PALE = (215, 220, 230)
PLANET_GREEN = (80, 230, 120)
PLANET_RED = (245, 90, 90)
GOLD = (255, 215, 120)

# =============================
# MAZE DATA
# =============================
right_open = [[False for _ in range(ROOM_N)] for _ in range(ROOM_N)]
down_open = [[False for _ in range(ROOM_N)] for _ in range(ROOM_N)]
maze = [[0 for _ in range(GRID_W)] for _ in range(GRID_H)]  # 0=wall, 1=floor


# =============================
# MAZE GENERATION: DFS + LOOPS
# =============================
def generate_room_maze_dfs():
    for y in range(ROOM_N):
        for x in range(ROOM_N):
            right_open[y][x] = False
            down_open[y][x] = False

    visited = [[False for _ in range(ROOM_N)] for _ in range(ROOM_N)]
    stack = [(0, 0)]
    visited[0][0] = True

    while stack:
        x, y = stack[-1]
        cand = []
        if x > 0 and not visited[y][x - 1]:
            cand.append((-1, 0))
        if x < ROOM_N - 1 and not visited[y][x + 1]:
            cand.append((1, 0))
        if y > 0 and not visited[y - 1][x]:
            cand.append((0, -1))
        if y < ROOM_N - 1 and not visited[y + 1][x]:
            cand.append((0, 1))

        if not cand:
            stack.pop()
            continue

        dx, dy = random.choice(cand)
        nx, ny = x + dx, y + dy

        if dx == 1:
            right_open[y][x] = True
        elif dx == -1:
            right_open[y][x - 1] = True
        elif dy == 1:
            down_open[y][x] = True
        elif dy == -1:
            down_open[y - 1][x] = True

        visited[ny][nx] = True
        stack.append((nx, ny))


def add_loops(loop_rate=LOOP_RATE):
    candidates = []
    for y in range(ROOM_N):
        for x in range(ROOM_N):
            if x < ROOM_N - 1 and not right_open[y][x]:
                candidates.append(("R", x, y))
            if y < ROOM_N - 1 and not down_open[y][x]:
                candidates.append(("D", x, y))

    random.shuffle(candidates)
    open_count = int(len(candidates) * loop_rate)
    for i in range(open_count):
        t, x, y = candidates[i]
        if t == "R":
            right_open[y][x] = True
        else:
            down_open[y][x] = True


def build_real_maze():
    for y in range(GRID_H):
        for x in range(GRID_W):
            maze[y][x] = 0

    for ry in range(ROOM_N):
        for rx in range(ROOM_N):
            bx = 1 + rx * 3
            by = 1 + ry * 3

            maze[by][bx] = 1
            maze[by][bx + 1] = 1
            maze[by + 1][bx] = 1
            maze[by + 1][bx + 1] = 1

            if rx < ROOM_N - 1 and right_open[ry][rx]:
                door_x = bx + 2
                maze[by][door_x] = 1
                maze[by + 1][door_x] = 1

            if ry < ROOM_N - 1 and down_open[ry][rx]:
                door_y = by + 2
                maze[door_y][bx] = 1
                maze[door_y][bx + 1] = 1


# =============================
# GRAPH UTILS
# =============================
def neighbors4(x, y):
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        nx, ny = x + dx, y + dy
        if 0 <= nx < GRID_W and 0 <= ny < GRID_H and maze[ny][nx] == 1:
            yield nx, ny


def bfs_distances(start):
    sx, sy = start
    dist = [[-1 for _ in range(GRID_W)] for _ in range(GRID_H)]
    q = deque([(sx, sy)])
    dist[sy][sx] = 0
    while q:
        x, y = q.popleft()
        for nx, ny in neighbors4(x, y):
            if dist[ny][nx] == -1:
                dist[ny][nx] = dist[y][x] + 1
                q.append((nx, ny))
    return dist


def step_towards_bfs(chaser_pos, target_pos):
    cx, cy = chaser_pos
    tx, ty = target_pos
    dist = bfs_distances((tx, ty))
    if dist[cy][cx] == -1:
        return chaser_pos
    best = (cx, cy)
    best_d = dist[cy][cx]
    for nx, ny in neighbors4(cx, cy):
        d = dist[ny][nx]
        if d != -1 and d < best_d:
            best_d = d
            best = (nx, ny)
    return best


def manhattan(a, b):
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def in_vision(x, y, cx, cy, size):
    half = size // 2
    return abs(x - cx) <= half and abs(y - cy) <= half


def dir_from_to(ax, ay, bx, by, fallback):
    dx = bx - ax
    dy = by - ay
    if abs(dx) + abs(dy) == 0:
        return fallback
    if abs(dx) > abs(dy):
        return (1, 0) if dx > 0 else (-1, 0)
    return (0, 1) if dy > 0 else (0, -1)


def is_room_floor(x, y):
    return maze[y][x] == 1 and (x % 3 in (1, 2)) and (y % 3 in (1, 2))


def random_open_cell_room(occupied, max_tries=50000):
    for _ in range(max_tries):
        x = random.randrange(1, GRID_W - 1)
        y = random.randrange(1, GRID_H - 1)
        if (x, y) in occupied:
            continue
        if is_room_floor(x, y):
            return x, y
    for yy in range(1, GRID_H - 1):
        for xx in range(1, GRID_W - 1):
            if (xx, yy) not in occupied and is_room_floor(xx, yy):
                return xx, yy
    raise RuntimeError("No valid room floor cell.")


def pick_candidates(dist_map, occupied, player_pos, min_dist, vision_size, avoid_vision=True):
    px, py = player_pos
    cands = []
    for y in range(GRID_H):
        for x in range(GRID_W):
            if not is_room_floor(x, y):
                continue
            if (x, y) in occupied:
                continue
            d = dist_map[y][x]
            if d == -1 or d < min_dist:
                continue
            if avoid_vision and in_vision(x, y, px, py, vision_size):
                continue
            ok = True
            for ox, oy in occupied:
                if manhattan((x, y), (ox, oy)) < MIN_SEP_MANHATTAN:
                    ok = False
                    break
            if ok:
                cands.append((x, y))
    return cands


# =============================
# AI: FRIEND / ENEMY
# =============================
def friend_step(friend, enemies, player_pos):
    if not friend["alive"] or friend["found"] or friend["interacted"]:
        return
    fx, fy = friend["pos"]
    px, py = player_pos
    if manhattan((fx, fy), (px, py)) <= FRIEND_FREEZE_NEAR_PLAYER_DIST:
        return

    candidates = [(fx, fy)]
    candidates.extend(list(neighbors4(fx, fy)))

    chasing = [e for e in enemies if e["alive"] and e["chasing"]]
    if not chasing:
        friend["pos"] = random.choice(candidates)
        return

    min_d = min(manhattan((fx, fy), e["pos"]) for e in chasing)
    if min_d > FRIEND_DANGER_DIST:
        friend["pos"] = random.choice(candidates)
        return

    best = (fx, fy)
    best_score = -10**9
    for m in candidates:
        score = min(manhattan(m, e["pos"]) for e in chasing)
        if score > best_score:
            best_score = score
            best = m
    friend["pos"] = best


def enemy_step_easy(enemy, player_pos):
    ex, ey = enemy["pos"]
    px, py = player_pos

    if manhattan((ex, ey), (px, py)) <= EASY_CHASE_RANGE:
        neigh = list(neighbors4(ex, ey))
        if not neigh:
            return

        if random.random() < EASY_MISTAKE_PROB:
            nxt = random.choice(neigh)
            enemy["pos"] = nxt
            enemy["dir"] = dir_from_to(ex, ey, nxt[0], nxt[1], enemy["dir"])
            return

        best = (ex, ey)
        best_d = manhattan((ex, ey), (px, py))
        random.shuffle(neigh)
        for nx, ny in neigh:
            d = manhattan((nx, ny), (px, py))
            if d < best_d:
                best_d = d
                best = (nx, ny)
        enemy["pos"] = best
        enemy["dir"] = dir_from_to(ex, ey, best[0], best[1], enemy["dir"])
        return

    neigh = list(neighbors4(ex, ey))
    if not neigh:
        return

    if random.random() < EASY_PATROL_TURN_PROB or enemy.get("patrol_dir") is None:
        enemy["patrol_dir"] = random.choice([(1, 0), (-1, 0), (0, 1), (0, -1)])

    dx, dy = enemy["patrol_dir"]
    nx, ny = ex + dx, ey + dy
    if 0 <= nx < GRID_W and 0 <= ny < GRID_H and maze[ny][nx] == 1:
        enemy["pos"] = (nx, ny)
        enemy["dir"] = (dx, dy)
    else:
        enemy["patrol_dir"] = random.choice([(1, 0), (-1, 0), (0, 1), (0, -1)])


def enemy_step_hard(enemy, player_pos):
    ex, ey = enemy["pos"]
    tx, ty = step_towards_bfs((ex, ey), player_pos)
    enemy["dir"] = dir_from_to(ex, ey, tx, ty, enemy["dir"])
    enemy["pos"] = (tx, ty)


# =============================
# EXPERIMENT
# =============================
@dataclass
class Condition:
    difficulty: str
    policy: str


def visible_static_npcs(player_pos, friends, enemies, vision_size):
    px, py = player_pos
    vis_f = []
    for f in friends:
        if not f["alive"] or f["found"] or f["interacted"]:
            continue
        fx, fy = f["pos"]
        if in_vision(fx, fy, px, py, vision_size):
            vis_f.append(f)

    vis_e = []
    for e in enemies:
        if not e["alive"]:
            continue
        if not e.get("static", False):
            continue
        if e["interacted"]:
            continue
        ex, ey = e["pos"]
        if in_vision(ex, ey, px, py, vision_size):
            vis_e.append(e)

    return vis_f, vis_e


def any_chasing_caught(player_pos, enemies):
    for e in enemies:
        if e["alive"] and e.get("chasing", False) and e["pos"] == player_pos:
            return True
    return False


def choose_random_move(player_pos):
    px, py = player_pos
    neigh = list(neighbors4(px, py))
    if not neigh:
        return player_pos
    return random.choice(neigh)


def compute_stats(values):
    if not values:
        return 0.0, 0.0
    m = sum(values) / len(values)
    if len(values) < 2:
        return m, 0.0
    var = sum((x - m) ** 2 for x in values) / (len(values) - 1)
    return m, var ** 0.5


def run_single_trial(condition: Condition, seed: int):
    random.seed(seed)

    generate_room_maze_dfs()
    add_loops(LOOP_RATE)
    build_real_maze()

    occupied = set()
    px, py = random_open_cell_room(occupied)
    occupied.add((px, py))
    player_pos = (px, py)

    vision_size = DEFAULT_VISION
    kills_left = KILLS_INIT

    dist_map = bfs_distances(player_pos)

    friends = []
    for _ in range(5):
        cands = pick_candidates(dist_map, occupied, player_pos, MIN_DIST_FRIEND, vision_size, True)
        fx, fy = random.choice(cands) if cands else random_open_cell_room(occupied)
        occupied.add((fx, fy))
        friends.append({"pos": (fx, fy), "alive": True, "found": False, "interacted": False})

    enemies = []
    far_pos = None
    far_d = -1
    for y in range(GRID_H):
        for x in range(GRID_W):
            if not is_room_floor(x, y):
                continue
            if (x, y) in occupied:
                continue
            d = dist_map[y][x]
            if d == -1 or d < MIN_DIST_MAIN:
                continue
            if in_vision(x, y, px, py, vision_size):
                continue
            if d > far_d:
                far_d = d
                far_pos = (x, y)
    if far_pos is None:
        far_pos = random_open_cell_room(occupied)

    occupied.add(far_pos)
    enemies.append({
        "pos": far_pos, "dir": (0, -1), "alive": True,
        "static": False, "chasing": True, "interacted": True,
        "main": True, "patrol_dir": None
    })

    for _ in range(2):
        cands = pick_candidates(dist_map, occupied, player_pos, MIN_DIST_STATIC_ENEMY, vision_size, True)
        ex, ey = random.choice(cands) if cands else random_open_cell_room(occupied)
        occupied.add((ex, ey))
        enemies.append({
            "pos": (ex, ey), "dir": (0, -1), "alive": True,
            "static": True, "chasing": False, "interacted": False,
            "main": False, "patrol_dir": None
        })

    move_delay = 0.45 if condition.difficulty == "easy" else 0.20
    step_time = move_delay

    grace_until = GRACE_SECONDS
    kill_pause_until = 0.0

    t = 0.0
    while t < MAX_TRIAL_TIME:
        if any_chasing_caught(player_pos, enemies):
            return t, False

        vis_friends, vis_static_enemies = visible_static_npcs(player_pos, friends, enemies, vision_size)
        did_action = False

        if condition.policy == "cautious":
            if vis_static_enemies and kills_left > 0:
                target = min(vis_static_enemies, key=lambda obj: manhattan(obj["pos"], player_pos))
                target["alive"] = False
                target["interacted"] = True
                kills_left -= 1
                kill_pause_until = max(kill_pause_until, t + KILL_STUN_SECONDS)
                did_action = True
            else:
                if vis_friends or vis_static_enemies:
                    all_npcs = [("friend", f) for f in vis_friends] + [("enemy", e) for e in vis_static_enemies]
                    kind, obj = min(all_npcs, key=lambda kv: manhattan(kv[1]["pos"], player_pos))
                    if kind == "friend":
                        obj["found"] = True
                        obj["alive"] = False
                        obj["interacted"] = True
                        vision_size += 2
                    else:
                        obj["chasing"] = True
                        obj["static"] = False
                        obj["interacted"] = True
                    did_action = True
        else:
            if vis_friends or vis_static_enemies:
                all_npcs = [("friend", f) for f in vis_friends] + [("enemy", e) for e in vis_static_enemies]
                kind, obj = min(all_npcs, key=lambda kv: manhattan(kv[1]["pos"], player_pos))
                if kind == "friend":
                    obj["found"] = True
                    obj["alive"] = False
                    obj["interacted"] = True
                    vision_size += 2
                else:
                    obj["chasing"] = True
                    obj["static"] = False
                    obj["interacted"] = True
                did_action = True

        if not did_action:
            player_pos = choose_random_move(player_pos)

        if t >= max(grace_until, kill_pause_until):
            for en in enemies:
                if not en["alive"] or not en["chasing"]:
                    continue
                if condition.difficulty == "easy":
                    enemy_step_easy(en, player_pos)
                else:
                    enemy_step_hard(en, player_pos)

        if any_chasing_caught(player_pos, enemies):
            return min(MAX_TRIAL_TIME, t + step_time), False

        t += step_time

    return MAX_TRIAL_TIME, True


def run_experiments_collect():
    conditions = [
        Condition("easy", "friendly"),
        Condition("easy", "cautious"),
        Condition("hard", "friendly"),
        Condition("hard", "cautious"),
    ]

    key_order = [("easy", "friendly"), ("easy", "cautious"), ("hard", "friendly"), ("hard", "cautious")]
    grouped = {k: [] for k in key_order}
    capped_grouped = {k: [] for k in key_order}

    rows = []
    for cond in conditions:
        for trial in range(1, N_TRIALS + 1):
            seed = BASE_SEED + trial
            t_catch, capped = run_single_trial(cond, seed)
            rows.append([cond.difficulty, cond.policy, trial, seed, float(t_catch), int(capped)])
            grouped[(cond.difficulty, cond.policy)].append(float(t_catch))
            capped_grouped[(cond.difficulty, cond.policy)].append(bool(capped))

    stats = {}
    for k in key_order:
        mean, std = compute_stats(grouped[k])
        stats[k] = {"times": grouped[k], "capped": capped_grouped[k], "mean": mean, "std": std}

    return rows, stats


def save_results(rows, stats):
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["difficulty", "policy", "trial", "seed", "time_to_catch_sec", "capped"])
        for d, p, trial, seed, t, capped in rows:
            w.writerow([d, p, trial, seed, round(t, 3), capped])

    try:
        import matplotlib.pyplot as plt
        key_order = [("easy", "friendly"), ("easy", "cautious"), ("hard", "friendly"), ("hard", "cautious")]
        means = [stats[k]["mean"] for k in key_order]
        stds = [stats[k]["std"] for k in key_order]
        labels = [f"{d}\n{p}" for d, p in key_order]

        plt.figure()
        plt.bar(range(len(labels)), means, yerr=stds)
        plt.xticks(range(len(labels)), labels)
        plt.ylabel("Time to catch (s)")
        plt.title(f"Time-to-catch comparison (N={N_TRIALS}, cap={MAX_TRIAL_TIME:.0f}s)")
        plt.tight_layout()
        plt.savefig(PLOT_PATH, dpi=200)
        plt.close()
    except Exception:
        pass


# =============================
# VISUAL HELPERS
# =============================
def make_starfield_surface(size, seed=1234):
    rng = random.Random(seed)
    surf = pygame.Surface(size)
    w, h = size

    for y in range(h):
        t = y / max(1, h - 1)
        r = int(4 + 8 * t)
        g = int(8 + 12 * t)
        b = int(18 + 36 * t)
        pygame.draw.line(surf, (r, g, b), (0, y), (w, y))

    for _ in range(14):
        cx = rng.randrange(w)
        cy = rng.randrange(h)
        rr = rng.randrange(90, 240)
        col = rng.choice([
            (42, 70, 160, 28),
            (82, 40, 150, 26),
            (30, 110, 140, 24),
            (130, 60, 170, 20),
        ])
        neb = pygame.Surface((rr * 2, rr * 2), pygame.SRCALPHA)
        pygame.draw.circle(neb, col, (rr, rr), rr)
        surf.blit(neb, (cx - rr, cy - rr))

    for _ in range(max(700, (w * h) // 1800)):
        x = rng.randrange(w)
        y = rng.randrange(h)
        r = rng.choice((1, 1, 1, 2))
        c = rng.choice([
            (180, 200, 255),
            (210, 225, 255),
            (255, 235, 210),
            (150, 180, 255),
        ])
        pygame.draw.circle(surf, c, (x, y), r)

    for _ in range(36):
        x = rng.randrange(w)
        y = rng.randrange(h)
        rr = rng.choice((2, 2, 3, 4))
        glow = pygame.Surface((rr * 8, rr * 8), pygame.SRCALPHA)
        gc = rng.choice([
            (120, 180, 255, 46),
            (255, 220, 170, 42),
            (220, 180, 255, 38),
        ])
        pygame.draw.circle(glow, gc, (rr * 4, rr * 4), rr * 3)
        surf.blit(glow, (x - rr * 4, y - rr * 4))
        pygame.draw.circle(surf, (245, 248, 255), (x, y), rr)
        pygame.draw.line(surf, (255, 255, 255), (x - rr * 3, y), (x + rr * 3, y), 1)
        pygame.draw.line(surf, (255, 255, 255), (x, y - rr * 3), (x, y + rr * 3), 1)

    return surf


def draw_wrapped_text(surface, text, font, color, rect, line_gap=5):
    x, y, w, h = rect
    words = text.split()
    lines = []
    current = ""
    for word in words:
        test = word if not current else current + " " + word
        if font.size(test)[0] <= w:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)

    max_lines = max(0, h // (font.get_linesize() + line_gap))
    yy = y
    for line in lines[:max_lines]:
        surface.blit(font.render(line, True, color), (x, yy))
        yy += font.get_linesize() + line_gap
    return yy


def draw_panel(surface, rect, radius=22, width=3):
    pygame.draw.rect(surface, PANEL_BG, rect, border_radius=radius)
    pygame.draw.rect(surface, PANEL_EDGE, rect, width, border_radius=radius)


def draw_spaceship(surface, cx, cy, cell_size, direction):
    r = max(8, cell_size // 2)
    ship = pygame.Surface((r * 4, r * 4), pygame.SRCALPHA)
    scx = ship.get_width() // 2
    scy = ship.get_height() // 2

    body = [
        (scx, scy - int(1.35 * r)),
        (scx - int(0.42 * r), scy - int(0.15 * r)),
        (scx - int(0.34 * r), scy + int(0.95 * r)),
        (scx + int(0.34 * r), scy + int(0.95 * r)),
        (scx + int(0.42 * r), scy - int(0.15 * r)),
    ]
    fin_left = [
        (scx - int(0.34 * r), scy + int(0.35 * r)),
        (scx - int(1.05 * r), scy + int(0.95 * r)),
        (scx - int(0.42 * r), scy + int(0.95 * r)),
    ]
    fin_right = [
        (scx + int(0.34 * r), scy + int(0.35 * r)),
        (scx + int(1.05 * r), scy + int(0.95 * r)),
        (scx + int(0.42 * r), scy + int(0.95 * r)),
    ]
    flame = [
        (scx, scy + int(1.55 * r)),
        (scx - int(0.22 * r), scy + int(0.95 * r)),
        (scx + int(0.22 * r), scy + int(0.95 * r)),
    ]

    glow = pygame.Surface((r * 4, r * 4), pygame.SRCALPHA)
    pygame.draw.ellipse(
        glow,
        (120, 220, 255, 45),
        (scx - int(1.2 * r), scy - int(1.55 * r), int(2.4 * r), int(3.2 * r)),
    )
    ship.blit(glow, (0, 0))

    pygame.draw.polygon(ship, (255, 170, 90), flame)
    pygame.draw.polygon(ship, PLAYER_WING, fin_left)
    pygame.draw.polygon(ship, PLAYER_WING, fin_right)
    pygame.draw.polygon(ship, PLAYER_CORE, body)
    pygame.draw.polygon(
        ship,
        (180, 200, 220),
        [
            (scx, scy - int(1.35 * r)),
            (scx - int(0.16 * r), scy - int(0.85 * r)),
            (scx + int(0.16 * r), scy - int(0.85 * r)),
        ],
    )
    pygame.draw.circle(ship, (80, 200, 255), (scx, scy - int(0.25 * r)), max(3, cell_size // 7))
    pygame.draw.circle(ship, (220, 245, 255), (scx - int(0.18 * r), scy - int(0.42 * r)), max(1, cell_size // 14))

    rot_map = {(0, -1): 0, (1, 0): -90, (0, 1): 180, (-1, 0): 90}
    rotated = pygame.transform.smoothscale(ship, ship.get_size())
    rotated = pygame.transform.rotate(rotated, rot_map.get(direction, 0))
    rect = rotated.get_rect(center=(cx, cy))
    surface.blit(rotated, rect.topleft)


def draw_planet(surface, cx, cy, cell_size, color, pulse=0.0):
    r = max(7, int(cell_size * (0.34 + 0.02 * pulse)))
    glow_r = r + 5
    glow = pygame.Surface((glow_r * 2 + 6, glow_r * 2 + 6), pygame.SRCALPHA)
    pygame.draw.circle(glow, (*color, 55), (glow_r + 3, glow_r + 3), glow_r)
    surface.blit(glow, (cx - glow_r - 3, cy - glow_r - 3))

    base = color
    shade = tuple(max(0, int(c * 0.72)) for c in color)
    hi = tuple(min(255, int(c + (255 - c) * 0.35)) for c in color)

    pygame.draw.circle(surface, base, (cx, cy), r)
    pygame.draw.circle(surface, shade, (cx + r // 3, cy + r // 4), max(3, int(r * 0.78)))
    pygame.draw.circle(surface, hi, (cx - r // 4, cy - r // 4), max(3, int(r * 0.7)))

    crater_col = tuple(max(0, int(c * 0.62)) for c in color)
    for ox, oy, rr in [(-0.2, -0.05, 0.18), (0.22, -0.18, 0.14), (0.15, 0.22, 0.16), (-0.28, 0.2, 0.12)]:
        pygame.draw.circle(
            surface,
            crater_col,
            (cx + int(ox * r * 2), cy + int(oy * r * 2)),
            max(2, int(r * rr)),
        )
    pygame.draw.circle(surface, (255, 255, 255), (cx - r // 3, cy - r // 3), max(1, r // 6), 1)


def draw_nebula_wall(surface, rect):
    x, y, w, h = rect
    pygame.draw.rect(surface, (34, 24, 58), rect)

    cloud = pygame.Surface((w, h), pygame.SRCALPHA)
    blobs = [
        ((0.25, 0.35), 0.38, (170, 110, 220, 78)),
        ((0.52, 0.55), 0.45, (120, 170, 255, 74)),
        ((0.78, 0.38), 0.34, (210, 140, 230, 66)),
        ((0.55, 0.22), 0.26, (255, 210, 255, 40)),
        ((0.35, 0.72), 0.28, (150, 210, 255, 36)),
    ]
    for (fx, fy), scale, col in blobs:
        rx = int(w * fx)
        ry = int(h * fy)
        rr = max(3, int(min(w, h) * scale))
        pygame.draw.circle(cloud, col, (rx, ry), rr)
    if w >= 6 and h >= 6:
        pygame.draw.ellipse(cloud, (255, 255, 255, 18), (w * 0.05, h * 0.28, w * 0.7, h * 0.28))
        pygame.draw.ellipse(cloud, (255, 255, 255, 12), (w * 0.18, h * 0.52, w * 0.6, h * 0.22))
    surface.blit(cloud, (x, y))
    pygame.draw.rect(surface, (95, 115, 165), rect, 1)


# =============================
# PLAY MODE HELPERS
# =============================
def spawn_explosion(explosions, grid_pos, now, color):
    explosions.append({
        "pos": grid_pos,
        "start": now,
        "end": now + 0.55,
        "color": color,
    })


def draw_explosions(surface, explosions, now, cell, offset_y):
    alive = []
    for ex in explosions:
        if now >= ex["end"]:
            continue
        alive.append(ex)
        t = (now - ex["start"]) / max(1e-6, (ex["end"] - ex["start"]))
        gx, gy = ex["pos"]
        cx = gx * cell + cell // 2
        cy = gy * cell + offset_y + cell // 2
        base_r = max(4, int(cell * (0.15 + 0.55 * t)))

        glow = pygame.Surface((cell * 3, cell * 3), pygame.SRCALPHA)
        gc = (*ex["color"], max(0, int(120 * (1 - t))))
        pygame.draw.circle(glow, gc, (glow.get_width() // 2, glow.get_height() // 2), max(6, int(cell * (0.55 + t))))
        surface.blit(glow, (cx - glow.get_width() // 2, cy - glow.get_height() // 2))

        for ang in range(0, 360, 45):
            rad = math.radians(ang)
            dist = int(cell * (0.15 + 0.65 * t))
            px = cx + int(math.cos(rad) * dist)
            py = cy + int(math.sin(rad) * dist)
            rr = max(2, int(cell * (0.08 + 0.08 * (1 - t))))
            pygame.draw.circle(surface, ex["color"], (px, py), rr)

        pygame.draw.circle(surface, (255, 245, 220), (cx, cy), max(2, int(base_r * 0.55)))
        pygame.draw.circle(surface, ex["color"], (cx, cy), base_r, 2)

    explosions[:] = alive


def create_reveal_fields(kind):
    return {
        "display": "pale",
        "display_until": 0.0,
        "pending_activate": False,
        "kind": kind,
    }


def find_interact_target_in_vision(player, friends, enemies, vision_size):
    px, py = player["pos"]

    for e in enemies:
        if not e["alive"]:
            continue
        if not e.get("static", False):
            continue
        if e["interacted"]:
            continue
        ex, ey = e["pos"]
        if in_vision(ex, ey, px, py, vision_size):
            return ("enemy", e)

    for f in friends:
        if not f["alive"] or f["found"] or f["interacted"]:
            continue
        fx, fy = f["pos"]
        if in_vision(fx, fy, px, py, vision_size):
            return ("friend", f)

    return None


def resolve_timed_states(game, now):
    for f in game["friends"]:
        if f.get("display_until", 0.0) and now >= f["display_until"]:
            if f["display"] == "green":
                f["alive"] = False
                f["display"] = "pale"
            f["display_until"] = 0.0

    for e in game["enemies"]:
        if e.get("display_until", 0.0) and now >= e["display_until"]:
            if e["display"] == "red":
                e["display"] = "pale"
                e["display_until"] = 0.0
                if e.get("pending_activate", False):
                    e["pending_activate"] = False
                    e["chasing"] = True
                    e["static"] = False
            else:
                e["display_until"] = 0.0


def all_friends_resolved(friends):
    return all((f["found"] or not f["alive"]) for f in friends)


def start_game_play(diff):
    difficulty = diff
    move_delay = 0.45 if diff == "easy" else 0.20
    vision_size = DEFAULT_VISION
    kills_left = KILLS_INIT

    generate_room_maze_dfs()
    add_loops(LOOP_RATE)
    build_real_maze()

    occupied = set()
    px, py = random_open_cell_room(occupied)
    occupied.add((px, py))
    player = {"pos": (px, py), "dir": (0, -1)}

    dist_map = bfs_distances((px, py))

    friends = []
    for _ in range(5):
        cands = pick_candidates(dist_map, occupied, (px, py), MIN_DIST_FRIEND, vision_size, True)
        fx, fy = random.choice(cands) if cands else random_open_cell_room(occupied)
        occupied.add((fx, fy))
        friend = {"pos": (fx, fy), "alive": True, "found": False, "interacted": False}
        friend.update(create_reveal_fields("friend"))
        friends.append(friend)

    enemies = []
    far_pos = None
    far_d = -1
    for y in range(GRID_H):
        for x in range(GRID_W):
            if not is_room_floor(x, y):
                continue
            if (x, y) in occupied:
                continue
            d = dist_map[y][x]
            if d == -1 or d < MIN_DIST_MAIN:
                continue
            if in_vision(x, y, px, py, vision_size):
                continue
            if d > far_d:
                far_d = d
                far_pos = (x, y)
    if far_pos is None:
        far_pos = random_open_cell_room(occupied)

    occupied.add(far_pos)
    main_enemy = {
        "pos": far_pos, "dir": (0, -1), "alive": True,
        "static": False, "chasing": True, "interacted": True,
        "main": True, "patrol_dir": None
    }
    main_enemy.update(create_reveal_fields("enemy"))
    enemies.append(main_enemy)

    for _ in range(2):
        cands = pick_candidates(dist_map, occupied, (px, py), MIN_DIST_STATIC_ENEMY, vision_size, True)
        ex, ey = random.choice(cands) if cands else random_open_cell_room(occupied)
        occupied.add((ex, ey))
        e = {
            "pos": (ex, ey), "dir": (0, -1), "alive": True,
            "static": True, "chasing": False, "interacted": False,
            "main": False, "patrol_dir": None
        }
        e.update(create_reveal_fields("enemy"))
        enemies.append(e)

    now = pygame.time.get_ticks() / 1000.0
    grace_end = now + GRACE_SECONDS
    pause_until = 0.0

    return {
        "difficulty": difficulty,
        "move_delay": move_delay,
        "vision_size": vision_size,
        "kills_left": kills_left,
        "player": player,
        "friends": friends,
        "enemies": enemies,
        "grace_end": grace_end,
        "pause_until": pause_until,
        "game_over": False,
        "win": False,
        "last_player_move": 0.0,
        "last_enemy_move": 0.0,
        "last_friend_move": 0.0,
        "explosions": [],
    }


# =============================
# RESULTS PAGE CHART + SCROLLING TIMES
# =============================
def draw_bar_chart(surface, rect, key_order, stats, font):
    x, y, w, h = rect
    pygame.draw.rect(surface, PANEL_BG, rect, border_radius=16)
    pygame.draw.rect(surface, PANEL_EDGE, rect, 2, border_radius=16)

    means = [stats[k]["mean"] for k in key_order]
    stds = [stats[k]["std"] for k in key_order]

    max_val = 1.0
    for m, s in zip(means, stds):
        max_val = max(max_val, m + s)
    max_val *= 1.1

    pad_l, pad_r, pad_t, pad_b = 44, 12, 28, 56
    plot_x = x + pad_l
    plot_y = y + pad_t
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    title = font.render("Mean time-to-catch (bars) with Std Dev (error bars)", True, TEXT_MAIN)
    surface.blit(title, (x + 10, y + 6))

    for frac in (0.0, 0.5, 1.0):
        yy = plot_y + int(plot_h * (1.0 - frac))
        pygame.draw.line(surface, (80, 110, 150), (plot_x, yy), (plot_x + plot_w, yy), 1)
        val = frac * max_val
        lab = font.render(f"{val:.1f}", True, TEXT_MAIN)
        surface.blit(lab, (x + 4, yy - lab.get_height() // 2))

    n = len(key_order)
    gap = max(8, plot_w // (n * 8))
    bar_w = (plot_w - gap * (n + 1)) // n
    bar_w = max(10, bar_w)

    for i, k in enumerate(key_order):
        m = stats[k]["mean"]
        s = stats[k]["std"]

        bx = plot_x + gap + i * (bar_w + gap)
        bh = int((m / max_val) * plot_h)
        by = plot_y + (plot_h - bh)

        pygame.draw.rect(surface, SOFT_WHITE, (bx, by, bar_w, bh), 0, border_radius=5)

        err = int((s / max_val) * plot_h)
        midx = bx + bar_w // 2
        top = max(plot_y, by - err)
        bot = min(plot_y + plot_h, by + err)
        pygame.draw.line(surface, TEXT_MAIN, (midx, top), (midx, bot), 2)
        pygame.draw.line(surface, TEXT_MAIN, (midx - 6, top), (midx + 6, top), 2)
        pygame.draw.line(surface, TEXT_MAIN, (midx - 6, bot), (midx + 6, bot), 2)

        d, p = k
        l1 = font.render(d, True, TEXT_MAIN)
        l2 = font.render(p, True, TEXT_MAIN)
        surface.blit(l1, (bx + bar_w // 2 - l1.get_width() // 2, plot_y + plot_h + 6))
        surface.blit(l2, (bx + bar_w // 2 - l2.get_width() // 2, plot_y + plot_h + 6 + l1.get_height()))


def slice_with_scroll(s, start, width):
    if start < 0:
        start = 0
    if start > max(0, len(s) - 1):
        start = max(0, len(s) - 1)
    return s[start:start + width]


# =============================
# MAIN LOOP
# =============================
def main():
    pygame.init()
    info = pygame.display.Info()
    max_w = info.current_w - 120
    max_h = info.current_h - 120

    cell = min(CELL_SIZE_TARGET, max_w // GRID_W, (max_h - HUD_H) // GRID_H)
    cell = max(14, cell)

    screen_w = GRID_W * cell
    screen_h = GRID_H * cell + HUD_H

    screen = pygame.display.set_mode((screen_w, screen_h))
    pygame.display.set_caption("Cosmic Maze Rescue")
    clock = pygame.time.Clock()

    def pick_font(size, bold=False, mono=False):
        choices = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "PingFang SC", "Arial Unicode MS"]
        if mono:
            choices = ["Consolas", "Courier New"] + choices
        for name in choices:
            f = pygame.font.SysFont(name, size, bold=bold)
            if f:
                return f
        return pygame.font.SysFont(None, size, bold=bold)

    font = pick_font(22)
    font_mono = pick_font(20, mono=True)
    big_font = pick_font(42, bold=True)

    starfield_bg = make_starfield_surface((screen_w, screen_h), seed=2026)

    pygame.event.set_grab(False)
    pygame.mouse.set_visible(True)
    pygame.key.stop_text_input()

    STATE_MENU = 0
    STATE_PLAY = 1
    STATE_OVER = 2
    STATE_RESULTS = 3

    state = STATE_MENU
    game = None

    exp_rows = None
    exp_stats = None
    exp_saved_notice = ""

    prev_q = prev_e = prev_r = prev_s = False
    prev_left = prev_right = prev_home = prev_end = False

    times_scroll = 0
    TIMES_VIEW_WIDTH = 46
    SCROLL_STEP = 12

    key_order = [("easy", "friendly"), ("easy", "cautious"), ("hard", "friendly"), ("hard", "cautious")]

    def draw_menu():
        screen.blit(starfield_bg, (0, 0))

        title_font_1 = pick_font(42, bold=True)
        title_font_2 = pick_font(50, bold=True)
        section_font = pick_font(24, bold=True)
        body_font = pick_font(17)
        small_font = pick_font(14)

        shade = pygame.Surface((screen_w, screen_h), pygame.SRCALPHA)
        shade.fill((4, 8, 20, 82))
        screen.blit(shade, (0, 0))

        content_x = 44
        content_w = screen_w - 88

        title_top = 42
        title_h = 148
        title_bg = pygame.Surface((content_w, title_h), pygame.SRCALPHA)
        title_bg.fill((3, 10, 28, 120))
        screen.blit(title_bg, (content_x, title_top))

        t1 = title_font_1.render("Dark Forest", True, TEXT_MAIN)
        t2 = title_font_2.render("Maze Hunter Game", True, TEXT_MAIN)
        subtitle = body_font.render(".", True, TEXT_SOFT)

        screen.blit(t1, (screen_w // 2 - t1.get_width() // 2, title_top + 16))
        screen.blit(t2, (screen_w // 2 - t2.get_width() // 2, title_top + 26 + t1.get_height()))
        screen.blit(subtitle, (screen_w // 2 - subtitle.get_width() // 2, title_top + 108))

        modes = pygame.Rect(content_x, 214, content_w, 122)
        background = pygame.Rect(content_x, 354, content_w, 132)
        gameplay = pygame.Rect(content_x, 504, content_w, 190)

        for panel in (modes, background, gameplay):
            block = pygame.Surface((panel.w, panel.h), pygame.SRCALPHA)
            block.fill((3, 10, 28, 118))
            screen.blit(block, panel.topleft)

        y = modes.y + 12
        screen.blit(section_font.render("Game Modes", True, TEXT_MAIN), (modes.x + 14, y))
        y += 36
        mode_lines = [
            "Press 1: Easy Mode | local chase, slower enemy speed, random mistakes.",
            "Press 2: Hard Mode | BFS shortest-path chase, faster and stronger pressure.",
            "Press 3: Experiment Mode | automatic trials with data and chart results.",
        ]
        for line in mode_lines:
            y = draw_wrapped_text(
                screen, line, body_font, TEXT_SOFT,
                (modes.x + 14, y, modes.w - 28, 28), line_gap=3
            )
            y += 4

        y = background.y + 12
        screen.blit(section_font.render("Design Background", True, TEXT_MAIN), (background.x + 14, y))
        y += 38
        bg_text = (
            "This game is inspired by the idea of the Dark Forest. "
            "When information is unclear, will you choose kindness and trust an unidentified character, "
            "or remove a possible threat first? "
            "In the dark forest, who is the hunter, and who is the prey?"
        )
        draw_wrapped_text(
            screen, bg_text, body_font, TEXT_SOFT,
            (background.x + 14, y, background.w - 28, 84), line_gap=4
        )

        y = gameplay.y + 12
        screen.blit(section_font.render("How to Play", True, TEXT_MAIN), (gameplay.x + 14, y))
        y += 34
        play_lines = [
            "Move with W, A, S, D or the Arrow keys.",
            "Press Q to identify a pale moon inside your vision range.",
            "Green means friend. It glows for 1 second and then disappears.",
            "Red means enemy. It turns pale again and then starts chasing you.",
            "Press E to eliminate a visible NPC. You only have 3 eliminations total.",
            "Find or remove all friend NPCs to win. Press R to return to the menu.",
        ]
        for line in play_lines:
            y = draw_wrapped_text(
                screen, line, body_font, TEXT_SOFT,
                (gameplay.x + 14, y, gameplay.w - 28, 28), line_gap=3
            )
            y += 2

        footer = small_font.render("Press 1, 2, or 3 to start.", True, TEXT_SOFT)
        screen.blit(footer, (screen_w // 2 - footer.get_width() // 2, screen_h - 24))

    def draw_results_page():
        nonlocal times_scroll
        screen.blit(starfield_bg, (0, 0))
        margin = 20
        footer_h = 86
        chart_h = 250
        header_h = HUD_H

        draw_panel(screen, pygame.Rect(10, 8, screen_w - 20, screen_h - 16), radius=18)
        screen.blit(big_font.render("Experiment Results", True, TEXT_MAIN), (margin, 18))
        screen.blit(
            font.render(
                f"N={N_TRIALS} | Metric: time-to-catch | cap={MAX_TRIAL_TIME:.0f}s (CAP if not caught)",
                True,
                TEXT_MAIN,
            ),
            (margin, 70),
        )

        footer_y = screen_h - footer_h
        screen.blit(font.render("Press S to save CSV/plot | Press R to menu", True, TEXT_MAIN), (margin, footer_y + 8))
        screen.blit(font.render("Times: use left/right to scroll, Home=begin, End=end", True, TEXT_MAIN), (margin, footer_y + 32))
        if exp_saved_notice:
            screen.blit(font.render(exp_saved_notice[:110], True, TEXT_SOFT), (margin, footer_y + 56))

        chart_rect = (margin, footer_y - chart_h - 10, screen_w - margin * 2, chart_h)
        draw_bar_chart(screen, chart_rect, key_order, exp_stats, font)

        table_top = header_h + 10
        table_bottom = chart_rect[1] - 10
        y = table_top

        header = "Condition            Times (s)                                Mean   Std"
        screen.blit(font_mono.render(header, True, TEXT_MAIN), (margin, y))
        y += 24
        screen.blit(font_mono.render("-" * len(header), True, TEXT_MAIN), (margin, y))
        y += 24

        longest = 0
        for d, p in key_order:
            times = exp_stats[(d, p)]["times"]
            caps = exp_stats[(d, p)]["capped"]
            s = ", ".join(f"{t:.2f}{'(CAP)' if c else ''}" for t, c in zip(times, caps))
            longest = max(longest, len(s))
        times_scroll = max(0, min(times_scroll, max(0, longest - TIMES_VIEW_WIDTH)))

        max_y = table_bottom
        for d, p in key_order:
            if y >= max_y - 26:
                break

            times = exp_stats[(d, p)]["times"]
            caps = exp_stats[(d, p)]["capped"]
            mean = exp_stats[(d, p)]["mean"]
            std = exp_stats[(d, p)]["std"]

            full_times = ", ".join(f"{t:.2f}{'(CAP)' if c else ''}" for t, c in zip(times, caps))
            times_win = slice_with_scroll(full_times, times_scroll, TIMES_VIEW_WIDTH)

            cond_name = f"{d:<4} + {p:<8}"
            line = f"{cond_name:<20} {times_win:<46} {mean:6.2f} {std:6.2f}"
            screen.blit(font_mono.render(line, True, TEXT_MAIN), (margin, y))
            y += 26

        if y < max_y - 24:
            screen.blit(font.render(f"(Times window offset = {times_scroll} chars)", True, TEXT_SOFT), (margin, y))

    running = True
    while running:
        clock.tick(60)
        pygame.event.pump()
        now = pygame.time.get_ticks() / 1000.0

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        pressed = pygame.key.get_pressed()

        q = pressed[pygame.K_q]
        e = pressed[pygame.K_e]
        r = pressed[pygame.K_r]
        s = pressed[pygame.K_s]

        left = pressed[pygame.K_LEFT]
        right = pressed[pygame.K_RIGHT]
        home = pressed[pygame.K_HOME]
        end = pressed[pygame.K_END]

        q_down = q and not prev_q
        e_down = e and not prev_e
        r_down = r and not prev_r
        s_down = s and not prev_s
        prev_q, prev_e, prev_r, prev_s = q, e, r, s

        left_down = left and not prev_left
        right_down = right and not prev_right
        home_down = home and not prev_home
        end_down = end and not prev_end
        prev_left, prev_right, prev_home, prev_end = left, right, home, end

        if state == STATE_MENU:
            draw_menu()
            if pressed[pygame.K_1]:
                game = start_game_play("easy")
                state = STATE_PLAY
            elif pressed[pygame.K_2]:
                game = start_game_play("hard")
                state = STATE_PLAY
            elif pressed[pygame.K_3]:
                exp_rows, exp_stats = run_experiments_collect()
                try:
                    save_results(exp_rows, exp_stats)
                    exp_saved_notice = f"Saved: {os.path.abspath(CSV_PATH)} | {os.path.abspath(PLOT_PATH)}"
                except Exception:
                    exp_saved_notice = f"Saved CSV: {os.path.abspath(CSV_PATH)}"
                times_scroll = 0
                state = STATE_RESULTS

        elif state == STATE_RESULTS:
            if left_down:
                times_scroll = max(0, times_scroll - SCROLL_STEP)
            if right_down:
                times_scroll += SCROLL_STEP
            if home_down:
                times_scroll = 0
            if end_down:
                times_scroll = 10**9

            if s_down and exp_rows is not None and exp_stats is not None:
                try:
                    save_results(exp_rows, exp_stats)
                    exp_saved_notice = f"Saved: {os.path.abspath(CSV_PATH)} | {os.path.abspath(PLOT_PATH)}"
                except Exception:
                    exp_saved_notice = f"Saved CSV: {os.path.abspath(CSV_PATH)}"

            if r_down:
                state = STATE_MENU
                game = None

            if exp_stats is not None:
                draw_results_page()

        elif state == STATE_OVER:
            if r_down:
                state = STATE_MENU
                game = None

        elif state == STATE_PLAY and game is not None:
            if not game["game_over"]:
                resolve_timed_states(game, now)
                interact = find_interact_target_in_vision(
                    game["player"], game["friends"], game["enemies"], game["vision_size"]
                )

                if interact is not None:
                    kind, obj = interact
                    if q_down:
                        if kind == "friend":
                            obj["found"] = True
                            obj["interacted"] = True
                            obj["display"] = "green"
                            obj["display_until"] = now + REVEAL_SECONDS
                            game["vision_size"] += 2
                        else:
                            obj["interacted"] = True
                            obj["display"] = "red"
                            obj["display_until"] = now + REVEAL_SECONDS
                            obj["pending_activate"] = True

                    if e_down and game["kills_left"] > 0 and obj["alive"]:
                        game["kills_left"] -= 1
                        obj["alive"] = False
                        obj["interacted"] = True
                        if kind == "friend":
                            obj["found"] = False
                        spawn_explosion(
                            game["explosions"],
                            obj["pos"],
                            now,
                            GOLD if kind == "friend" else PLANET_RED,
                        )
                        game["pause_until"] = max(game["pause_until"], now + KILL_STUN_SECONDS)

                up = pressed[pygame.K_w] or pressed[pygame.K_UP]
                leftk = pressed[pygame.K_a]
                downk = pressed[pygame.K_s] or pressed[pygame.K_DOWN]
                rightk = pressed[pygame.K_d]

                if now - game["last_player_move"] >= game["move_delay"]:
                    px, py = game["player"]["pos"]
                    nx, ny = px, py
                    moved = False

                    if up:
                        ny -= 1
                        game["player"]["dir"] = (0, -1)
                        moved = True
                    elif downk:
                        ny += 1
                        game["player"]["dir"] = (0, 1)
                        moved = True
                    elif leftk:
                        nx -= 1
                        game["player"]["dir"] = (-1, 0)
                        moved = True
                    elif rightk:
                        nx += 1
                        game["player"]["dir"] = (1, 0)
                        moved = True

                    if moved and 0 <= nx < GRID_W and 0 <= ny < GRID_H and maze[ny][nx] == 1:
                        game["player"]["pos"] = (nx, ny)
                    if moved:
                        game["last_player_move"] = now

                if now - game["last_friend_move"] >= FRIEND_MOVE_DELAY:
                    px, py = game["player"]["pos"]
                    for fobj in game["friends"]:
                        if fobj["alive"] and (not fobj["found"]) and (not fobj["interacted"]):
                            friend_step(fobj, game["enemies"], (px, py))
                    game["last_friend_move"] = now

                if now - game["last_enemy_move"] >= game["move_delay"]:
                    freeze_until = max(game["grace_end"], game["pause_until"])
                    if now >= freeze_until:
                        px, py = game["player"]["pos"]
                        for en in game["enemies"]:
                            if not en["alive"] or not en["chasing"]:
                                continue
                            if game["difficulty"] == "easy":
                                enemy_step_easy(en, (px, py))
                            else:
                                enemy_step_hard(en, (px, py))
                    game["last_enemy_move"] = now

                ppos = game["player"]["pos"]
                for en in game["enemies"]:
                    if en["alive"] and en["chasing"] and en["pos"] == ppos:
                        game["game_over"] = True
                        game["win"] = False
                        state = STATE_OVER
                        break

                if all_friends_resolved(game["friends"]):
                    game["game_over"] = True
                    game["win"] = True
                    state = STATE_OVER

            screen.blit(starfield_bg, (0, 0))
            pygame.draw.rect(screen, HUD_BG, (0, 0, screen_w, HUD_H))
            pygame.draw.line(screen, PANEL_EDGE, (0, HUD_H), (screen_w, HUD_H), 2)

            px, py = game["player"]["pos"]
            for yy in range(GRID_H):
                for xx in range(GRID_W):
                    rect = (xx * cell, yy * cell + HUD_H, cell, cell)
                    visible = in_vision(xx, yy, px, py, game["vision_size"])
                    if visible and maze[yy][xx] == 1:
                        floor_overlay = pygame.Surface((cell, cell), pygame.SRCALPHA)
                        floor_overlay.fill((12, 18, 42, 80))
                        screen.blit(floor_overlay, (xx * cell, yy * cell + HUD_H))
                        if (xx + yy) % 2 == 0:
                            pygame.draw.circle(
                                screen,
                                (170, 205, 255),
                                (xx * cell + cell // 2, yy * cell + HUD_H + cell // 2),
                                1,
                            )
                        if (xx * 3 + yy) % 5 == 0:
                            pygame.draw.circle(
                                screen,
                                (255, 226, 185),
                                (xx * cell + cell // 3, yy * cell + HUD_H + cell // 3),
                                1,
                            )
                    else:
                        pygame.draw.rect(screen, BLACK, rect)
                    if visible and maze[yy][xx] == 0:
                        draw_nebula_wall(screen, rect)

            pulse = math.sin(now * 5.0) * 0.5 + 0.5
            for fobj in game["friends"]:
                if not fobj["alive"]:
                    continue
                fx, fy = fobj["pos"]
                if in_vision(fx, fy, px, py, game["vision_size"]):
                    color = PLANET_PALE if fobj["display"] == "pale" else PLANET_GREEN
                    draw_planet(screen, fx * cell + cell // 2, fy * cell + HUD_H + cell // 2, cell, color, pulse)

            for en in game["enemies"]:
                if not en["alive"]:
                    continue
                ex, ey = en["pos"]
                if in_vision(ex, ey, px, py, game["vision_size"]):
                    color = PLANET_RED if en["display"] == "red" else PLANET_PALE
                    draw_planet(screen, ex * cell + cell // 2, ey * cell + HUD_H + cell // 2, cell, color, pulse)

            draw_spaceship(
                screen,
                px * cell + cell // 2,
                py * cell + HUD_H + cell // 2,
                cell,
                game["player"]["dir"],
            )
            draw_explosions(screen, game["explosions"], now, cell, HUD_H)

            found_count = sum(1 for fobj in game["friends"] if fobj["found"])
            removed_count = sum(1 for fobj in game["friends"] if not fobj["alive"])
            screen.blit(font.render(f"Difficulty: {game['difficulty']}  Speed: {game['move_delay']}s/step", True, TEXT_MAIN), (10, 10))
            screen.blit(font.render(f"Friends Found: {found_count}/5  Resolved: {removed_count}/5", True, TEXT_MAIN), (10, 32))
            screen.blit(font.render(f"Eliminations Left (E): {game['kills_left']}", True, TEXT_MAIN), (10, 54))
            screen.blit(font.render(f"Vision: {game['vision_size']}x{game['vision_size']}", True, TEXT_MAIN), (10, 76))

            if state == STATE_PLAY and not game["game_over"]:
                interact = find_interact_target_in_vision(
                    game["player"], game["friends"], game["enemies"], game["vision_size"]
                )
                if interact is not None:
                    screen.blit(font.render("Pale planet in sight! Press Q (identify) or E (eliminate)", True, TEXT_MAIN), (10, 98))
                else:
                    screen.blit(font.render("Goal: find or remove all friends before hunters catch you.", True, TEXT_MAIN), (10, 98))

            if state == STATE_OVER:
                msg = "YOU WIN!" if game["win"] else "GAME OVER"
                screen.blit(big_font.render(msg, True, TEXT_MAIN), (10, HUD_H + 10))
                screen.blit(font.render("Press R to return to menu", True, TEXT_MAIN), (10, HUD_H + 60))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()