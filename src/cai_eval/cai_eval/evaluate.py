"""Scores a finished run against the true layout. The only module that compares with truth."""
from cai_bringup.debris import place_debris


def score(run: dict) -> dict:
    layout = place_debris(run['seed'])
    s = {'correct': 0, 'incorrect': 0, 'unresolved': 0,
         'correct_by_rover': 0, 'correct_by_drone': 0, 'incorrect_by_drone': 0}
    for route, entry in run['final_report'].items():
        true = 'blocked' if layout['routes'][route]['blocked'] else 'clear'
        if entry['label'] == 'unresolved':
            s['unresolved'] += 1
        elif entry['label'] == true:
            s['correct'] += 1
            s[f'correct_by_{entry["by"]}'] += 1
        else:
            s['incorrect'] += 1
            if entry['by'] == 'drone':
                s['incorrect_by_drone'] += 1
    stats = run['link_stats']
    s['bytes'] = sum(v['bytes_on_link'] for v in stats.values())
    s['request_bytes'] = stats['request']['bytes_on_link'] + stats['reply']['bytes_on_link']
    s['requests'] = sum(1 for e in run['trace'] if e['event'] == 'request_sent')
    s['replies_in_time'] = sum(1 for e in run['trace'] if e['event'] == 'route_chosen'
                               and e['trigger'] == 'reply received')
    # Decision quality at J: only counted when exactly one route is blocked (otherwise the
    # first choice cannot be right or wrong).
    blocked = {r: layout['routes'][r]['blocked'] for r in run['final_report']}
    chosen = [e for e in run['trace'] if e['event'] == 'route_chosen']
    s['choice_mattered'] = int(len(set(blocked.values())) == 2 and bool(chosen))
    s['first_choice_right'] = int(s['choice_mattered'] == 1
                                  and not blocked[chosen[0]['route_id']])
    # LLM arm (M4): was the answer used, or did the fallback decide? (0 for other methods)
    junction = [e for e in run['trace'] if e['event'] == 'junction']
    s['llm_calls'] = sum(1 for e in junction if 'llm_fallback' in e)
    s['llm_fallbacks'] = sum(1 for e in junction if e.get('llm_fallback'))
    s['llm_latencies_s'] = [e['llm_latency_s'] for e in junction if 'llm_latency_s' in e]
    s['mission_time_s'] = run['mission_time_s']
    s['reached_p'] = int(run['reached_p'])
    return s
