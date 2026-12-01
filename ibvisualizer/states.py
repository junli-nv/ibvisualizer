"""Interpret saved IB port states without inferring a fault cause or timeline.

Names: rdma-core libibmad/dump.c and NVIDIA NVOS Open Telemetry port states.
Raw fields stay unchanged. A zero/NoChange value is not a measured state.
"""
import re


LOGICAL = {
    'down': ('Down', 'Logical port is down.', 'Check expected use, peer state and subnet configuration; Down alone does not prove a cable fault.'),
    'initialize': ('Initialize', 'Logical initialization is incomplete.', 'Check Subnet Manager discovery/configuration and the peer; a snapshot cannot establish that initialization is stuck.'),
    'armed': ('Armed', 'Logical port is armed, but is not Active.', 'Check Subnet Manager activation and the peer logical state; do not treat Armed as Active.'),
    'active': ('Active', 'Logical port reports Active.', 'Also verify physical state, reciprocal records and conflicts before counting ready capacity.'),
    'nochange': ('NoChange', 'No state change / zero sentinel; current logical state is not established.', 'Obtain a current port-state reading; do not interpret NoChange as Active or Down.'),
}
PHYSICAL = {
    'sleep': ('Sleep', 'Physical port reports sleep.', 'Check expected use, local/peer enablement and device state; sleep does not establish a faulty cable.'),
    'polling': ('Polling', 'Physical port is polling for a link.', 'If a link is expected, check peer power/enablement, cable/module and compatible settings; an unused port can normally poll.'),
    'disabled': ('Disabled', 'Physical port reports disabled.', 'Check administrative settings and peer/device controls before investigating the cable.'),
    'portconfigurationtraining': ('PortConfigurationTraining', 'Physical link configuration/training is in progress.', 'Check peer settings and link diagnostics if this persists; one scan cannot prove a persistent training failure.'),
    'linkup': ('LinkUp', 'Physical port reports link up.', 'Check the logical state as well; physical LinkUp alone does not establish data readiness.'),
    'linkerrorrecovery': ('LinkErrorRecovery', 'Physical link reports error recovery.', 'Check both ends, error counters and link diagnostics; one observation does not prove recurring flaps or identify the faulty component.'),
    'phytest': ('PhyTest', 'Physical port reports a test mode.', 'Check intended maintenance/test configuration before treating the port as a production data link.'),
    'disabledbychassismanager': ('Disabled by chassis manager', 'The chassis manager reports the physical port disabled.', 'Check chassis-manager policy, inventory and events; the disabling reason is not supplied by this state alone.'),
    'nochange': ('NoChange', 'No state change / zero sentinel; current physical state is not established.', 'Obtain a current physical-state reading; do not interpret this sentinel as LinkUp.'),
}
UNKNOWN = ('Unknown / ?(n)', 'The state is missing, unrecognized or an unknown numeric encoding.',
           'Preserve the source value and verify the collector/firmware state definition; do not infer an operating state.')


def state_code(value):
    key = re.sub(r'[\s_-]+', '', str(value or '')).casefold()
    return {'init': 'initialize', 'nostatechange': 'nochange'}.get(key, key)


def state_ready(records):
    return bool(records) and all(state_code(r.get('state')) == 'active'
                                 and state_code(r.get('physical_state')) == 'linkup' for r in records)


def link_ready(link):
    return (link['active'] and link['reciprocal'] and not link['conflict']
            and (link['state_ready'] if 'state_ready' in link else state_ready(link['observations'])))


def reference():
    return [dict(kind=kind, name=row[0], interpretation=row[1], guidance=row[2])
            for kind, values in (('Logical', LOGICAL), ('Physical', PHYSICAL))
            for row in [*values.values(), UNKNOWN]]


def evidence(records):
    rows = {}
    for record in records:
        key = tuple(record.get(k) for k in ('node', 'port', 'port_context', 'state', 'physical_state'))
        if key not in rows:
            logical, physical = state_code(record.get('state')), state_code(record.get('physical_state'))
            l, p = LOGICAL.get(logical, UNKNOWN), PHYSICAL.get(physical, UNKNOWN)
            combined = ('Logical Active is not accompanied by physical LinkUp; verify both ends and scan timing.'
                        if logical == 'active' and physical != 'linkup' else
                        'Physical LinkUp does not establish logical activation.'
                        if physical == 'linkup' and logical != 'active' else
                        'Both state fields must be considered together; this scan does not establish a history or root cause.')
            rows[key] = dict(node=record['node'], port=record['port'], state=record.get('state', 'Unknown'),
                             physical_state=record.get('physical_state', 'Unknown'),
                             interpretation=l[1] + ' ' + p[1] + ' ' + combined,
                             guidance=l[2] + ' ' + p[2], lines=[])
            if record.get('port_context'):
                rows[key]['port_context'] = record['port_context']
        if record.get('line') is not None:
            rows[key]['lines'].append(record['line'])
    return list(rows.values())


def differences(records):
    by_endpoint = {}
    for r in records:
        key = (r['node'], r['port'], r.get('port_context'))
        by_endpoint.setdefault(key, set()).add((state_code(r.get('state')), state_code(r.get('physical_state'))))
    notes = []
    if any(len(values) > 1 for values in by_endpoint.values()):
        notes.append('Repeated records for the same endpoint disagree on state; scan timing or contradictory evidence requires review. No transition order is established.')
    if len(by_endpoint) > 1 and len({frozenset(v) for v in by_endpoint.values()}) > 1:
        notes.append('The endpoints report different states; retain both readings and check scan timing and peer configuration. This alone does not identify a faulty end.')
    return notes


def idle_unconnected(record):
    return (state_code(record.get('state')) == 'down'
            and state_code(record.get('physical_state')) in ('sleep', 'polling', 'disabled', 'disabledbychassismanager'))
