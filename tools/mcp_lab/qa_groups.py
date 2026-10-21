import argparse
import sys
from pathlib import Path

from .qa import Evidence


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--pattern', required=True)
    parser.add_argument('--expected', type=int, default=0)
    parser.add_argument('--filter')
    args = parser.parse_args()
    evidence = Evidence(args.output)
    argv = [sys.executable, '-m', 'unittest', 'discover', '-s', 'tests/mcp_lab', '-p', args.pattern, '-v']
    if args.filter:
        argv += ['-k', args.filter]
    evidence.run('suite', argv, args.expected, timeout_s=600)


if __name__ == '__main__':
    main()
