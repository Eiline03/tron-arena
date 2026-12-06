
import curses
import socket
import json
import time


KEYS = {
    curses.KEY_UP: 'up',
    curses.KEY_DOWN: 'down',
    curses.KEY_LEFT: 'left',
    curses.KEY_RIGHT: 'right',
    ord('w'): 'up',
    ord('s'): 'down',
    ord('a'): 'left',
    ord('d'): 'right',
    ord('r'): 'ready'
}

KEYS.update({
    ord(chr(k).upper()): v
    for k, v in list(KEYS.items())
    if 97 <= k <= 122
})


def game(scr):
    curses.curs_set(0)
    scr.keypad(True)
    scr.nodelay(True)

    if curses.has_colors():
        curses.start_color()

        colors = [
            curses.COLOR_CYAN,
            curses.COLOR_MAGENTA,
            curses.COLOR_YELLOW,
            curses.COLOR_GREEN
        ]

        for i, c in enumerate(colors, 1):
            curses.init_pair(i, c, curses.COLOR_BLACK)

    def color(i):
        if curses.has_colors():
            return curses.color_pair(i) | curses.A_BOLD

        return curses.A_BOLD

    def put(y, x, s, a=0):
        h, w = scr.getmaxyx()

        if 0 <= y < h and 0 <= x < w - 1:
            try:
                scr.addnstr(y, x, s, w - x - 1, a)
            except curses.error:
                pass

    with socket.create_connection(('127.0.0.1', 8765), timeout=3) as sock:
        sock.setblocking(False)

        buf = b''
        state = None

        while True:
            k = scr.getch()

            if k in (ord('q'), ord('Q')):
                return

            if k in KEYS:
                try:
                    sock.sendall((KEYS[k] + '\n').encode())
                except BlockingIOError:
                    pass

            try:
                data = sock.recv(65536)

                if not data:
                    raise ConnectionError('Server disconnected')

                buf += data

                while b'\n' in buf:
                    line, buf = buf.split(b'\n', 1)
                    state = json.loads(line)

            except BlockingIOError:
                pass

            if state:
                if 'error' in state:
                    raise ConnectionError(state['error'])

                scr.erase()
                h, w = scr.getmaxyx()

                W = state['width']
                H = state['height']

                if h < H + 7 or w < 2 * W + 3:
                    put(
                        0,
                        0,
                        f'Enlarge terminal to {2 * W + 3} columns '
                        f'x {H + 7} rows. Q to quit.'
                    )

                else:
                    put(
                        0,
                        0,
                        f"TRON ARENA | Round {state['round']} | "
                        f"YOU: P{state['you']}",
                        curses.A_BOLD
                    )

                    x = 0

                    for p in state['players']:
                        if state['phase'] == 'playing':
                            status = 'LIVE' if p['alive'] else 'OUT'
                        else:
                            status = 'READY' if p['ready'] else 'WAIT'

                        s = f"P{p['id']}:{p['score']} {status}  "

                        put(1, x, s, color(p['id']))
                        x += len(s)

                    put(2, 0, '+' + '-' * (W * 2) + '+')

                    for y in range(H):
                        put(y + 3, 0, '|' + ' ' * (W * 2) + '|')

                    put(H + 3, 0, '+' + '-' * (W * 2) + '+')

                    for x, y, i in state['trail']:
                        put(y + 3, x * 2 + 1, '##', color(i))

                    for p in state['players']:
                        if p['alive']:
                            put(
                                p['y'] + 3,
                                p['x'] * 2 + 1,
                                '@@',
                                color(p['id']) | curses.A_REVERSE
                            )

                    put(
                        H + 4,
                        0,
                        f"{len(state['players'])}/4 online | "
                        f"{state['message']}"
                    )

                    put(
                        H + 5,
                        0,
                        'WASD / arrows: move | '
                        'R: ready / rematch | Q: quit'
                    )

                scr.refresh()

            time.sleep(0.025)


if __name__ == '__main__':
    try:
        curses.wrapper(game)

    except (OSError, ValueError) as e:
        print(f'Connection error: {e}')
