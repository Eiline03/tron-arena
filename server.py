
import asyncio
import json
import random


WIDTH, HEIGHT = 38, 18

STARTS = [
    (3, 3, 1, 0),
    (34, 14, -1, 0),
    (34, 3, 0, 1),
    (3, 14, 0, -1)
]

DIRS = {
    'up': (0, -1),
    'down': (0, 1),
    'left': (-1, 0),
    'right': (1, 0)
}

players = {}
phase = 'lobby'
trail = {}
message = 'Press R when ready'
round_no = 0


def start():
    global phase, trail, round_no, message

    phase = 'playing'
    trail = {}
    round_no += 1
    message = 'Survive!'

    for i, p in players.items():
        x, y, dx, dy = STARTS[i - 1]

        p.update(
            x=x,
            y=y,
            d=(dx, dy),
            pending=None,
            alive=True,
            ready=False
        )

        trail[x, y] = i


def step():
    global phase, message

    alive = {
        i: p
        for i, p in players.items()
        if p['alive']
    }

    targets = {}

    for i, p in alive.items():
        if p['pending'] is not None:
            p['d'] = p['pending']
            p['pending'] = None

        dx, dy = p['d']

        targets[i] = (
            p['x'] + dx,
            p['y'] + dy
        )

    for i, (x, y) in targets.items():
        p = players[i]

        if (
            not (0 <= x < WIDTH and 0 <= y < HEIGHT)
            or (x, y) in trail
            or list(targets.values()).count((x, y)) > 1
        ):
            p['alive'] = False

        else:
            p.update(x=x, y=y)
            trail[x, y] = i

    finish_if_needed()


def finish_if_needed():
    global phase, message

    alive = [
        i
        for i, p in players.items()
        if p['alive']
    ]

    if len(alive) <= 1:
        phase = 'finished'

        if alive:
            players[alive[0]]['score'] += 1
            message = f'P{alive[0]} wins! Press R for rematch'

        else:
            message = 'Draw! Press R for rematch'


def state(i):
    return dict(
        you=i,
        phase=phase,
        message=message,
        round=round_no,
        width=WIDTH,
        height=HEIGHT,
        trail=[
            [x, y, v]
            for (x, y), v in trail.items()
        ],
        players=[
            dict(
                id=k,
                **{
                    a: p[a]
                    for a in ('x', 'y', 'alive', 'ready', 'score')
                }
            )
            for k, p in sorted(players.items())
        ]
    )


async def handle(reader, writer):
    global phase, trail, message

    if phase == 'playing' or len(players) == 4:
        writer.write(
            b'{"error":"Arena full or round in progress. Try again later."}\n'
        )

        await writer.drain()

        writer.close()
        await writer.wait_closed()

        return

    i = next(
        k
        for k in range(1, 5)
        if k not in players
    )

    x, y, *_ = STARTS[i - 1]

    players[i] = dict(
        writer=writer,
        x=x,
        y=y,
        alive=False,
        ready=False,
        score=0,
        d=(1, 0),
        pending=None
    )

    try:
        while line := await reader.readline():
            cmd = line.decode(errors='ignore').strip()
            p = players[i]

            if cmd == 'ready' and phase != 'playing':
                p['ready'] = not p['ready']

            elif (
                cmd in DIRS
                and phase == 'playing'
                and p['alive']
                and p['pending'] is None
            ):
                d = DIRS[cmd]

                if d != tuple(-v for v in p['d']):
                    p['pending'] = d

            elif cmd == 'quit':
                break

    except (OSError, ValueError):
        pass

    finally:
        players.pop(i, None)

        if phase == 'playing':
            finish_if_needed()

        if not players:
            phase = 'lobby'
            trail = {}
            message = 'Press R when ready'

        writer.close()


async def loop():
    while True:
        if (
            phase != 'playing'
            and len(players) >= 2
            and all(p['ready'] for p in players.values())
        ):
            start()

        elif phase == 'playing':
            step()

        for i, p in list(players.items()):
            try:
                w = p['writer']

                if w.transport.get_write_buffer_size() > 65536:
                    w.close()
                    continue

                w.write((json.dumps(state(i)) + '\n').encode())

            except OSError:
                p['writer'].close()

        await asyncio.sleep(0.16)


async def main():
    server = await asyncio.start_server(
        handle,
        '127.0.0.1',
        8765
    )

    print(
        'TRON Arena listening on 127.0.0.1:8765',
        flush=True
    )

    async with server:
        await asyncio.gather(
            server.serve_forever(),
            loop()
        )


if __name__ == '__main__':
    asyncio.run(main())
