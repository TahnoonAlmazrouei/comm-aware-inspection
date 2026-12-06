"""Fast loop: one whole mission in milliseconds, no Gazebo, no ROS (milestones.md, M3).

The WORLD side lives here: true debris (from cai_bringup.debris, the same seeded layout Gazebo
uses), the drone fixture, the link model and scripted motion. The ROVER side is
cai_rover.decision.RoverBrain, the same class the ROS node uses. The brain only receives messages.

Timeline (sim seconds, assumptions stated in docs/lessons/m3-fast-loop.md):
  drone loop period 31.2 s; captures route_a at 5 + 31.2k, route_b at 20.6 + 31.2k
  rover leaves S at 20 s, reaches J at 28 s
  deadline (ADR-0007) = 28 + one route (41.3 s) + one blocked entry (37.3 s) = 106.6 s
"""
import heapq
import itertools

from cai_bringup.debris import place_debris
from cai_bringup.drone_path import SPEED as DRONE_SPEED, loop_length
from cai_rover.decision import ROUTES, LinkBelief, RoverBrain, RoverConfig
from cai_rover.evidence_store import Evidence

from cai_eval.fixture import DroneFixture
from cai_eval.link_model import PROFILES, LinkModel

ORIGINAL_DEADLINE_S = 120.0  # first version of the mission (kept for the "original" table)
ROVER_LEAVES_S_AT = 20.0
S_TO_J_M = 4.0
DEBRIS_HALF_THICKNESS_M = 0.2
CORRIDOR_ENTRY_X = 1.0
REPORT_BYTES = 100            # measured in the M2 smoke test: 5000 bytes / 50 reports
SEND_AFTER_CAPTURE_S = 0.1
PERIOD_S = loop_length() / DRONE_SPEED      # 31.2 s
FIRST_CAPTURE_S = {'route_a': 5.0, 'route_b': 20.6}   # middle of each pass over the corridor


CORRIDOR_EXIT_X = 13.0


def default_deadline_s(cfg: RoverConfig = RoverConfig()) -> float:
    """ADR-0007: time to reach J, drive one route to P, plus one blocked-entry allowance."""
    t_j = ROVER_LEAVES_S_AT + S_TO_J_M / cfg.speed_mps
    return round(t_j + cfg.route_length_m() / cfg.speed_mps + cfg.blocked_entry_s(), 1)


VARIANTS = {
    # ADR-0007: after P the rover inspects the other route; deadline from road lengths.
    'finish_the_job': {'inspect_after_p': True, 'deadline_s': default_deadline_s()},
    # First version: the rover stops at P; loose deadline. Reported for transparency.
    'original': {'inspect_after_p': False, 'deadline_s': ORIGINAL_DEADLINE_S},
}


FIXTURE_LABEL = ('simulated (fast loop, synthetic observations, assumed link profile ADR-0006, '
                 'robot motion scripted)')


