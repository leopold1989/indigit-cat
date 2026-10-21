from pathlib import Path


def register(commands):
    for name in ('run-batch', 'resume', 'report', 'stop'):
        parser = commands.add_parser(name)
        parser.add_argument('--campaign', type=Path, required=True)
        parser.add_argument('--json', action='store_true')
        if name in {'run-batch', 'resume'}:
            parser.add_argument('--backend', choices=['fixture', 'live'], required=True)
            parser.add_argument('--max-cases', type=int, required=True)
            parser.add_argument('--max-batches', type=int, required=True)
            parser.add_argument('--idempotency-key', required=name == 'resume')
        if name == 'run-batch':
            parser.add_argument('--trigger', choices=['manual', 'heartbeat'], default='manual')
        if name == 'resume':
            parser.add_argument('--checkpoint', required=True)
        if name == 'report':
            parser.add_argument('--rebuild', action='store_true', required=True)
        if name == 'stop':
            parser.add_argument('--scope', choices=['job', 'campaign', 'service'], required=True)
            parser.add_argument('--job-id')
            parser.add_argument('--wait-s', type=float, default=10)


def execute(args, store, campaign_id: str):
    match args.command:
        case 'stop':
            from .control import stop
            return {'ok': True, **stop(store, campaign_id, args.scope, args.job_id, args.wait_s)}
        case 'report':
            from .report import rebuild
            return {'ok': True, **rebuild(store, campaign_id)}
        case 'run-batch' | 'resume':
            from .scheduler import run
            return {'ok': True, **run(store, campaign_id, args)}
