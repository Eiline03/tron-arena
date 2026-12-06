import asyncio
import json
from collections import Counter


WIDTH, HEIGHT = 38, 18
STARTS = [(3, 3, 1, 0), (34, 14, -1, 0), (34, 3, 0, 1), (3, 14, 0, -1)]
DIRS = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}
players = {}
trail = {}
phase = 'lobby'
capacity = 2
host = None
round_no = 0
winner = None
countdown_until = 0
speed = 'normal'
SPEEDS = {'easy': 0.30, 'normal': 0.16, 'hard': 0.10}
goal = 3
INITIAL_TAIL = 8
TAIL_GROWTH = 4
GROWTH_INTERVAL = 5
winner_id = None
match_over = False
round_started = 0
elapsed = 0
crashes = []
next_step = 0


def start():
    global phase, round_no, winner, countdown_until, winner_id, match_over, elapsed
    if match_over:
        for p in players.values():
            p['score'] = 0
        round_no = 0
    match_over = False
    winner_id = None
    elapsed = 0
    crashes.clear()
    trail.clear()
    round_no += 1
    winner = None

    for i, p in players.items():
        x, y, dx, dy = STARTS[i - 1]
        p.update(x=x, y=y, d=(dx, dy), pending=None, alive=True, ready=False)
        trail[x, y] = i

    phase = 'countdown'
    countdown_until = asyncio.get_running_loop().time() + 3


def finish_if_needed():
    global phase, winner, winner_id, match_over, elapsed
    alive = [p for p in players.values() if p['alive']]

    if len(alive) <= 1:
        phase = 'finished'
        elapsed = int(asyncio.get_running_loop().time() - round_started)
        winner = alive[0]['name'] if alive else None
        if alive:
            alive[0]['score'] += 1
            winner_id = next(i for i, p in players.items() if p is alive[0])
            match_over = alive[0]['score'] >= goal


