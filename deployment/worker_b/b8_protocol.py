import json
import re

ROUTES={'approach_then_vla','resolve_instance_then_vla','direct_vla',
        'plan_sequence','unsupported_target_fallback','inspect_then_vla'}


def parse_full(raw):
    value=json.loads(raw)
    if not isinstance(value,dict) or set(value)!={'route','targets'}:
        raise ValueError('Exact route/targets fields required')
    if value['route'] not in ROUTES:
        raise ValueError('Unknown route')
    if (not isinstance(value['targets'],list) or
        any(not isinstance(t,str) or re.fullmatch('[a-z_0-9]+',t) is None
            for t in value['targets'])):
        raise ValueError('List of lowercase category labels required')
    return value


def parse_compact(raw):
    if not isinstance(raw,str):
        raise ValueError('Text required')
    parts=raw.strip().split('|')
    if len(parts)!=2 or parts[0] not in ROUTES:
        raise ValueError('Exact route|targets required')
    targets=[] if parts[1]=='none' else parts[1].split(',')
    if any(re.fullmatch('[a-z_0-9]+',part) is None for part in targets):
        raise ValueError('Only lowercase labels allowed')
    return dict(route=parts[0],targets=targets)


def compact_system(system):
    original='Return only JSON with route and targets.'
    assert original in system
    return system.replace(original,
        'Return exactly route|targets with comma-separated target category labels, '
        'or none for an empty targets list. No spaces or explanation.',1)
