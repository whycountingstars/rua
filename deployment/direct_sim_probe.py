"""Exercise the actual RLinf environment outside the HTTP server."""

import faulthandler

from local_env import configure


def main():
    configure()
    faulthandler.dump_traceback_later(45)
    from robots.libero.env_server import make_env

    print("BUILD", flush=True)
    env = make_env(0, 0, "libero_object_swap", 100)
    try:
        print("RESET", flush=True)
        obs, info = env.reset()
        print("RESET_OK", list(obs), flush=True)
    finally:
        env.close()


if __name__ == "__main__":
    main()
