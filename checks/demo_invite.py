"""Issue a local, single-use account invitation for a fictional demo address."""

import argparse
import os


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('address', help='A fictional email address ending in .test')
    args = parser.parse_args()
    if os.getenv('DEMO_MODE', '1') != '1':
        parser.error('Invitations are available only in demo mode.')

    from server import Failure, issue_demo_invite

    try:
        print(issue_demo_invite(args.address))
    except Failure as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
