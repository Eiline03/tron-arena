# TRON ARENA v4.0 - Neon
Python 3.8+ on Linux/WSL, no extra packages. Replace both old Python files.

Run `python3 server.py` in one terminal and `python3 client.py` in 2–4 other terminals of the same Linux machine. On VPS each player runs the client inside their SSH session. Server listens on localhost:8765 only.

Host: 2/3/4 slots, E/N/H speed (0.30/0.16/0.10 seconds per cell), F/G first to 3/5 wins (initial lobby or after completed match). Changes reset readiness. R toggles ready, Q returns to menu. WASD/arrows move. All slots must be filled and ready. After match victory, R from everyone starts a new match with zero scores.

RTT measures client-to-game-server application round trip, including polling; inside SSH both run on the VPS, so this is not internet or SSH latency. Minimum terminal 79x25 for arena, 60x25 for lobby. UTF-8 terminal recommended. Scores are in memory; disconnects lose that player's scores. State snapshots sent only when changed; no delta protocol.
