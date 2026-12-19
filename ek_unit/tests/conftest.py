import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
os.environ["EK_DATA"] = tempfile.mkdtemp(prefix="ek-test-")  # tests never touch the real database or secrets
