# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise both ends of the modeled DATA lead, then replay GPIO10 in listen.c.

All signals here are synthetic. Only the fixture supplies external traffic.
An open contact is an example that passes local echo, not a wiring diagnosis.
"""
from dataclasses import replace
from math import inf

import sim


# Independent, fixed Mode 01 examples including CRC-8/SAE-J1850.
QUERY = bytes.fromhex('68 6A F1 01 00 17')
ANSWER = bytes.fromhex('48 6B 10 41 00 08 10 80 00 BB')
SOURCE = sim.Case('external', pump=False, send=False, car=True, car_frame=ANSWER,
                  lead_ohms=.1, load=600, cap=8e-9, start=.001, stop=.013, step=1e-6)


def check_listener(hear):
    """hear() runs the PC build of the actual listener against a list of edge times."""
    def model(case):
        return sim.run(case, ('t', 'dlc', 'b', 'rx', 'v33'))

    def replay(edges_us, expected):
        # Last item is the stop time (ns). Allow one complete heartbeat.
        data = '\n'.join(str(round(t * 1000)) for t in [*edges_us, 1_100_000])
        msgs, ticks = hear(data)
        assert msgs == [(frame.hex().upper(), status) for frame, status in expected], msgs
        assert len(ticks) == 1 and ticks[0][:2] == (1, len(edges_us)) and not ticks[0][3], ticks
        return msgs, ticks

    def external(case, bus_ok, matched):
        r = model(case)
        assert bool(sim.timing(r, case, 'dlc')['ok']) == bus_ok, case
        results = []
        for thresholds, expected in zip(sim.PINS, matched, strict=True):
            edges = sim.rx_edges(r, case, *thresholds)
            assert sim.hear(r, case, *thresholds) == expected, (case, thresholds)
            assert len(edges) == (8 * len(case.car_frame) + 2 if expected else 0), (case, thresholds)
            results.append(replay(edges, [(case.car_frame, 'good')] if expected else []))
        window = r['t'] >= case.start
        print(f'{case.name:29} DLC peak {max(r["dlc"][window]):.3f} V  '
              f'GPIO10 peak {max(r["rx"][window]):.3f} V  '
              f'edges {[tick[0][1] for _, tick in results]}')
        return results

    # An isolated transmitter with the lead broken still hears its own
    # message. No waveform reaches the remote side of the break.
    echo = replace(SOURCE, name='isolated local echo', car=False, send=True, pump=True,
                   lead_ohms=inf, warm=True, start=.003, stop=.014)
    r = model(echo)
    assert sim.timing(r, echo)['ok'] and max(r['dlc']) < .001
    for thresholds in sim.PINS:
        assert sim.hear(r, echo, *thresholds)
        replay(sim.rx_edges(r, echo, *thresholds), [(sim.FRAME, 'good')])
    print(f'Local echo with DATA open      {len(sim.rx_edges(r, echo))} GPIO10 edges, no remote activity')

    yes = [True] * len(sim.PINS)
    no = [False] * len(sim.PINS)
    quiet = external(replace(SOURCE, name='quiet source', car=False), False, no)
    open_lead = external(replace(SOURCE, name='active source, open DATA', lead_ohms=inf), True, no)
    assert quiet == open_lead == [([], [(1, 0, 0, 0)])] * len(sim.PINS)
    external(replace(SOURCE, name='external reply'), True, yes)
    external(replace(SOURCE, name='external request', car_frame=QUERY), True, yes)
    external(replace(SOURCE, name='resistive DATA', lead_ohms=100_000), True, no)
    # Opposing 5% tolerances and a higher rail can eat the high-level
    # margin. Threshold pairs are hypotheses, never measured switch points.
    weak = replace(SOURCE, name='low divider, 3.4 V', direct=True, v33=3.4,
                   car_hi=6.25 * (1 + 5 / SOURCE.load), over=sim.divider(1.05, .95))
    external(weak, True, [up < .75 for up, _ in sim.PINS])
    # A CRC failure is downstream of edge counting. It cannot look like
    # a flat input. Interleave traces from two distinct simulated senders.
    query = replace(SOURCE, car_frame=QUERY)
    q = sim.rx_edges(model(query), query)
    good = sim.rx_edges(model(SOURCE), SOURCE)
    bad = replace(SOURCE, car_frame=ANSWER[:-1] + bytes([ANSWER[-1] ^ 1]))
    invalid = sim.rx_edges(model(bad), bad)
    replay([*q, *(good + 20_000)], [(QUERY, 'good'), (ANSWER, 'good')])
    replay([*q, *(invalid + 20_000)], [(QUERY, 'good'), (bad.car_frame, 'crc')])
    print(f'External request + response    {len(q) + len(good)} edges with good or bad response CRC')
