"""Study 6's tool provider: Study 5's server, serving this study's trials.

study5_server.py is not edited. It looks a trial up in study5.leg_schedule and
builds its tool with study5.build_spec, so this script points those two names
at Study 6 and then runs it. The receipt log is written by the same code.

    python code/study6_server.py --leg <model> --trial <id> --receipts <file> --nonce <hex>
"""
import _root  # noqa: F401  -- chdir to the repo root; must come first
import study5
import study5_server
import study6

if __name__ == "__main__":
    study5.leg_schedule, study5.build_spec = study6.leg_schedule, study6.build_spec
    study5_server.main()
