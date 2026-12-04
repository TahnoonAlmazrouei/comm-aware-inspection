#!/usr/bin/env python3
"""Compare a Gazebo demo trace with the true layout:  ros2 run cai_eval score_demo.py <trace.json> <seed>"""
import json
import sys

from cai_bringup.debris import place_debris


def main():
    path, seed = sys.argv[1], int(sys.argv[2])
    run = json.load(open(path))
    truth = place_debris(seed)['routes']
    print(f'{run["label"]} | method={run["method"]} link={run["link"]} seed={seed}')
    for route, entry in sorted(run['final_report'].items()):
        true = 'blocked' if truth[route]['blocked'] else 'clear'
        verdict = ('unresolved' if entry['label'] == 'unresolved'
                   else 'CORRECT' if entry['label'] == true else 'WRONG')
        print(f'  {route}: reported {entry["label"]:10s} by {entry["by"]}, truth {true:7s} -> {verdict}')
    for e in run['trace']:
        if e['event'] in ('junction', 'request_sent', 'reply_timeout', 'route_chosen',
                          'rover_confirmed'):
            print(f'  t={e["t"]:6.1f} {e["event"]:15s} '
                  f'{e.get("why", "") or e.get("route_id", "")} {e.get("status", "")}')


if __name__ == '__main__':
    main()