def tail_limit():
    return INITIAL_TAIL + (elapsed // GROWTH_INTERVAL) * TAIL_GROWTH


def decay_trails():
    """Remove old cells in traversal order, keeping live heads occupied."""
    cells_by_player = {}

    for cell, owner in trail.items():
        cells_by_player.setdefault(owner, []).append(cell)

    for owner, cells in cells_by_player.items():
        player = players.get(owner)

        if player is not None and player['alive']:
            # The occupied cells include the head plus the tail.
            excess = max(0, len(cells) - tail_limit() - 1)
        else:
            # A defeated or disconnected player's trail fades one cell per step.
            excess = 1

        for cell in cells[:excess]:
            del trail[cell]


def step():
    targets = {}
    for i, p in players.items():
        if not p['alive']:
            continue
        if p['pending'] is not None:
            p['d'] = p['pending']
            p['pending'] = None
        dx, dy = p['d']
        targets[i] = (p['x'] + dx, p['y'] + dy)

    counts = Counter(targets.values())
    for i, (x, y) in targets.items():
        p = players[i]
        if (not (0 <= x < WIDTH and 0 <= y < HEIGHT)
                or (x, y) in trail or counts[x, y] > 1):
            p['alive'] = False
            crashes.append([p['x'], p['y'], i])
        else:
            p.update(x=x, y=y)
            trail[x, y] = i

    decay_trails()
    finish_if_needed()


def state(i):
    remaining = max(0, countdown_until - asyncio.get_running_loop().time())
    return dict(
        you=i, host=host, capacity=capacity, phase=phase,
        round=round_no, winner=winner, countdown=int(remaining + 0.999),
        width=WIDTH, height=HEIGHT, speed=speed, goal=goal,
        winner_id=winner_id, match_over=match_over, elapsed=elapsed, crashes=crashes,
        trail=[[x, y, v] for (x, y), v in trail.items()],
        players=[dict(id=k, **{a: p[a] for a in
                 ('name', 'x', 'y', 'alive', 'ready', 'score', 'd')})
                 for k, p in sorted(players.items())]
    )


async def send_error(writer, message):
    writer.write((json.dumps({'error': message}) + '\n').encode())
    await writer.drain()


async def handle(reader, writer):
    global phase, capacity, host, winner, speed, goal, match_over, winner_id, round_no, elapsed
    i = None
    try:
        line = await asyncio.wait_for(reader.readline(), timeout=10)
        hello = json.loads(line)
        name = hello.get('name', '')
        if not isinstance(name, str) or not name or len(name) > 12 or not all(
            c.isascii() and (c.isalnum() or c in '_-') for c in name
        ):
            await send_error(writer, 'Use 1-12 Latin letters, digits, _ or -.')
            return
        if phase in ('playing', 'countdown') or len(players) >= capacity:
            await send_error(writer, 'Arena full or round in progress.')
            return
        if any(p['name'].lower() == name.lower() for p in players.values()):
            await send_error(writer, 'Nickname already taken.')
            return
        i = next(k for k in range(1, 5) if k not in players)
        if not players:
            host = i
            requested = hello.get('capacity', 2)
            capacity = requested if requested in (2, 3, 4) else 2
        x, y, *_ = STARTS[i - 1]
        players[i] = dict(writer=writer, name=name, x=x, y=y,
                          alive=False, ready=False, score=0, d=(1, 0), pending=None)
        while line := await reader.readline():
            cmd = line.decode(errors='ignore').strip()
            p = players[i]
            if cmd.startswith('ping '):
                writer.write((json.dumps({'pong': cmd[5:]}) + '\n').encode())
                continue
            if cmd == 'quit':
                break
            if cmd == 'ready' and phase in ('lobby', 'finished'):
                p['ready'] = not p['ready']
            elif (cmd in DIRS and phase == 'playing' and p['alive']
                  and p['pending'] is None):
                d = DIRS[cmd]
                if d != tuple(-v for v in p['d']):
                    p['pending'] = d
            elif i == host and phase in ('lobby', 'finished') and (cmd.startswith('speed ') or cmd.startswith('goal ')):
                kind, value = cmd.split(' ', 1)
                if kind == 'speed' and value in SPEEDS:
                    speed = value
                elif kind == 'goal' and value in ('3', '5') and (phase == 'lobby' or match_over):
                    goal = int(value)
                for player in players.values():
                    player['ready'] = False
            elif cmd.startswith('capacity ') and i == host and phase in ('lobby', 'finished'):
                value = cmd.split()[-1]
                if value in ('2', '3', '4') and int(value) >= len(players):
                    capacity = int(value)
                    for player in players.values():
                        player['ready'] = False
    except (OSError, ValueError, TimeoutError, AttributeError):
        pass
    finally:
        if i is not None:
            players.pop(i, None)
            if host == i:
                host = next(iter(players), None)
            if phase == 'playing':
                finish_if_needed()
            elif phase == 'countdown':
                phase = 'lobby'
                trail.clear()
                for p in players.values():
                    p.update(alive=False, ready=False)
            if not players:
                phase = 'lobby'
                trail.clear()
                winner = None
                capacity = 2
                speed = 'normal'
                goal = 3
                match_over = False
                winner_id = None
                round_no = 0
                elapsed = 0
                crashes.clear()
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass


async def loop():
    global phase, round_started, next_step, elapsed
    while True:
        now = asyncio.get_running_loop().time()
        if phase in ('lobby', 'finished'):
            if len(players) == capacity and all(p['ready'] for p in players.values()):
                start()
        elif phase == 'countdown' and now >= countdown_until:
            phase = 'playing'
            round_started = now
            next_step = now + SPEEDS[speed]
        elif phase == 'playing':
            elapsed = int(now - round_started)
            if now >= next_step:
                next_step = now + SPEEDS[speed]
                step()
        for i, p in list(players.items()):
            writer = p['writer']
            try:
                if writer.transport.get_write_buffer_size() > 65536:
                    writer.close()
                    continue
                payload = json.dumps(state(i), separators=(',', ':'))
                if payload != p.get('last_state'):
                    writer.write((payload + '\n').encode())
                    p['last_state'] = payload
            except OSError:
                writer.close()
        await asyncio.sleep(0.02)


async def main():
    server = await asyncio.start_server(handle, '127.0.0.1', 8765)
    print('TRON Arena listening on 127.0.0.1:8765', flush=True)
    async with server:
        await asyncio.gather(server.serve_forever(), loop())


if __name__ == '__main__':
    asyncio.run(main())
