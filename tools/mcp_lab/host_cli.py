from pathlib import Path


def register(commands):
    actions = commands.add_parser('host').add_subparsers(dest='host_action', required=True)
    for name in ('configure', 'verify', 'restore'):
        parser = actions.add_parser(name)
        parser.add_argument('--campaign', type=Path, required=True)
        parser.add_argument('--host', choices=['codex'], required=True)
        parser.add_argument('--json', action='store_true')


def execute(args, store, campaign_id):
    import win32api
    from .errors import LabError
    try:
        match args.host_action:
            case 'configure':
                from .host_config import configure
                return {'ok': True, **configure(store, campaign_id)}
            case 'restore':
                from .host_config import restore
                return {'ok': True, **restore(store, campaign_id)}
            case 'verify':
                from .host_verify import verify
                return {'ok': True, **verify(store, campaign_id)}
            case _:
                raise LabError('config_invalid', 'unknown host operation')
    except win32api.error as error:
        raise LabError('recording_failed', f'host Windows operation failed; winerror={error.winerror}') from None
