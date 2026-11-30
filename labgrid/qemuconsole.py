"""labgrid-qemu-console: open an interactive console on a labgrid-controlled
QEMU target.

Loads a labgrid environment config, activates the target's QEMUDriver and
runs QEMUDriver.interact() (microcom) in the current terminal.

Usage:
    labgrid-qemu-console [-c /path/to/env.yaml] [-t main]

Run it in a separate terminal window, e.g.:
    xterm -e labgrid-qemu-console

The env config defaults to the LG_ENV environment variable, like lgc.
The VM is controlled by labgrid from the environment config (started by the
QEMUDriver, or attached to via qmp_socket/serial_socket) and is deactivated
again when the console is closed.
"""
import argparse
import os


def main():
    parser = argparse.ArgumentParser(
        prog="labgrid-qemu-console",
        description="Open a microcom console on a labgrid-controlled QEMU "
                    "target in the current terminal.")
    parser.add_argument("-c", "--config", type=str,
                        help="env config file (default: value from env variable LG_ENV)")
    parser.add_argument("-t", "--target", default="main",
                        help="target name in the environment (default: main)")
    args = parser.parse_args()

    if args.config is None:
        args.config = os.environ.get("LG_ENV")
    if args.config is None:
        parser.error("no env config given (use -c/--config or set LG_ENV)")

    from labgrid import Environment
    from labgrid.driver import QEMUDriver

    env = Environment(args.config)
    target = env.get_target(args.target)
    driver = target.get_driver(QEMUDriver)
    target.activate(driver)
    try:
        driver.interact()
    finally:
        target.deactivate(driver)


if __name__ == "__main__":
    main()
