"""Generate the vendored official protocol client without downloading code at runtime."""
from pathlib import Path
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
proto = root / "vibelens" / "proto"
subprocess.run([sys.executable, "-m", "grpc_tools.protoc", f"-I{proto}",
                f"--python_out={proto}", f"--grpc_python_out={proto}",
                str(proto / "stream_list.proto")], check=True)
path = proto / "stream_list_pb2_grpc.py"
path.write_text(path.read_text().replace("import stream_list_pb2 as", "from . import stream_list_pb2 as"))
print("Regenerated official streaming protocol client")
