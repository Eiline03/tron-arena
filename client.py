import curses
import json
import socket
import time


KEYS = {
    curses.KEY_UP: 'up', curses.KEY_DOWN: 'down',
    curses.KEY_LEFT: 'left', curses.KEY_RIGHT: 'right',
    ord('w'): 'up', ord('s'): 'down', ord('a'): 'left',
    ord('d'): 'right', ord('r'): 'ready'
}
KEYS.update({ord(chr(k).upper()): v for k, v in list(KEYS.items()) if 97 <= k <= 122})


def game(scr, name, capacity):
    curses.curs_set(0)
    scr.keypad(True)
    scr.nodelay(True)
    if curses.has_colors():
        curses.start_color()
        colors = [curses.COLOR_CYAN, curses.COLOR_MAGENTA,
                  curses.COLOR_YELLOW, curses.COLOR_GREEN]
        for i, c in enumerate(colors, 1):
            curses.init_pair(i, c, curses.COLOR_BLACK)

    def color(i):
        return curses.color_pair(i) | curses.A_BOLD if curses.has_colors() else curses.A_BOLD

    def put(y, x, text, attr=0):
        h, w = scr.getmaxyx()
        if 0 <= y < h and 0 <= x < w - 1:
            try:
                scr.addnstr(y, x, text, w - x - 1, attr)
            except curses.error:
                pass

    def center(y, text, attr=0):
        _, w = scr.getmaxyx()
        put(y, max(0, (w - len(text)) // 2), text, attr)

    with socket.create_connection(('127.0.0.1', 8765), timeout=3) as sock:
        sock.sendall((json.dumps({'name': name, 'capacity': capacity}) + '\n').encode())
        sock.setblocking(False)
        buf = b''
        state = None
        while True:
            k = scr.getch()
            if k in (ord('q'), ord('Q')):
                return
            command = KEYS.get(k)
            if k in (ord('2'), ord('3'), ord('4')):
                command = f'capacity {chr(k)}'
            if command:
                try:
                    sock.sendall((command + '\n').encode())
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
            scr.erase()
            if not state:
                center(2, 'Connecting...')
            elif 'error' in state:
                raise ConnectionError(state['error'])
            else:
                h, w = scr.getmaxyx()
                width, height = state['width'], state['height']
                phase = state['phase']
                center(0, 'T R O N   A R E N A', curses.A_BOLD)
                center(1, f"Round {state['round']} | {name} | {len(state['players'])}/{state['capacity']} online")
                if phase in ('lobby', 'finished'):
                    if phase == 'finished':
                        result = f"{state['winner']} WINS!" if state['winner'] else 'DRAW!'
                        center(4, result, curses.A_BOLD | curses.A_REVERSE)
                    else:
                        center(4, 'MULTIPLAYER LOBBY', curses.A_BOLD)
                    for row, p in enumerate(state['players'], 7):
                        status = 'READY' if p['ready'] else 'WAITING'
                        owner = ' [HOST]' if p['id'] == state['host'] else ''
                        center(row, f"P{p['id']}  {p['name']:<12} {p['score']:>3} pts  {status}{owner}", color(p['id']))
                    center(13, 'R: ready / rematch    Q: quit')
                    if state['you'] == state['host']:
                        center(15, 'Host: press 2, 3 or 4 to set player count')
                    center(17, 'Waiting for all slots to fill and all players to be ready')
                elif h < height + 7 or w < 2 * width + 3:
                    put(2, 0, f'Enlarge terminal to {2 * width + 3} columns x {height + 7} rows.')
                else:
                    x = 0
                    for p in state['players']:
                        status = '+' if p['alive'] else 'X'
                        label = f"{p['name']}:{p['score']} {status}  "
                        put(2, x, label, color(p['id']))
                        x += len(label)
                    put(3, 0, '+' + '-' * (width * 2) + '+')
                    for y in range(height):
                        put(y + 4, 0, '|' + ' ' * (width * 2) + '|')
                    put(height + 4, 0, '+' + '-' * (width * 2) + '+')
                    for x, y, i in state['trail']:
                        put(y + 4, x * 2 + 1, '##', color(i))
                    for p in state['players']:
                        if p['alive']:
                            put(p['y'] + 4, p['x'] * 2 + 1, '@@', color(p['id']) | curses.A_REVERSE)
                    if phase == 'countdown':
                        center(height // 2 + 4, f"  START IN {state['countdown']}  ", curses.A_REVERSE | curses.A_BOLD)
                    put(height + 5, 0, 'WASD / arrows: move | Q: quit')
            scr.refresh()
            time.sleep(0.025)


def main():
    while True:
        print('\n' + '=' * 42)
        print('             T R O N   A R E N A')
        print('          MULTIPLAYER TERMINAL GAME')
        print('=' * 42)
        print('1. Play / join arena')
        print('2. How to play')
        print('3. Exit')
        choice = input('> ').strip()
        if choice == '3':
            return
        if choice == '2':
            print('Move with WASD or arrows. Avoid walls and trails.')
            print('Last survivor wins. R marks ready; Q leaves the arena.')
            input('Press Enter to return...')
            continue
        if choice != '1':
            continue
        name = input('Nickname (1-12 Latin letters, digits, _ or -): ').strip()
        if not 1 <= len(name) <= 12 or not all(c.isascii() and (c.isalnum() or c in '_-') for c in name):
            print('Invalid nickname.')
            continue
        try:
            # The first player can change the default capacity in the lobby.
            curses.wrapper(game, name, 2)
        except (OSError, ValueError, curses.error) as e:
            print(f'Connection error: {e}')


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