def run_mission(seed: int, link: str, method: str, cfg: RoverConfig = RoverConfig(),
                variant: str = 'finish_the_job', observer=None, policy=None) -> dict:
    """One mission, scored later by evaluate.score().

    observer: None = synthetic fixture (ADR-0005); or a VlmTable (M7, ADR-0011): drone answers
    come from the zero-shot VLM on Gazebo frames. Everything else is identical.
    policy: optional evaluator-side method. It receives only the rover's request inputs and cfg.
    """
    deadline_s = VARIANTS[variant]['deadline_s']
    inspect_after_p = VARIANTS[variant]['inspect_after_p']
    layout = place_debris(seed)
    truth = {r: layout['routes'][r]['blocked'] for r in ROUTES}
    debris_x = {r: (layout['routes'][r]['debris'][0]['x'] if truth[r] else None) for r in ROUTES}
    prof = PROFILES[link]
    links = {'report': LinkModel(prof, seed * 10 + 0), 'request': LinkModel(prof, seed * 10 + 1),
             'reply': LinkModel(prof, seed * 10 + 2)}
    if observer is None:
        drone, label = DroneFixture(seed, truth), FIXTURE_LABEL
    else:
        from cai_eval.vlm_observer import LABEL, VlmObserver
        drone = VlmObserver(seed, observer)   # gets answers only, never the truth
        label = (f'{LABEL}; fast loop, assumed link profile ADR-0006, robot motion scripted')
    method_label = method
    if policy is not None:
        # Evaluator policies supply their own verdict below; use a registered rover method.
        method = 'compact_only'
    brain = RoverBrain(method, LinkBelief(prof.name, prof.base_delay_s, prof.jitter_s,
                                          prof.drop_prob, prof.bandwidth_bps), cfg)
    world_log = []
    heap, order = [], itertools.count()

    def at(t, kind, **data):
        heapq.heappush(heap, (t, next(order), kind, data))

    for r in ROUTES:
        t = FIRST_CAPTURE_S[r]
        while t <= deadline_s:
            at(t, 'survey_capture', route=r)
            t += PERIOD_S
    at(ROVER_LEAVES_S_AT + S_TO_J_M / cfg.speed_mps, 'rover_at_j')
    at(deadline_s, 'deadline')

    seq = itertools.count(1)
    state = {'waiting': None, 'reached_p_s': None, 'end_s': None, 'answered_requests': set()}

    def drone_send(t, route, obs, conf, link_name, request=None):
        n = next(seq)
        ev = Evidence(f'drone_1/{n}', 'drone_1', n, route, obs, conf, t, 0.0)
        nbytes = REPORT_BYTES if request is None else cfg.reply_bytes
        for arrive in links[link_name].schedule(t + SEND_AFTER_CAPTURE_S, nbytes):
            at(arrive, 'rover_rx', ev=ev, request=request)
        world_log.append({'t': round(t, 3), 'who': 'drone_1', 'event': 'capture',
                          'report_id': ev.report_id, 'route_id': route, 'observation': obs,
                          'confidence': conf, 'answers': None if request is None
                          else request['request_id']})

    def drive(t, route, first):
        """Scripted drive from J along `route`; schedules what the rover will find."""
        L = cfg.route_length_m()
        if truth[route]:
            d = (cfg.entry_leg_m + debris_x[route] - DEBRIS_HALF_THICKNESS_M
                 - cfg.stop_distance_m - CORRIDOR_ENTRY_X)
            at(t + d / cfg.speed_mps, 'found_blocked', route=route, back_s=d / cfg.speed_mps,
               first=first)
        else:
            at(t + L / cfg.speed_mps, 'reached_p', route=route)

    while heap:
        t, _, kind, data = heapq.heappop(heap)
        if t > deadline_s:
            break
        if kind == 'survey_capture':
            obs, conf = drone.survey(data['route'])
            drone_send(t, data['route'], obs, conf, 'report')
        elif kind == 'rover_at_j':
            if policy is None:
                req = brain.at_junction(t)
            else:
                inputs = brain.request_inputs(t)
                req = brain.apply_junction_decision(inputs, policy(inputs, cfg), method_label)
            if req is None:
                drive(t, brain.choose_route(t, 'no request'), True)
            else:
                state['waiting'] = req['request_id']
                for arrive in links['request'].schedule(t, req['bytes']):
                    at(arrive, 'drone_rx_request', req=req)
                at(req['deadline_s'], 'reply_timeout', request_id=req['request_id'])
        elif kind == 'drone_rx_request':
            req = data['req']
            if req['request_id'] in state['answered_requests']:
                continue                     # duplicate request copy: answered once
            state['answered_requests'].add(req['request_id'])
            at(t + cfg.drone_response_s, 'focused_capture', req=req)
        elif kind == 'focused_capture':
            req = data['req']
            obs, conf = drone.focused(req['route_id'])
            drone_send(t, req['route_id'], obs, conf, 'reply', request=req)
        elif kind == 'rover_rx':
            ev, req = data['ev'], data['request']
            ev = Evidence(ev.report_id, ev.source, ev.sequence, ev.route_id, ev.observation,
                          ev.confidence, ev.capture_time_s, t)
            outcome = brain.on_report(ev, t, None if req is None else req['deadline_s'],
                                      '' if req is None else req['request_id'])
            if outcome == 'answered' and state['waiting'] == req['request_id']:
                state['waiting'] = None
                drive(t, brain.choose_route(t, 'reply received'), True)
        elif kind == 'reply_timeout':
            if state['waiting'] == data['request_id']:
                state['waiting'] = None
                brain.log(t, 'reply_timeout', request_id=data['request_id'])
                drive(t, brain.choose_route(t, 'reply timeout'), True)
        elif kind == 'found_blocked':
            brain.add_finding(t, data['route'], 'blocked')
            if data['first']:
                other = [r for r in ROUTES if r != data['route']][0]
                at(t + data['back_s'], 'back_at_j', route=other)
            else:
                state['end_s'] = t           # both routes blocked: the rover cannot reach P
        elif kind == 'back_at_j':
            brain.log(t, 'back_at_junction', next_route=data['route'])
            drive(t, data['route'], False)
        elif kind == 'reached_p':
            brain.add_finding(t, data['route'], 'clear')
            state['reached_p_s'] = state['end_s'] = t
            left = [r for r in ROUTES if r not in brain.findings]
            if inspect_after_p and left:
                r = left[0]
                brain.log(t, 'inspect_from_p', route_id=r)
                if truth[r]:
                    d = (cfg.exit_leg_m + CORRIDOR_EXIT_X - debris_x[r]
                         - DEBRIS_HALF_THICKNESS_M - cfg.stop_distance_m)
                    at(t + d / cfg.speed_mps, 'found_from_p', route=r, status='blocked')
                else:
                    at(t + cfg.route_length_m() / cfg.speed_mps, 'found_from_p', route=r,
                       status='clear')
        elif kind == 'found_from_p':
            brain.add_finding(t, data['route'], data['status'])
        elif kind == 'deadline':
            break

    report = brain.final_report(deadline_s)
    trace = sorted(world_log + brain.trace, key=lambda e: e['t'])
    return {
        'label': label,
        'observer': 'fixture' if observer is None else 'vlm',
        'seed': seed, 'link': link, 'method': method_label, 'deadline_s': deadline_s,
        'variant': variant, 'inspect_after_p': inspect_after_p,
        'final_report': report,
        'mission_time_s': round(state['end_s'] if state['end_s'] is not None else deadline_s, 3),
        'reached_p': state['reached_p_s'] is not None,
        'link_stats': {k: v.stats for k, v in links.items()},
        'trace': trace,
    }
