from pathlib import Path


def register(commands):
    actions = commands.add_parser('schedule').add_subparsers(dest='schedule_action', required=True)
    prepare = actions.add_parser('prepare')
    prepare.add_argument('--campaign', type=Path, required=True)
    prepare.add_argument('--interval-minutes', type=int, default=30)
    prepare.add_argument('--json', action='store_true')
    accept = actions.add_parser('accept-receipt')
    accept.add_argument('--campaign', type=Path, required=True)
    accept.add_argument('--receipt', type=Path, required=True)
    accept.add_argument('--json', action='store_true')
    for name in ('query', 'pause', 'resume', 'uninstall'):
        parser = actions.add_parser(name)
        parser.add_argument('--campaign', type=Path, required=True)
        parser.add_argument('--json', action='store_true')
    tick = actions.add_parser('tick')
    tick.add_argument('--campaign', type=Path, required=True)
    tick.add_argument('--backend', choices=['fixture', 'live'], required=True)
    tick.add_argument('--now', choices=['system'], required=True)
    tick.add_argument('--json', action='store_true')


def execute(args, store, campaign_id):
    from .errors import LabError
    from . import schedule_gate as gate
    match args.schedule_action:
        case 'prepare':
            return {'ok': True, **gate.prepare(store, campaign_id, args.interval_minutes)}
        case 'query':
            return {'ok': True, **gate.query(store, campaign_id)}
        case 'accept-receipt':
            return {'ok': True, **gate.accept_receipt(store, campaign_id, args.receipt)}
        case 'tick':
            return {'ok': True, **gate.tick(store, campaign_id, args.backend)}
        case 'pause' | 'resume' | 'uninstall':
            result = {'ok': False, **getattr(gate, args.schedule_action)(store, campaign_id)}
            error = LabError('requires_host_action',
                f'native schedule {args.schedule_action} not yet applied')
            error.diagnostic = result
            raise error
        case _:
            raise LabError('config_invalid', 'unknown schedule operation')
