"""Import the separately installed Financial-API toolkit only for live requests."""
import sys


def load_client(root):
    package = root / "python"
    toolkit = package / "toolkit/fuyao/scripts"
    if not (toolkit / "fuyao_client.py").is_file():
        raise FileNotFoundError("Financial-API")
    sys.path[:0] = [str(package), str(toolkit)]
    import fuyao_client
    return fuyao_client
