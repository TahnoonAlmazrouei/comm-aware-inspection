#!/usr/bin/env python3
"""M7: render one top-down drone frame per route per seed with headless Gazebo (no ROS needed).

    ros2 run cai_bringup capture_frames.py --seeds 0 200 --out ~/cai_runs/m7/frames

For each seed: write <worlds>/seed_<N>.sdf (base + debris + clutter + 2 saving cameras), run
`gz sim -s -r --headless-rendering` until each camera saved --frames PNGs, stop it, keep the LAST
PNG per route as <out>/seed_<N>/<route>.png, delete the rest. The frames folder holds no labels.
World side (like facility.launch.py): it may read the layout; the observer only gets PNGs.
"""
import argparse
import glob
import os
import shutil
import signal
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_directory

from cai_bringup.capture import capture_world, place_clutter
from cai_bringup.debris import ROUTES, place_debris


def count(raw, r):
    return len(glob.glob(os.path.join(raw, r, '*.png')))


def stop_process(p):
    """Stop a process group created by this script, with a bounded shutdown."""
    try:
        os.killpg(p.pid, signal.SIGINT)
    except ProcessLookupError:
        pass
    try:
        p.wait(10)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait()


def render_seed(seed, base_sdf, out, worlds, frames, timeout_s, headless, gz):
    """Subscribe to both cameras, wait for settled frames, and keep the last PNG."""
    seed_dir = os.path.join(out, f'seed_{seed}')
    raw = os.path.join(seed_dir, 'raw')
    shutil.rmtree(raw, ignore_errors=True)
    for r in ROUTES:
        os.makedirs(os.path.join(raw, r), exist_ok=True)
        # A failed forced re-render must not leave old final images to be resumed.
        final = os.path.join(seed_dir, f'{r}.png')
        if os.path.exists(final):
            os.remove(final)
    os.makedirs(worlds, exist_ok=True)
    world = os.path.join(worlds, f'seed_{seed}.sdf')
    sdf = capture_world(base_sdf, place_debris(seed), place_clutter(seed), raw)
    with open(world, 'w') as f:
        f.write(sdf)
    world_name = ET.fromstring(sdf).find('world').get('name')
    topics = {
        r: f'/world/{world_name}/model/capture_cam_{r}/link/link/sensor/cam_{r}/image'
        for r in ROUTES
    }
    # Keep each seed separate from other running Gazebo worlds and subscribers.
    env = dict(os.environ, GZ_PARTITION=f'cai_capture_{os.getpid()}_{seed}')
    cmd = [gz, 'sim', '-s', '-r', '-v', '4'] + (['--headless-rendering'] if headless else []) + [world]
    log_path = os.path.join(worlds, f'seed_{seed}.capture.log')
    t0 = time.monotonic()
    deadline = t0 + timeout_s
    subscribers = {}
    with open(log_path, 'w', buffering=1) as log:
        print(f'Partition: {env["GZ_PARTITION"]}\nCommand: {cmd!r}', file=log)
        print(f'seed {seed}: discovering cameras; log: {log_path}', flush=True)
        # A file cannot fill an unread pipe and block Gazebo. Keep both streams.
        p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT,
                             env=env, start_new_session=True)
        try:
            while time.monotonic() < deadline and p.poll() is None:
                if all(count(raw, r) >= frames for r in ROUTES):
                    break
                if len(subscribers) != len(ROUTES):
                    # gz topic -e needs an advertised message type. Discover first.
                    try:
                        discovery_t0 = time.monotonic()
                        listing = subprocess.run(
                            [gz, 'topic', '-l'], capture_output=True, text=True,
                            env=env, timeout=max(0.01, min(10.0, deadline - time.monotonic())))
                        print(f'Topic discovery took {time.monotonic() - discovery_t0:.2f}s; '
                              f'exit {listing.returncode}:\n'
                              f'{listing.stdout}\n{listing.stderr}', file=log)
                        if listing.returncode != 0:
                            sys.exit(f'seed {seed}: topic discovery failed; see {log_path}')
                        advertised = {line.strip() for line in listing.stdout.splitlines()}
                    except subprocess.TimeoutExpired:
                        print('Topic discovery timed out before completing.', file=log)
                        advertised = set()
                    for r, topic in topics.items():
                        if r not in subscribers and topic in advertised:
                            subscribers[r] = subprocess.Popen(
                                [gz, 'topic', '-e', '-t', topic],
                                stdout=subprocess.DEVNULL, stderr=log,
                                env=env, start_new_session=True)
                            print(f'Started subscriber: {topic}', file=log)
                            print(f'seed {seed}: started subscriber for {r}', flush=True)
                for r, sub in subscribers.items():
                    if sub.poll() is not None:
                        sys.exit(f'seed {seed}: subscriber for {r} exited '
                                 f'({sub.returncode}); see {log_path}')
                time.sleep(0.2)
        finally:
            for sub in subscribers.values():
                stop_process(sub)
            stop_process(p)

    got = {r: count(raw, r) for r in ROUTES}
    if any(n < frames for n in got.values()):
        with open(log_path, 'rb') as log:
            log.seek(0, os.SEEK_END)
            log.seek(max(0, log.tell() - 4000))
            tail = log.read().decode('utf-8', errors='replace')
        sys.exit(f'seed {seed}: insufficient frames {got}; required {frames} per route '
                 f'after {time.monotonic() - t0:.0f} s (gz exit {p.returncode}).\n'
                 f'Log: {log_path}\nRaw images retained: {raw}\nLog tail:\n{tail}')
    for r in ROUTES:
        pngs = glob.glob(os.path.join(raw, r, '*.png'))
        latest = max(pngs, key=os.path.getmtime)
        shutil.copy(latest, os.path.join(seed_dir, f'{r}.png'))
    shutil.rmtree(raw, ignore_errors=True)
    return got, time.monotonic() - t0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--seeds', nargs=2, type=int, default=[0, 200], metavar=('FIRST', 'END'),
                    help='half-open range, default 0 200 (0-99 calibration, 100-199 held out)')
    ap.add_argument('--out', default=os.path.expanduser('~/cai_runs/m7/frames'))
    ap.add_argument('--worlds', default=os.path.expanduser('~/cai_runs/m7/worlds'))
    ap.add_argument('--base-world', default=None,
                    help='default: cai_bringup/worlds/facility_base.sdf (a richer world works '
                         'if it keeps the corridor geometry and has exactly one </world>)')
    ap.add_argument('--frames', type=int, default=3,
                    help='wait for this many saved frames per camera, keep the last one '
                         '(the first render can be incomplete)')
    ap.add_argument('--gz', default='gz', help='gz CLI (Jazzy vendor packages put it on PATH)')
    ap.add_argument('--timeout', type=float, default=90.0)
    ap.add_argument('--no-headless', action='store_true')
    ap.add_argument('--force', action='store_true', help='re-render seeds that have frames')
    a = ap.parse_args(argv)
    if a.frames < 1 or not 0 < a.timeout < float("inf"):
        ap.error("--frames must be >= 1 and --timeout must be finite and > 0")
    base = a.base_world or os.path.join(get_package_share_directory('cai_bringup'),
                                        'worlds', 'facility_base.sdf')
    with open(base) as f:
        base_sdf = f.read()
    out = os.path.expanduser(a.out)
    if shutil.which(a.gz) is None:
        sys.exit(f'{a.gz!r} not found: source /opt/ros/jazzy/setup.bash, or pass --gz <path>')
    for seed in range(*a.seeds):
        done = all(os.path.exists(os.path.join(out, f'seed_{seed}', f'{r}.png')) for r in ROUTES)
        if done and not a.force:
            continue
        got, dt = render_seed(seed, base_sdf, out, os.path.expanduser(a.worlds), a.frames,
                              a.timeout, not a.no_headless, a.gz)
        print(f'seed {seed}: {got} frames saved, {dt:.1f} s', flush=True)
    print(f'frames in {out}')


if __name__ == '__main__':
    main()
