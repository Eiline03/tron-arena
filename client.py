import curses
import json
import locale
import socket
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
    ord('r'): 'ready',
}
KEYS.update({ord(chr(k).upper()): v for k, v in list(KEYS.items())
             if 97 <= k <= 122})

LOGO = (
    '█████ ████  ████ █   █',
    '  █   █   █ █  █ ██  █',
    '  █   ████  █  █ █ █ █',
    '  █   █  █  █  █ █  ██',
    '  █   █   █ ████ █   █',
)
DIGITS = {
    3: ('███', '  █', '███', '  █', '███'),
    2: ('███', '  █', '███', '█  ', '███'),
    1: (' █ ', '██ ', ' █ ', ' █ ', '███'),
}


class Screen:
    def __init__(self, scr):
        self.scr = scr
        scr.keypad(True)
        self.colors = curses.has_colors()
        if self.colors:
            curses.start_color()
            palette = [curses.COLOR_CYAN, curses.COLOR_MAGENTA,
                       curses.COLOR_YELLOW, curses.COLOR_GREEN]
            for i, color in enumerate(palette, 1):
                curses.init_pair(i, color, curses.COLOR_BLACK)
                curses.init_pair(i + 10, curses.COLOR_BLACK, color)
            curses.init_pair(5, curses.COLOR_WHITE, curses.COLOR_BLACK)
        try:
            curses.curs_set(0)
        except curses.error:
            pass

    def color(self, i=5, block=False):
        if not self.colors:
            return curses.A_REVERSE if block else curses.A_BOLD
        return curses.color_pair(i + 10 if block else i) | curses.A_BOLD

    def put(self, y, x, text, attr=0):
        h, w = self.scr.getmaxyx()
        if 0 <= y < h and 0 <= x < w - 1:
            try:
                self.scr.addnstr(y, x, text, w - x - 1, attr)
            except curses.error:
                pass

    def center(self, y, text, attr=0):
        _, w = self.scr.getmaxyx()
        self.put(y, max(0, (w - len(text)) // 2), text, attr)

    def logo(self, y):
        for i, line in enumerate(LOGO):
            self.center(y + i, line, self.color(1))
        self.center(y + 6, 'A R E N A   /   LIGHT CYCLE BATTLE', self.color(1))

    def frame(self, y, x, width, height, attr=0, dotted=False):
        self.put(y, x, '┌' + '─' * width + '┐', attr)
        for row in range(height):
            self.put(y + row + 1, x, '│', attr)
            self.put(y + row + 1, x + width + 1, '│', attr)
            if dotted:
                self.put(y + row + 1, x + 1, '· ' * (width // 2), curses.A_DIM)
        self.put(y + height + 1, x, '└' + '─' * width + '┘', attr)

    def lobby(self, state):
        h, w = self.scr.getmaxyx()
        if h < 22 or w < 60:
            self.center(0, 'Enlarge terminal to 60 columns x 22 rows.')
            return
        top = max(0, (h - 22) // 2)
        finished = state['phase'] == 'finished'
        self.logo(top)
        title = ('VICTORY / ' + state['winner'] if state['winner'] else 'DRAW') if finished else 'MULTIPLAYER LOBBY'
        self.center(top + 8, title, self.color(3 if finished else 1))
        x = (w - 56) // 2
        self.frame(top + 9, x, 54, 6, self.color(1))
        for row, p in enumerate(state['players']):
            status = '● READY' if p['ready'] else '○ WAIT'
            host = ' HOST' if p['id'] == state['host'] else ''
            you = ' YOU' if p['id'] == state['you'] else ''
            label = f"◆ {p['name']:<12} {p['score']:>3} pts  {status:<8}{host}{you}"
            self.put(top + 10 + row, x + 3, label, self.color(p['id']))
        count = len(state['players'])
        capacity = state['capacity']
        self.center(top + 15, '● ' * count + '○ ' * (capacity - count) + f'  {count}/{capacity} ONLINE', self.color(1))
        self.center(top + 17, '[R] REMATCH / READY    [Q] MENU' if finished else '[R] READY    [Q] MENU')
        if state['you'] == state['host']:
            self.center(top + 19, 'HOST  /  [2] [3] [4]  PLAYER SLOTS', self.color(3))
        self.center(top + 20, 'All slots must be filled and ready.', curses.A_DIM)

    def arena(self, state):
        h, w = self.scr.getmaxyx()
        width, height = state['width'], state['height']
        if h < height + 7 or w < 2 * width + 3:
            self.center(0, f'Enlarge terminal to {2 * width + 3} columns x {height + 7} rows.')
            return
        left = (w - 2 * width - 2) // 2
        top = max(0, (h - height - 7) // 2)
        self.center(top, 'T R O N  /  A R E N A', self.color(1))
        self.center(top + 1, f"ROUND {state['round']:02}   /   P{state['you']}   /   {state['phase'].upper()}", curses.A_DIM)
        for index, p in enumerate(state['players']):
            status = '●' if p['alive'] else '×'
            label = f"{status} {p['name'][:10]:<10} {p['score']:02}"
            self.put(top + 2, left + index * 19, label, self.color(p['id']))
        self.frame(top + 3, left, width * 2, height, self.color(1), dotted=True)
        for x, y, i in state['trail']:
            self.put(top + 4 + y, left + 1 + x * 2, '▓▓', self.color(i))
        for p in state['players']:
            if p['alive']:
                self.put(top + 4 + p['y'], left + 1 + p['x'] * 2, '◆◆', self.color(p['id'], block=True))
        if state['phase'] == 'countdown':
            digit = DIGITS.get(state['countdown'])
            if digit:
                middle = top + 4 + height // 2
                self.center(middle - 4, '  GET READY  ', self.color(3))
                for row, line in enumerate(digit):
                    self.center(middle - 2 + row, '  ' + line + '  ', self.color(3))
        self.center(top + height + 5, '[WASD / ↑↓←→] MOVE     [Q] MENU', curses.A_DIM)


def game(ui, name):
    scr = ui.scr
    scr.nodelay(True)
    with socket.create_connection(('127.0.0.1', 8765), timeout=3) as sock:
        hello = json.dumps({'name': name, 'capacity': 2}) + '\n'
        sock.sendall(hello.encode())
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
                ui.center(3, 'CONNECTING TO ARENA...', ui.color(1))
            elif 'error' in state:
                raise ConnectionError(state['error'])
            elif state['phase'] in ('lobby', 'finished'):
                ui.lobby(state)
            else:
                ui.arena(state)
            scr.refresh()
            time.sleep(0.025)


def prompt(ui):
    scr = ui.scr
    name = ''
    while True:
        scr.erase()
        h, w = scr.getmaxyx()
        y = max(0, h // 2 - 5)
        ui.center(y, 'ENTER YOUR CALLSIGN', ui.color(1))
        ui.center(y + 3, '[ ' + name.ljust(12, '_') + ' ]', ui.color(1))
        ui.center(y + 5, 'Latin letters, digits, _ or -  /  1–12 characters')
        ui.center(y + 7, '[ENTER] CONNECT    [ESC] BACK', curses.A_DIM)
        scr.refresh()
        k = scr.getch()
        if k == 27:
            return None
        if k in (10, 13, curses.KEY_ENTER) and name:
            return name
        if k in (8, 127, curses.KEY_BACKSPACE):
            name = name[:-1]
        elif 0 <= k < 128 and len(name) < 12:
            c = chr(k)
            if c.isalnum() or c in '_-':
                name += c


def notice(ui, lines):
    ui.scr.nodelay(False)
    ui.scr.erase()
    h, _ = ui.scr.getmaxyx()
    top = max(0, (h - len(lines) - 3) // 2)
    for i, line in enumerate(lines):
        ui.center(top + i, line, ui.color(1) if i == 0 else 0)
    ui.center(top + len(lines) + 2, 'Press any key to return', curses.A_DIM)
    ui.scr.refresh()
    ui.scr.getch()


def main(scr):
    ui = Screen(scr)
    options = ['JOIN ARENA', 'HOW TO PLAY', 'EXIT']
    selected = 0
    while True:
        scr.nodelay(False)
        scr.erase()
        h, _ = scr.getmaxyx()
        top = max(0, (h - 19) // 2)
        ui.logo(top)
        for i, option in enumerate(options):
            active = i == selected
            text = ('  ◆  ' if active else '     ') + option.ljust(15) + '  '
            ui.center(top + 9 + i * 2, text, ui.color(1, block=True) if active else curses.A_DIM)
        ui.center(top + 17, '[↑↓] SELECT    [ENTER] CONFIRM', curses.A_DIM)
        scr.refresh()
        k = scr.getch()
        if k in (curses.KEY_UP, ord('w')):
            selected = (selected - 1) % len(options)
        elif k in (curses.KEY_DOWN, ord('s')):
            selected = (selected + 1) % len(options)
        elif k in (27, ord('q'), ord('Q')):
            return
        elif k in (10, 13, curses.KEY_ENTER):
            if selected == 2:
                return
            if selected == 1:
                notice(ui, ['HOW TO PLAY', '', 'Move with WASD or arrow keys.', 'Avoid walls and all light trails.', 'Last survivor wins.', 'R marks ready; Q leaves the arena.'])
                continue
            name = prompt(ui)
            if name:
                try:
                    game(ui, name)
                except (OSError, ValueError, curses.error) as e:
                    notice(ui, ['CONNECTION ERROR', str(e)])


if __name__ == '__main__':
    locale.setlocale(locale.LC_ALL, '')
    try:
        curses.wrapper(main)
    except (KeyboardInterrupt, EOFError):
        pass
