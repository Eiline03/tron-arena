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


def start():
    global phase, round_no, winner, countdown_until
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
    global phase, winner
    alive = [p for p in players.values() if p['alive']]

    if len(alive) <= 1:
        phase = 'finished'
        winner = alive[0]['name'] if alive else None
        if alive:
            alive[0]['score'] += 1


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
        else:
            p.update(x=x, y=y)
            trail[x, y] = i

    finish_if_needed()


def state(i):
    remaining = max(0, countdown_until - asyncio.get_running_loop().time())
    return dict(
        you=i, host=host, capacity=capacity, phase=phase,
        round=round_no, winner=winner, countdown=int(remaining + 0.999),
        width=WIDTH, height=HEIGHT,
        trail=[[x, y, v] for (x, y), v in trail.items()],
        players=[dict(id=k, **{a: p[a] for a in
                 ('name', 'x', 'y', 'alive', 'ready', 'score')})
                 for k, p in sorted(players.items())]
    )


async def send_error(writer, message):
    writer.write((json.dumps({'error': message}) + '\n').encode())
    await writer.drain()


async def handle(reader, writer):
    global phase, capacity, host, winner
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
            if cmd == 'quit':
                break
            if cmd == 'ready' and phase in ('lobby', 'finished'):
                p['ready'] = not p['ready']
            elif (cmd in DIRS and phase == 'playing' and p['alive']
                  and p['pending'] is None):
                d = DIRS[cmd]
                if d != tuple(-v for v in p['d']):
                    p['pending'] = d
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
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass


async def loop():
    global phase
    while True:
        if phase in ('lobby', 'finished'):
            if len(players) == capacity and all(p['ready'] for p in players.values()):
                start()
        elif phase == 'countdown':
            if asyncio.get_running_loop().time() >= countdown_until:
                phase = 'playing'
        elif phase == 'playing':
            step()
        for i, p in list(players.items()):
            writer = p['writer']
            try:
                if writer.transport.get_write_buffer_size() > 65536:
                    writer.close()
                    continue
                writer.write((json.dumps(state(i)) + '\n').encode())
            except OSError:
                writer.close()
        await asyncio.sleep(0.16)


async def main():
    server = await asyncio.start_server(handle, '127.0.0.1', 8765)
    print('TRON Arena listening on 127.0.0.1:8765', flush=True)
    async with server:
        await asyncio.gather(server.serve_forever(), loop())


if __name__ == '__main__':
    asyncio.run(main())
